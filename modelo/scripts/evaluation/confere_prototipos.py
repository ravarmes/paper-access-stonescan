# -*- coding: utf-8 -*-
"""
Confere os protótipos do detector
=================================

Refaz, com as fotos de treino e os pesos do modelo, os protótipos gravados em
app/assets/rock_centroids.json por scripts/calibrate_and_generate_prototypes.py (embeddings da
avgpool normalizados, K-Means com k = 3 por classe, centros normalizados) e compara os dois.
Mede também que parte das fotos de treino cada limiar rejeitaria.

Entrada: cache de preparar_cache_treino.py e best_model.pth (pesos não distribuídos).
Saída: src/resultados/conferencia_prototipos.json

Uso: python confere_prototipos.py --cache <pasta> --modelo <best_model.pth>
"""
import argparse
import json
import sys
from itertools import permutations
from pathlib import Path

import numpy as np
import torch
from PIL import Image
from sklearn.cluster import KMeans
from torchvision import transforms

MODELO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(MODELO / "scripts"))
from calibrate_and_generate_prototypes import (  # noqa: E402
    FeatureExtractor, RockClassifier, get_val_transform, l2_normalize)

PROTOTIPOS = MODELO.parent / "app" / "assets" / "rock_centroids.json"
SAIDA = MODELO.parent / "resultados" / "conferencia_prototipos.json"


def main():
    ap = argparse.ArgumentParser(description="Confere os protótipos do detector.")
    ap.add_argument("--cache", type=Path, required=True)
    ap.add_argument("--modelo", type=Path, required=True)
    ap.add_argument("--saida", type=Path, default=SAIDA)
    args = ap.parse_args()

    pastas = list(json.loads((MODELO / "classes.json").read_text(encoding="utf-8")))
    app = json.loads(PROTOTIPOS.read_text(encoding="utf-8"))
    modelo = RockClassifier(len(pastas))
    modelo.load_state_dict(torch.load(args.modelo, map_location="cpu"))
    extrator = FeatureExtractor(modelo, torch.device("cuda" if torch.cuda.is_available() else "cpu"))
    prepara = transforms.Compose(get_val_transform().transforms[2:])  # o cache já tem o recorte

    sims, iguais = [], []
    for pasta, do_app in zip(pastas, app["centroids"]):
        # mesma ordem do script original: pasta da classe e depois a de peças instaladas (-a)
        fotos = [f for p in (pasta, pasta + "-a")
                 for f in sorted((args.cache / "v224").glob(f"{p}__*.png"))]
        lotes = [torch.stack([prepara(Image.open(f).convert("RGB")) for f in fotos[i:i + 32]])
                 for i in range(0, len(fotos), 32)]
        emb = l2_normalize(np.vstack([extrator.extract_batch(x) for x in lotes]))
        k = app["n_prototypes_per_class"]
        centros = l2_normalize(
            KMeans(n_clusters=k, random_state=42, n_init=10).fit(emb).cluster_centers_)
        do_app = np.array(do_app)
        par = centros @ do_app.T  # a ordem dos grupos do K-Means é arbitrária
        iguais.append(max(min(par[i, j] for i, j in enumerate(ordem))
                          for ordem in permutations(range(k))))
        sims.append((emb @ do_app.T).max(axis=1))
        print(f"{pasta}: {len(fotos)} fotos, menor cosseno entre protótipos {iguais[-1]:.6f}")

    s = np.concatenate(sims)
    stats = app["calibration_info"]["stats"]
    alvo = stats[f"p{int(app['calibration_info']['percentile_used'])}"]
    resumo = {
        "photos": len(s),
        "min_cosine_to_app_prototypes": float(min(iguais)),
        "percentiles": {f"p{q}": float(np.percentile(s, q)) for q in (1, 5, 50)},
        "threshold": app["threshold"],
        "training_rejected_at_threshold": int((s < app["threshold"]).sum()),
        "calibration_target": alvo,
        "training_rejected_at_target": int((s < alvo).sum()),
    }
    args.saida.write_text(json.dumps(resumo, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(resumo, indent=2), {q: stats[q] for q in ("p1", "p5", "median")})


if __name__ == "__main__":
    main()
