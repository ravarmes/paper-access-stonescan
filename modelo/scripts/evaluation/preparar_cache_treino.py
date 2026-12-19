# -*- coding: utf-8 -*-
"""
Prepara as fotos de treino para a validação cruzada
===================================================

Lê as fotos de treino (pasta rochas/ do dataset) e grava, em --cache, só o que
lista_copias_treino.py e validacao_cruzada_sem_copias.py usam, para não guardar os ~8 GB de
originais:

  v224/*.png   recorte de validação do treino: Resize(256) + CenterCrop(224)
  t512/*.png   foto com o lado menor reduzido a 512 px (as menores ficam como estão)
  meta/*.json  nome no dataset, tamanho, MD5 do arquivo e dimensões

Sem --dataset, baixa as fotos uma a uma do dataset público do Kaggle (ravarmes2/stonescan).
Interrompido, continua de onde parou.

Uso: python preparar_cache_treino.py --cache <pasta> [--dataset <pasta que contém rochas/>]
"""
import argparse
import hashlib
import io
import json
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path, PurePosixPath

from PIL import Image
from torchvision import transforms

API = "https://www.kaggle.com/api/v1/datasets/{}/ravarmes2/stonescan"
EXTENSOES = {".jpg", ".jpeg", ".png", ".bmp", ".tiff"}  # as mesmas de train_rock_classifier.py
VALIDACAO = transforms.Compose([transforms.Resize(256), transforms.CenterCrop(224)])
Image.MAX_IMAGE_PIXELS = None


def abre(url):
    for tentativa in range(1, 7):
        try:
            with urllib.request.urlopen(url, timeout=180) as r:
                return r.read()
        except OSError as erro:  # o Kaggle responde 429 quando há pedidos demais
            ultimo = erro
            time.sleep(4 * tentativa)
    raise ultimo


def lista_kaggle():
    nomes, token = [], ""
    while True:
        consulta = {"pageSize": 200, **({"pageToken": token} if token else {})}
        pagina = json.loads(abre(API.format("list") + "?" + urllib.parse.urlencode(consulta)))
        nomes += [f["name"] for f in pagina["datasetFiles"]]
        token = pagina.get("nextPageTokenNullable") or ""
        if not token or not pagina["datasetFiles"]:
            return nomes


def foto_de_treino(nome):
    p = PurePosixPath(nome)
    return len(p.parts) == 3 and p.parts[0] == "rochas" and p.suffix.lower() in EXTENSOES


def main():
    ap = argparse.ArgumentParser(description="Prepara as fotos de treino para a validação cruzada.")
    ap.add_argument("--cache", type=Path, required=True)
    ap.add_argument("--dataset", type=Path, help="cópia local do dataset (padrão: baixa do Kaggle)")
    ap.add_argument("--limite", type=int, help="só as primeiras N fotos, para teste")
    args = ap.parse_args()
    for pasta in ("v224", "t512", "meta"):
        (args.cache / pasta).mkdir(parents=True, exist_ok=True)

    if args.dataset:
        nomes = [p.relative_to(args.dataset).as_posix() for p in args.dataset.glob("rochas/*/*")]
    else:
        nomes = lista_kaggle()
    nomes = sorted(filter(foto_de_treino, nomes))[:args.limite]
    if not nomes:
        raise SystemExit("nenhuma foto encontrada em rochas/<classe>/")

    def prepara(nome):
        chave = nome[len("rochas/"):].replace("/", "__")
        meta = args.cache / "meta" / (chave + ".json")
        if meta.exists():
            return
        if args.dataset:
            dados = (args.dataset / nome).read_bytes()
        else:  # a API só acha o arquivo com as barras codificadas
            dados = abre(API.format("download") + "/" + urllib.parse.quote(nome, safe=""))
        with Image.open(io.BytesIO(dados)) as im:
            registro = {"nome": nome, "bytes": len(dados),
                        "md5": hashlib.md5(dados).hexdigest(), "dim": im.size}
            im = im.convert("RGB")  # como no treino: sem aplicar a orientação EXIF
        VALIDACAO(im).save(args.cache / "v224" / (chave + ".png"), compress_level=1)
        if min(im.size) > 512:
            im = transforms.Resize(512)(im)
        im.save(args.cache / "t512" / (chave + ".png"), compress_level=3)
        meta.write_text(json.dumps(registro), encoding="utf-8")  # por último: marca a foto pronta

    with ThreadPoolExecutor(8) as ex:
        for i, _ in enumerate(ex.map(prepara, nomes), 1):
            if i % 100 == 0 or i == len(nomes):
                print(f"{i} de {len(nomes)} fotos", flush=True)


if __name__ == "__main__":
    main()
