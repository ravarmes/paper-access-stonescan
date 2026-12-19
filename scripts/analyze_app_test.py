"""Analisa o teste final do app StoneScan a partir do log por foto.

Entrada (uma linha por fotografia, gravada por modelo/scripts/evaluation/avaliar_teste_app.py):
  modelo/resultados/detalhamento_predicoes.csv
    classe_real, classe_predita_bruta, confianca_bruta_pct, similaridade_cosseno,
    status_dominio, resultado_final_app, data_captura, md5, ...
e o arquivo de centroides que o app usa (limiar do detector de fora do dominio):
  app/assets/rock_centroids.json

Saidas:
  - resultados/app_test.json: contagens e taxas cruas (sem arredondar);
  - resultados/figuras/fig7_app_test_confusion.png: matriz do pipeline do app, em ingles;
  - resultados/figuras/fig8_threshold_tradeoff.png: rejeicao em funcao do limiar;
  - resultados/figuras/fig9_rejection_scores.png: similaridade x confianca do softmax.

Uso: python src/scripts/analyze_app_test.py [--log ...] [--centroids ...] [--out-json ...]
"""
import argparse
import csv
import json
import pathlib
from collections import Counter
from datetime import datetime
from statistics import median

HERE = pathlib.Path(__file__).resolve().parent
SRC = HERE.parent
DEFAULT_LOG = SRC / "modelo" / "resultados" / "detalhamento_predicoes.csv"
DEFAULT_CENTROIDS = SRC / "app" / "assets" / "rock_centroids.json"
OOD_RESULT = "Fora do domínio"
SWEEP = [round(0.50 + 0.01 * i, 2) for i in range(50)]  # 0.50 .. 0.99


def confidence_band(conf_pct):
    """Faixa exibida pelo app (ResultScreen.js): Math.round(p*100) >= 80 alta, >= 60 moderada."""
    shown = int(conf_pct + 0.5)
    if shown >= 80:
        return "high"
    if shown >= 60:
        return "moderate"
    return "low"


def safe_div(num, den):
    return float(num) / float(den) if den else None


def cohen_kappa(y_true, y_pred, labels):
    n = len(y_true)
    po = sum(t == p for t, p in zip(y_true, y_pred)) / n
    ct, cp = Counter(y_true), Counter(y_pred)
    pe = sum(ct[c] * cp[c] for c in labels) / (n * n)
    return (po - pe) / (1 - pe)


def load_log(path, classes, threshold):
    with open(path, encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    photos = []
    for r in rows:
        sim = float(r["similaridade_cosseno"])
        in_domain = r["status_dominio"] == "Dentro do Domínio"
        # o log tem que ser o do limiar do app; senao a analise descreve outro detector
        if in_domain != (sim >= threshold):
            raise ValueError(f"{r['arquivo']}: status de dominio nao bate com o limiar {threshold}")
        expected = r["resultado_final_app"]
        if expected != (r["classe_predita_bruta"] if in_domain else OOD_RESULT):
            raise ValueError(f"{r['arquivo']}: resultado do app inconsistente com o log")
        true = r["classe_real"]
        photos.append({
            "true": true if true in classes else true.split(" (")[0],
            "in_catalogue": true in classes,
            "raw": r["classe_predita_bruta"],
            "conf": float(r["confianca_bruta_pct"]),
            "sim": sim,
            "shown": expected,
            "taken": datetime.strptime(r["data_captura"], "%Y:%m:%d %H:%M:%S"),
        })
    if len({r["md5"] for r in rows}) != len(rows):
        raise ValueError("ha fotos repetidas no log")
    return photos


def capture_stats(photos):
    """Intervalo entre fotos seguidas da mesma rocha e resultado por dia de captura.

    Uma sequencia termina quando passam mais de 60 s ate a foto seguinte da mesma rocha."""
    gaps, stones = [], []
    for name in sorted({p["true"] for p in photos}):
        sub = sorted((p for p in photos if p["true"] == name), key=lambda p: p["taken"])
        g = [(b["taken"] - a["taken"]).total_seconds() for a, b in zip(sub, sub[1:])]
        gaps += g
        days = []
        for day in sorted({p["taken"].date() for p in sub}):
            of_day = [p for p in sub if p["taken"].date() == day]
            days.append({"day": day.isoformat(), "photos": len(of_day),
                         "shown": dict(Counter(p["shown"] for p in of_day))})
        stones.append({"stone": name, "photos": len(sub), "median_gap_s": median(g),
                       "sequences": 1 + sum(x > 60 for x in g), "days": days})
    return {
        "first": min(p["taken"] for p in photos).date().isoformat(),
        "last": max(p["taken"] for p in photos).date().isoformat(),
        "median_gap_s": median(gaps),
        "max_sequences": max(s["sequences"] for s in stones),
        "stones": stones,
    }


def analyze(photos, classes, threshold, calibration_threshold):
    cat = [p for p in photos if p["in_catalogue"]]
    ood = [p for p in photos if not p["in_catalogue"]]

    per_class = []
    for c in classes:
        sub = [p for p in cat if p["true"] == c]
        correct = sum(p["shown"] == c for p in sub)
        rejected = sum(p["shown"] == OOD_RESULT for p in sub)
        displayed_total = sum(p["shown"] == c for p in photos)
        precision, recall = safe_div(correct, displayed_total), safe_div(correct, len(sub))
        f1 = 2 * precision * recall / (precision + recall) if precision and recall else 0.0
        per_class.append({
            "class": c,
            "support": len(sub),
            "correct": correct,
            "rejected": rejected,
            "wrong_class": len(sub) - correct - rejected,
            "displayed_as": dict(Counter(p["shown"] for p in sub
                                         if p["shown"] not in (c, OOD_RESULT))),
            "displayed_total": displayed_total,
            "precision": precision,
            "recall": recall,
            "f1": f1,
            "raw_correct": sum(p["raw"] == c for p in sub),
            "mean_similarity": sum(p["sim"] for p in sub) / len(sub),
        })

    correct = [p for p in cat if p["shown"] == p["true"]]
    rejected = [p for p in cat if p["shown"] == OOD_RESULT]
    silent = [p for p in cat if p["shown"] not in (p["true"], OOD_RESULT)]
    raw_wrong = [p for p in cat if p["raw"] != p["true"]]
    n_cls = len(per_class)

    stones = []
    for name in sorted({p["true"] for p in ood}):
        sub = [p for p in ood if p["true"] == name]
        acc = [p for p in sub if p["shown"] != OOD_RESULT]
        stones.append({
            "stone": name,
            "trials": len(sub),
            "rejected": len(sub) - len(acc),
            "accepted": len(acc),
            "rejection_rate": safe_div(len(sub) - len(acc), len(sub)),
            "displayed_as": dict(Counter(p["shown"] for p in acc)),
            "raw_displayed_as": dict(Counter(p["raw"] for p in sub)),
            "accepted_confidence": dict(Counter(confidence_band(p["conf"]) for p in acc)),
            "mean_similarity": sum(p["sim"] for p in sub) / len(sub),
        })
    ood_rej = sum(s["rejected"] for s in stones)

    def operating_point(t):
        acc = [p for p in cat if p["sim"] >= t]
        return {
            "threshold": t,
            "in_rejected": len(cat) - len(acc),
            "in_correct": sum(p["raw"] == p["true"] for p in acc),
            "in_silent": sum(p["raw"] != p["true"] for p in acc),
            "ood_rejected": sum(p["sim"] < t for p in ood),
        }

    return {
        "source": "src/modelo/resultados/detalhamento_predicoes.csv",
        "threshold": threshold,
        # limiar alternativo previsto no proprio arquivo de centroides (percentil da calibracao)
        "operating_point_calibration": operating_point(calibration_threshold),
        "n_classes": n_cls,
        "trials_total": len(photos),
        "in_domain": {
            "trials": len(cat),
            "correct": len(correct),
            "rejected": len(rejected),
            "wrong_class": len(silent),
            "accepted": len(cat) - len(rejected),
            "accuracy_displayed": safe_div(len(correct), len(cat)),
            "rejection_rate": safe_div(len(rejected), len(cat)),
            "silent_error_rate": safe_div(len(silent), len(cat)),
            "coverage": safe_div(len(cat) - len(rejected), len(cat)),
            "selective_accuracy": safe_div(len(correct), len(cat) - len(rejected)),
            "support_min": min(p["support"] for p in per_class),
            "support_max": max(p["support"] for p in per_class),
            "classes_perfect_recall": [p["class"] for p in per_class if p["recall"] == 1.0],
            "macro_precision": sum(p["precision"] for p in per_class) / n_cls,
            "macro_recall": sum(p["recall"] for p in per_class) / n_cls,
            "macro_f1": sum(p["f1"] for p in per_class) / n_cls,
            # classificador sem o detector: sempre exibe a classe de maior logit
            "raw_correct": len(cat) - len(raw_wrong),
            "raw_wrong": len(raw_wrong),
            "raw_accuracy": safe_div(len(cat) - len(raw_wrong), len(cat)),
            "raw_kappa": cohen_kappa([p["true"] for p in cat], [p["raw"] for p in cat], classes),
            # o que o detector fez com as fotos do catalogo que rejeitou
            "rejected_raw_wrong": sum(p["raw"] != p["true"] for p in rejected),
            "rejected_raw_correct": sum(p["raw"] == p["true"] for p in rejected),
            "similarity_min": min(p["sim"] for p in cat),
            "similarity_median": sorted(p["sim"] for p in cat)[len(cat) // 2],
            "correct_confidence": dict(Counter(confidence_band(p["conf"]) for p in correct)),
            "silent_confidence": dict(Counter(confidence_band(p["conf"]) for p in silent)),
        },
        "out_of_domain": {
            "trials": len(ood),
            "rejected": ood_rej,
            "accepted": len(ood) - ood_rej,
            "rejection_rate": safe_div(ood_rej, len(ood)),
            "stones": stones,
        },
        "rejection": {
            "total": len(rejected) + ood_rej,
            "on_out_of_domain": ood_rej,
            "on_in_domain": len(rejected),
            "precision": safe_div(ood_rej, len(rejected) + ood_rej),
        },
        "per_class": per_class,
        "threshold_sweep": [operating_point(t) for t in SWEEP],
    }


def auroc(pos, neg):
    """P(score de um positivo > score de um negativo), empates valendo 1/2 (Mann-Whitney)."""
    gt = sum((a > b) + 0.5 * (a == b) for a in pos for b in neg)
    return gt / (len(pos) * len(neg))


def score_comparison(photos, threshold):
    """Compara dois escores de rejeicao sobre o mesmo log (analise post hoc).

    - similaridade de cosseno com os prototipos (o que o app usa);
    - confianca do softmax da classe exibida (o baseline de Hendrycks e Gimpel, 2017).
    Aceitar = escore acima do corte. Positivos: foto do catalogo (para a rocha fora dele)
    ou foto do catalogo com classe certa (para os erros silenciosos).
    O log grava os dois escores sem arredondar. Empates, se houver, sao tratados por limiares
    nos valores distintos e entram com peso 1/2 na AUROC.
    """
    cat = [p for p in photos if p["in_catalogue"]]
    ood = [p for p in photos if not p["in_catalogue"]]
    ok = [p["raw"] == p["true"] for p in cat]
    scores = {"similarity": "sim", "confidence": "conf"}

    out = {"auroc_out_of_catalogue": {}, "auroc_silent_error": {}, "curves": {}, "matched": {}}
    for name, key in scores.items():
        s_cat = [p[key] for p in cat]
        s_ood = [p[key] for p in ood]
        out["auroc_out_of_catalogue"][name] = auroc(s_cat, s_ood)
        out["auroc_silent_error"][name] = auroc([s for s, k in zip(s_cat, ok) if k],
                                                [s for s, k in zip(s_cat, ok) if not k])
        # curvas: aceitar escore > t, para t em todos os valores distintos (e -inf)
        curve = []
        for t in [float("-inf")] + sorted(set(s_cat)):
            acc = [k for s, k in zip(s_cat, ok) if s > t]
            curve.append({
                "coverage": len(acc) / len(cat),
                "silent_among_shown": (sum(not k for k in acc) / len(acc)) if acc else None,
                "silent": sum(not k for k in acc),
                "ood_accepted_rate": sum(s > t for s in s_ood) / len(ood),
            })
        out["curves"][name] = curve

    # mesmo numero de fotos do catalogo rejeitadas que o detector do app rejeitou
    k = sum(p["sim"] < threshold for p in cat)
    out["matched"]["catalogue_rejected"] = k
    for name, key in scores.items():
        t = sorted(p[key] for p in cat)[k - 1]
        rej = [p[key] <= t for p in cat]
        out["matched"][name] = {
            "rejected": sum(rej),  # pode passar de k se houver empate no corte
            "rejected_wrong": sum(r and not g for r, g in zip(rej, ok)),
            "silent_left": sum((not r) and (not g) for r, g in zip(rej, ok)),
            "ood_rejected": sum(p[key] <= t for p in ood),
        }
    out["confidence_saturated"] = {
        # o app mostra 100%: Math.round(p * 100) == 100
        "catalogue": sum(p["conf"] >= 99.5 for p in cat),
        "catalogue_wrong": sum(p["conf"] >= 99.5 and not g for p, g in zip(cat, ok)),
        "out_of_catalogue": sum(p["conf"] >= 99.5 for p in ood),
    }
    return out


def plot_scores(comp, deployed, out_path):
    """(a) erros silenciosos entre as fotos exibidas e (b) aceitacao do Cristal, ambos em
    funcao da cobertura das fotos do catalogo, para os dois escores de rejeicao."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    ink, ink2 = "#191919", "#666666"
    style = {"similarity": ("Cosine similarity (deployed)", "#257de0", "-"),
             "confidence": ("Softmax confidence", "#f47230", "--")}
    fig, axes = plt.subplots(1, 2, figsize=(7.0, 2.6), dpi=300)
    panels = [("silent_among_shown", "Silent errors among shown (%)", "(a)"),
              ("ood_accepted_rate", "Cristal shown with a class (%)", "(b)")]
    for ax, (field, ylabel, tag) in zip(axes, panels):
        for name, (label, color, ls) in style.items():
            pts = [c for c in comp["curves"][name] if c["coverage"] >= 0.5 and c[field] is not None]
            ax.plot([100 * c["coverage"] for c in pts], [100 * c[field] for c in pts],
                    color=color, linestyle=ls, linewidth=1.4, label=label,
                    drawstyle="steps-post")
        x0, y0 = 100 * deployed["coverage"], 100 * deployed[field]
        ax.plot([x0], [y0], marker="o", markersize=5, color="#257de0",
                markeredgecolor="white", markeredgewidth=1.0, zorder=5)
        # rotulo numa area livre (canto superior esquerdo), com seta ate o ponto do app
        ax.annotate(f"app, $\\tau$ = {deployed['threshold']:.2f}", (x0, y0),
                    xytext=(0.42, 0.82), textcoords="axes fraction", ha="right",
                    fontsize=6.5, color=ink2,
                    arrowprops=dict(arrowstyle="-", color=ink2, linewidth=0.6,
                                    shrinkA=2, shrinkB=4))
        ax.set_xlim(50, 100.5)
        ax.set_ylim(bottom=0)
        ax.set_xlabel("Photographs of trained stones shown with a class (%)", fontsize=7.5, color=ink)
        ax.set_ylabel(ylabel, fontsize=7.5, color=ink)
        ax.tick_params(labelsize=6.5, colors=ink2, length=2)
        ax.grid(axis="y", color="#e6e6e6", linewidth=0.5)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        for side in ("left", "bottom"):
            ax.spines[side].set_color("#bbbbbb")
        ax.text(0.0, 1.02, tag, transform=ax.transAxes, fontsize=8, fontweight="bold",
                color=ink, va="bottom")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=2, fontsize=7, frameon=False,
               bbox_to_anchor=(0.5, 1.04), handlelength=2.4, labelcolor=ink)
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)


def plot_confusion(photos, classes, out_path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np

    rows = classes + sorted({p["true"] for p in photos if not p["in_catalogue"]})
    cols = classes + [OOD_RESULT]
    counts = np.zeros((len(rows), len(cols)), dtype=int)
    for p in photos:
        counts[rows.index(p["true"]), cols.index(p["shown"])] += 1

    x_labels = ["Out of domain" if c == OOD_RESULT else c for c in cols]
    y_labels = [r if r in classes else f"{r} (untrained)" for r in rows]
    fig, ax = plt.subplots(figsize=(8.6, 6.8), dpi=300)
    im = ax.imshow(counts, cmap="YlGnBu", aspect="auto")
    vmax = counts.max()
    for i in range(counts.shape[0]):
        for j in range(counts.shape[1]):
            v = counts[i, j]
            ax.text(j, i, str(v), ha="center", va="center", fontsize=9,
                    fontweight="bold" if v else "normal",
                    color="white" if v > 0.55 * vmax else ("#1a1a1a" if v else "#9a9a9a"))
    ax.set_xticks(range(len(x_labels)), x_labels, rotation=40, ha="right", fontsize=8.5)
    ax.set_yticks(range(len(y_labels)), y_labels, fontsize=8.5)
    # separa a coluna de rejeicao e a linha da rocha fora do catalogo
    ax.axvline(len(cols) - 1.5, color="#444444", linewidth=1.0)
    ax.axhline(len(classes) - 0.5, color="#444444", linewidth=1.0)
    ax.set_xlabel("Result of the app pipeline", fontsize=10, fontweight="bold")
    ax.set_ylabel("True stone", fontsize=10, fontweight="bold")
    cbar = fig.colorbar(im, ax=ax, fraction=0.04, pad=0.02)
    cbar.set_label("Photographs", fontsize=9)
    cbar.ax.tick_params(labelsize=8)
    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)


def plot_tradeoff(result, out_path):
    """Rejeicao das fotos do catalogo e da rocha fora dele em funcao do limiar.

    Paleta categorica validada (azul, laranja, verde-agua; dataviz/validate_palette.js);
    estilo de linha e rotulo direto como codificacao secundaria (impressao em cinza).
    """
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    sweep = [s for s in result["threshold_sweep"] if 0.60 <= s["threshold"] <= 0.95]
    n_in, n_ood = result["in_domain"]["trials"], result["out_of_domain"]["trials"]
    t = [s["threshold"] for s in sweep]
    series = [
        ("Trained stones rejected", [100 * s["in_rejected"] / n_in for s in sweep],
         "#257de0", "-"),
        ("Cristal rejected", [100 * s["ood_rejected"] / n_ood for s in sweep],
         "#f47230", "--"),
        ("Silent errors", [100 * s["in_silent"] / n_in for s in sweep],
         "#00b894", ":"),
    ]
    ink, ink2 = "#191919", "#666666"
    fig, ax = plt.subplots(figsize=(3.8, 2.8), dpi=300)
    for label, y, color, style in series:
        ax.plot(t, y, color=color, linestyle=style, linewidth=1.5, label=label)
    ax.axvline(result["threshold"], color=ink2, linewidth=0.8, linestyle=(0, (2, 2)))
    ax.text(result["threshold"] - 0.005, 97, f"deployed\nthreshold ({result['threshold']:.2f})",
            ha="right", va="top", fontsize=6.5, color=ink2)
    ax.set_xlim(0.60, 0.95)
    ax.set_ylim(0, 100)
    ax.set_xlabel("Cosine-similarity threshold", fontsize=7.5, color=ink)
    ax.set_ylabel("Share of photographs (%)", fontsize=7.5, color=ink)
    ax.tick_params(labelsize=6.5, colors=ink2, length=2)
    ax.grid(axis="y", color="#e6e6e6", linewidth=0.5)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color("#bbbbbb")
    ax.legend(fontsize=6.5, frameon=False, loc="lower center", bbox_to_anchor=(0.5, 1.0),
              ncol=3, handlelength=2.2, columnspacing=1.2, labelcolor=ink)
    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--log", type=pathlib.Path, default=DEFAULT_LOG)
    ap.add_argument("--centroids", type=pathlib.Path, default=DEFAULT_CENTROIDS)
    ap.add_argument("--out-json", type=pathlib.Path, default=SRC / "resultados" / "app_test.json")
    ap.add_argument("--fig-dir", type=pathlib.Path, default=SRC / "resultados" / "figuras")
    args = ap.parse_args()

    centroids = json.loads(args.centroids.read_text(encoding="utf-8"))
    classes, threshold = centroids["classes"], float(centroids["threshold"])
    photos = load_log(args.log, classes, threshold)
    calib = centroids["calibration_info"]
    p_key = f"p{int(calib['percentile_used'])}"
    result = analyze(photos, classes, threshold, float(calib["stats"][p_key]))
    result["score_comparison"] = score_comparison(photos, threshold)
    result["capture"] = capture_stats(photos)

    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n",
                             encoding="utf-8")
    plot_confusion(photos, classes, args.fig_dir / "fig7_app_test_confusion.png")
    plot_tradeoff(result, args.fig_dir / "fig8_threshold_tradeoff.png")
    d = result["in_domain"]
    deployed = {"threshold": threshold, "coverage": d["coverage"],
                "silent_among_shown": d["wrong_class"] / d["accepted"],
                "ood_accepted_rate": 1 - result["out_of_domain"]["rejection_rate"]}
    plot_scores(result["score_comparison"], deployed,
                args.fig_dir / "fig9_rejection_scores.png")

    d, o = result["in_domain"], result["out_of_domain"]
    print(f"catalogo: {d['correct']}/{d['trials']} corretas, {d['rejected']} rejeitadas, "
          f"{d['wrong_class']} classe errada (sem detector: {d['raw_correct']} corretas, "
          f"kappa {d['raw_kappa']:.4f})")
    print(f"fora do catalogo: {o['rejected']}/{o['trials']} rejeitadas")
    print(f"gravado: {args.out_json} e figuras em {args.fig_dir}")


if __name__ == "__main__":
    main()
