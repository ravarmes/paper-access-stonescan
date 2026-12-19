# -*- coding: utf-8 -*-
"""
Simula a entrada que o app preparava até 14/11/2026
===================================================

Até o commit 3e9eb89 do app, a foto inteira era redimensionada para 224 x 224 e os canais de cor
eram gravados em sequência (todos os R, depois os G, depois os B), enquanto o modelo lê R, G e B
intercalados. Este script passa as fotos do teste por essa entrada, com o mesmo modelo e os
mesmos protótipos, e compara a similaridade com a do registro do teste (entrada corrigida).

Saída: src/resultados/versao_anterior_app.json

Uso: python simula_versao_anterior.py --test-dir <pasta das fotos do teste>
"""
import argparse
import csv
import json
from pathlib import Path

import numpy as np
import pillow_heif
from PIL import Image

try:
    from ai_edge_litert.interpreter import Interpreter
except ImportError:
    from tensorflow.lite import Interpreter

pillow_heif.register_heif_opener()
MODELO = Path(__file__).resolve().parents[2]
APP = MODELO.parent / "app" / "assets"
REGISTRO = MODELO / "resultados" / "detalhamento_predicoes.csv"
SAIDA = MODELO.parent / "resultados" / "versao_anterior_app.json"
MEDIA = np.array([0.485, 0.456, 0.406], np.float32)
DESVIO = np.array([0.229, 0.224, 0.225], np.float32)


def main():
    ap = argparse.ArgumentParser(description="Simula a entrada anterior do app.")
    ap.add_argument("--test-dir", type=Path, required=True)
    args = ap.parse_args()

    centros = json.loads((APP / "rock_centroids.json").read_text(encoding="utf-8"))
    classes, limiar = centros["classes"], centros["threshold"]
    alvo = centros["calibration_info"]["stats"][f"p{int(centros['calibration_info']['percentile_used'])}"]
    prototipos = np.array(centros["centroids"]).reshape(-1, centros["embedding_dim"])
    rede = Interpreter(model_path=str(APP / "best_model_float16.tflite"))
    rede.allocate_tensors()
    entrada, saida = rede.get_input_details()[0]["index"], rede.get_output_details()[0]["index"]

    with open(REGISTRO, encoding="utf-8-sig", newline="") as fh:
        registro = [r for r in csv.DictReader(fh) if r["classe_real"] in classes]
    antes, certas = [], []
    for r in registro:
        with Image.open(args.test_dir / r["caminho_relativo"].replace("\\", "/")) as im:
            foto = np.asarray(im.convert("RGB").resize((224, 224), Image.BILINEAR), np.float32)
        x = ((foto / 255 - MEDIA) / DESVIO).transpose(2, 0, 1)      # canais em sequência...
        rede.set_tensor(entrada, x.reshape(1, 224, 224, 3).astype(np.float32))  # ...lidos intercalados
        rede.invoke()
        y = rede.get_tensor(saida)[0]
        emb = y[:centros["embedding_dim"]]
        antes.append(float((prototipos @ (emb / np.linalg.norm(emb))).max()))
        certas.append(classes[int(y[centros["embedding_dim"]:].argmax())] == r["classe_real"])
    antes, certas = np.array(antes), np.array(certas)
    agora = np.array([float(r["similaridade_cosseno"]) for r in registro])
    resumo = {
        "photos": len(registro),
        "similarity_median": {"previous_input": float(np.median(antes)),
                              "corrected_input": float(np.median(agora))},
        "previous_input": {
            "classifier_correct": int(certas.sum()),
            "correct_at_threshold": int((certas & (antes >= limiar)).sum()),
            "rejected_at_threshold": int((antes < limiar).sum()),
            "rejected_at_calibration_target": int((antes < alvo).sum()),
        },
        "corrected_input": {
            "rejected_at_threshold": int((agora < limiar).sum()),
            "rejected_at_calibration_target": int((agora < alvo).sum()),
        },
    }
    SAIDA.write_text(json.dumps(resumo, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(resumo, indent=2))


if __name__ == "__main__":
    main()
