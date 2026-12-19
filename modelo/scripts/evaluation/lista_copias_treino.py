# -*- coding: utf-8 -*-
"""
Lista as fotos repetidas do treino
==================================

Duas fotos são a mesma imagem quando
  - os arquivos são idênticos (MD5), ou
  - a correlação entre os recortes de validação (224 x 224, em cinza) é >= 0,98: a mesma foto
    salva de novo, com outra compressão ou outro tamanho. Todos os pares acima do corte são da
    mesma classe.

Fotos ligadas por qualquer dos dois critérios formam um grupo; fica a primeira de cada grupo.

Entrada: cache de preparar_cache_treino.py. Saída: resultados/copias-no-treino.csv
(grupo, arquivo, manter, tipo).

Uso: python lista_copias_treino.py --cache <pasta>
"""
import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

import numpy as np
from PIL import Image

SAIDA = Path(__file__).resolve().parents[2] / "resultados" / "copias-no-treino.csv"
CORTE = 0.98


def normaliza(matriz):
    matriz = matriz - matriz.mean(axis=1, keepdims=True)
    return matriz / (np.linalg.norm(matriz, axis=1, keepdims=True) + 1e-6)


def main():
    ap = argparse.ArgumentParser(description="Lista as fotos repetidas do treino.")
    ap.add_argument("--cache", type=Path, required=True)
    ap.add_argument("--saida", type=Path, default=SAIDA)
    args = ap.parse_args()

    metas = sorted((args.cache / "meta").glob("*.json"))
    fotos = [json.loads(p.read_text(encoding="utf-8")) for p in metas]

    def cinza(i, lado):
        with Image.open(args.cache / "v224" / (metas[i].stem + ".png")) as im:
            im = im.convert("L")
            if lado != 224:
                im = im.resize((lado, lado), Image.BILINEAR)
            return np.asarray(im, dtype=np.float32).ravel()

    # candidatos pela miniatura de 32 px; decisão no recorte inteiro
    mini = normaliza(np.stack([cinza(i, 32) for i in range(len(fotos))]))
    pares = list(zip(*np.where(np.triu(mini @ mini.T, 1) > 0.94)))
    pai = list(range(len(fotos)))

    def raiz(i):
        while pai[i] != i:
            i = pai[i]
        return i

    for a, b in pares:
        if fotos[a]["md5"] != fotos[b]["md5"]:
            if np.corrcoef(cinza(a, 224), cinza(b, 224))[0, 1] < CORTE:
                continue
        if fotos[a]["nome"].split("/")[1][:4] != fotos[b]["nome"].split("/")[1][:4]:
            raise SystemExit(f"mesma imagem em classes diferentes: {fotos[a]['nome']} {fotos[b]['nome']}")
        ra, rb = sorted((raiz(a), raiz(b)))
        pai[rb] = ra

    grupos = defaultdict(list)
    for i in range(len(fotos)):
        grupos[raiz(i)].append(i)
    n_grupo = fora_identicas = fora_regravadas = 0
    with open(args.saida, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["grupo", "arquivo", "manter", "tipo"])
        for _, membros in sorted(grupos.items()):
            if len(membros) == 1:
                continue
            n_grupo += 1
            vistos = set()
            for k, i in enumerate(membros):
                if k == 0:
                    tipo = "original"
                elif fotos[i]["md5"] in vistos:
                    tipo, fora_identicas = "arquivo identico", fora_identicas + 1
                else:
                    tipo, fora_regravadas = "mesma imagem salva de novo", fora_regravadas + 1
                vistos.add(fotos[i]["md5"])
                w.writerow([n_grupo, fotos[i]["nome"], "nao" if k else "sim", tipo])
    fora = fora_identicas + fora_regravadas
    print(f"{len(fotos)} fotos, {n_grupo} grupos, {fora} a retirar ({fora_identicas} arquivos "
          f"idênticos, {fora_regravadas} salvas de novo), {len(fotos) - fora} imagens distintas")


if __name__ == "__main__":
    main()
