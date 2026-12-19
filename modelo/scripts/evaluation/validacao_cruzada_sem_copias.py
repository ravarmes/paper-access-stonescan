# -*- coding: utf-8 -*-
"""
Validação cruzada sem as fotos repetidas do treino
==================================================

Refaz a validação cruzada de 5 partições de train_rock_classifier.py (mesmas transformações,
modelo, otimizador, amostrador, pesos de classe, parada antecipada e --fine-tune) depois de
retirar do dataset as fotos que repetem outra foto da mesma classe, pela lista de
lista_copias_treino.py (resultados/copias-no-treino.csv, coluna "manter" = nao).

Entrada: o cache gravado por preparar_cache_treino.py. Para cada foto ele guarda o recorte de
validação exatamente como o treino o produz (Resize(256) + CenterCrop(224)) e, para o treino,
a foto com o lado menor em 512 px, de onde sai o RandomResizedCrop de 224 px.

--grupos define o que nunca pode ficar dividido entre treino e validação:
  nenhum   partições estratificadas por classe, como em train_rock_classifier.py;
  bloco    fotos da mesma pasta com numeração consecutiva, em blocos de --bloco fotos. As
           fotos muito parecidas do dataset têm quase sempre números vizinhos, sinal de que
           vizinhas costumam mostrar a mesma chapa ou peça. As fotos não trazem data de captura
           nem o número da chapa, então o bloco é uma aproximação.

Uso:
  python validacao_cruzada_sem_copias.py --cache <pasta> --saida <pasta> [--com-copias]
         [--grupos nenhum|bloco] [--semente 42]
"""
import argparse
import csv
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import torch
from PIL import Image
from sklearn.model_selection import StratifiedGroupKFold, StratifiedKFold
from torchvision import transforms

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))
import train_rock_classifier as treino  # noqa: E402

COPIAS = RAIZ / "resultados" / "copias-no-treino.csv"


def carrega_amostras(cache, com_copias):
    fora = set()
    if not com_copias:
        with open(COPIAS, encoding="utf-8-sig", newline="") as fh:
            fora = {r["arquivo"] for r in csv.DictReader(fh) if r["manter"] == "nao"}
    classes = list(treino.Config.CLASS_MAPPING)
    amostras, vistas = [], set()
    for meta in sorted((cache / "meta").glob("*.json")):
        m = json.loads(meta.read_text(encoding="utf-8"))
        vistas.add(m["nome"])
        if m["nome"] in fora:
            continue
        pasta = m["nome"].split("/")[1]
        aplicada = pasta.endswith("-a")
        amostras.append({
            "nome": m["nome"], "chave": meta.stem, "pasta": pasta,
            "label": classes.index(pasta[:-2] if aplicada else pasta), "is_applied": aplicada,
            "md5": m["md5"],
        })
    if fora - vistas:
        raise SystemExit(f"fotos da lista que não estão no cache: {sorted(fora - vistas)[:3]}")
    if not com_copias and len({a["md5"] for a in amostras}) != len(amostras):
        raise SystemExit("ainda há arquivos idênticos depois de retirar as cópias da lista")
    return amostras


def grupos_por_bloco(amostras, tamanho):
    """Um número de grupo por foto: mesma pasta e mesmo bloco de numeração (001-010, 011-020...)."""
    ids = {}
    grupos = []
    for a in amostras:
        numero = int(re.search(r"(\d+)\.\w+$", a["nome"]).group(1))
        grupos.append(ids.setdefault((a["pasta"], (numero - 1) // tamanho), len(ids)))
    return np.array(grupos)


class Lotes:
    """Equivalente ao DataLoader do treino, com threads no lugar de processos."""

    def __init__(self, cache, amostras, transformacao, pasta, lote, sampler=None, threads=8):
        self.cache, self.amostras, self.t = cache, amostras, transformacao
        self.pasta, self.lote, self.sampler, self.threads = pasta, lote, sampler, threads

    def _um(self, i):
        a = self.amostras[i]
        with Image.open(self.cache / self.pasta / (a["chave"] + ".png")) as im:
            return self.t(im.convert("RGB")), a["label"]

    def __iter__(self):
        ordem = list(self.sampler) if self.sampler is not None else range(len(self.amostras))
        ordem = [int(i) for i in ordem]
        blocos = [ordem[k:k + self.lote] for k in range(0, len(ordem), self.lote)]
        with ThreadPoolExecutor(self.threads) as ex:
            fila = []
            for b in blocos:
                fila.append([ex.submit(self._um, i) for i in b])
                if len(fila) > 4:
                    yield self._junta(fila.pop(0))
            for f in fila:
                yield self._junta(f)

    @staticmethod
    def _junta(futuros):
        pares = [f.result() for f in futuros]
        return torch.stack([p[0] for p in pares]), torch.tensor([p[1] for p in pares])


def main():
    ap = argparse.ArgumentParser(description="Validação cruzada sem as cópias do treino.")
    ap.add_argument("--cache", type=Path, required=True)
    ap.add_argument("--saida", type=Path, required=True)
    ap.add_argument("--com-copias", action="store_true", help="mantém as cópias (controle)")
    ap.add_argument("--grupos", choices=["nenhum", "bloco"], default="nenhum")
    ap.add_argument("--bloco", type=int, default=10)
    ap.add_argument("--semente", type=int, default=treino.Config.RANDOM_SEED)
    ap.add_argument("--epocas", type=int, default=treino.Config.DEFAULT_EPOCHS)
    ap.add_argument("--lote", type=int, default=16)
    ap.add_argument("--lr", type=float, default=0.001)
    args = ap.parse_args()

    torch.manual_seed(args.semente)
    np.random.seed(args.semente)
    amostras = carrega_amostras(args.cache, args.com_copias)
    rotulos = np.array([a["label"] for a in amostras])
    aplicada = np.array([a["is_applied"] for a in amostras])
    n_classes = len(treino.Config.CLASS_MAPPING)
    disp = treino.Config.DEVICE
    if args.grupos == "bloco":
        grupos = grupos_por_bloco(amostras, args.bloco)
        divisor = StratifiedGroupKFold(5, shuffle=True, random_state=args.semente)
        particoes = list(divisor.split(np.zeros(len(rotulos)), rotulos, grupos))
    else:
        grupos = np.arange(len(amostras))
        divisor = StratifiedKFold(5, shuffle=True, random_state=args.semente)
        particoes = list(divisor.split(np.zeros(len(rotulos)), rotulos))
    print(f"{len(amostras)} fotos, {len(set(grupos))} grupos, {disp}", flush=True)

    val_t = transforms.Compose(treino.get_val_transforms().transforms[2:])  # recorte já no cache
    pesos_classe = treino.get_class_weights(rotulos, n_classes)
    predito, particao, acc, epocas = np.full(len(rotulos), -1), np.zeros(len(rotulos), int), [], []
    for f, (tr, va) in enumerate(particoes, 1):
        a_tr, a_va = [amostras[i] for i in tr], [amostras[i] for i in va]
        tam = {}
        for a in a_tr:
            k = (a["label"], a["is_applied"])
            tam[k] = tam.get(k, 0) + 1
        w = torch.DoubleTensor([1.0 / tam[(a["label"], a["is_applied"])] for a in a_tr])
        sampler = torch.utils.data.WeightedRandomSampler(w, len(w))
        res = treino.train_fold(
            Lotes(args.cache, a_tr, treino.get_train_transforms(), "t512", args.lote, sampler),
            Lotes(args.cache, a_va, val_t, "v224", args.lote),
            n_classes, pesos_classe, args.lr, "Adam", args.epocas, disp,
            treino.Config.EARLY_STOPPING_PATIENCE, fine_tune=True)
        if not np.array_equal(res["best_labels"], rotulos[va]):
            raise SystemExit("ordem das fotos de validação trocada")
        predito[va], particao[va] = res["best_preds"], f
        acc.append(res["best_val_acc"])
        epocas.append(res["epochs_trained"])
        print(f"partição {f}: {acc[-1]:.4f} em {epocas[-1]} épocas", flush=True)

    args.saida.mkdir(parents=True, exist_ok=True)
    ids = list(treino.Config.CLASS_MAPPING)
    treino.generate_classification_report(rotulos, predito, aplicada, treino.Config.CLASS_MAPPING,
                                          dict(enumerate(ids)), args.saida / "classification_report.txt")
    with open(args.saida / "predicoes.csv", "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["arquivo", "classe", "predita", "particao", "grupo"])
        for i, a in enumerate(amostras):
            w.writerow([a["nome"], ids[rotulos[i]], ids[predito[i]], particao[i], grupos[i]])
    resumo = {"fotos": len(amostras), "grupos": int(len(set(grupos))), "criterio": args.grupos,
              "tamanho_bloco": args.bloco if args.grupos == "bloco" else None,
              "com_copias": args.com_copias, "semente": args.semente,
              "acuracia_por_particao": acc, "epocas_por_particao": epocas,
              "acuracia": float((predito == rotulos).mean()),
              "acuracia_lab": float((predito == rotulos)[~aplicada].mean()),
              "acuracia_aplicada": float((predito == rotulos)[aplicada].mean())}
    (args.saida / "resumo.json").write_text(json.dumps(resumo, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(resumo, indent=2))


if __name__ == "__main__":
    main()
