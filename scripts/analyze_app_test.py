"""Analisa o teste final do app StoneScan a partir do log por foto.

Entrada (uma linha por fotografia, gravada por modelo/scripts/evaluation/avaliar_teste_app.py):
  modelo/resultados/detalhamento_predicoes.csv
    classe_real, classe_predita_bruta, confianca_bruta_pct, similaridade_cosseno,
    status_dominio, resultado_final_app, data_captura, md5, ...
e o arquivo de centroides que o app usa (limiar do detector de fora do dominio):
  app/assets/rock_centroids.json

Saidas:
  - resultados/app_test.json: contagens e taxas cruas (sem arredondar) e intervalos de 95%
    por bootstrap que reamostra sequencias de captura inteiras;
  - resultados/figuras/fig7_app_test_confusion.pdf: matriz do pipeline do app, em ingles;
  - resultados/figuras/fig8_threshold_tradeoff.pdf: rejeicao em funcao do limiar;
  - resultados/figuras/fig9_rejection_scores.pdf: similaridade x confianca do softmax.

O log tambem traz fotos de uma rocha fora das oito classes (marcada "(fora do catalogo)" em
classe_real). O artigo analisa so as fotos das oito classes (decisao dos autores, 2026-12-20):
o log inteiro e conferido contra o limiar e o resultado do app, e as demais fotos saem antes de
qualquer conta. O app_test.json registra quantas sairam.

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
    """Metricas do pipeline do app sobre as fotos das oito classes (ja filtradas em main)."""
    if not all(p["in_catalogue"] for p in photos):
        raise ValueError("analyze recebe so fotos das classes treinadas")
    cat = photos

    per_class = []
    for c in classes:
        sub = [p for p in cat if p["true"] == c]
        correct = sum(p["shown"] == c for p in sub)
        rejected = sum(p["shown"] == OOD_RESULT for p in sub)
        displayed_total = sum(p["shown"] == c for p in cat)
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

    def operating_point(t):
        acc = [p for p in cat if p["sim"] >= t]
        return {
            "threshold": t,
            "in_rejected": len(cat) - len(acc),
            "in_correct": sum(p["raw"] == p["true"] for p in acc),
            "in_silent": sum(p["raw"] != p["true"] for p in acc),
        }

    return {
        "source": "src/modelo/resultados/detalhamento_predicoes.csv",
        "threshold": threshold,
        # limiar alternativo previsto no proprio arquivo de centroides (percentil da calibracao)
        "operating_point_calibration": operating_point(calibration_threshold),
        "n_classes": n_cls,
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
            # o que o detector fez com as fotos que rejeitou
            "rejected_raw_wrong": sum(p["raw"] != p["true"] for p in rejected),
            "rejected_raw_correct": sum(p["raw"] == p["true"] for p in rejected),
            "similarity_min": min(p["sim"] for p in cat),
            "similarity_median": sorted(p["sim"] for p in cat)[len(cat) // 2],
            "correct_confidence": dict(Counter(confidence_band(p["conf"]) for p in correct)),
            "silent_confidence": dict(Counter(confidence_band(p["conf"]) for p in silent)),
        },
        "per_class": per_class,
        "threshold_sweep": [operating_point(t) for t in SWEEP],
    }


def capture_sequences(photos, gap_s=60):
    """Fotos de uma mesma rocha separadas por no maximo gap_s segundos formam uma sequencia
    (o mesmo criterio de capture_stats)."""
    seqs = []
    for name in sorted({p["true"] for p in photos}):
        sub = sorted((p for p in photos if p["true"] == name), key=lambda p: p["taken"])
        cur = [sub[0]]
        for a, b in zip(sub, sub[1:]):
            if (b["taken"] - a["taken"]).total_seconds() > gap_s:
                seqs.append(cur)
                cur = []
            cur.append(b)
        seqs.append(cur)
    return seqs


def cluster_bootstrap(photos, threshold, n_boot=2000, seed=42, level=0.95):
    """Intervalos por bootstrap percentil reamostrando sequencias de captura inteiras.

    As fotos de uma sequencia (mesma rocha, intervalos curtos, mesma luz) nao sao
    independentes; reamostrar foto a foto daria intervalos estreitos demais. Com poucas
    sequencias, os intervalos sao largos e so aproximados."""
    import random

    def stats(ps):
        n = len(ps)
        correct = sum(p["shown"] == p["true"] for p in ps)
        rejected = sum(p["sim"] < threshold for p in ps)
        ok = [p["raw"] == p["true"] for p in ps]
        out = {"accuracy_displayed": correct / n, "rejection_rate": rejected / n,
               "silent_error_rate": (n - correct - rejected) / n}
        if all(ok) or not any(ok):
            return out  # sem erro (ou sem acerto) na reamostra: AUROC indefinida
        for name, key in (("similarity", "sim"), ("confidence", "conf")):
            out[f"auroc_{name}"] = auroc([p[key] for p, k in zip(ps, ok) if k],
                                         [p[key] for p, k in zip(ps, ok) if not k])
        out["auroc_difference"] = out["auroc_similarity"] - out["auroc_confidence"]
        return out

    seqs = capture_sequences(photos)
    rng = random.Random(seed)
    samples = []
    for _ in range(n_boot):
        draw = []
        for _ in range(len(seqs)):
            draw += rng.choice(seqs)
        samples.append(stats(draw))
    lo_q, hi_q = (1 - level) / 2, 1 - (1 - level) / 2
    out = {"sequences": len(seqs), "resamples": n_boot, "seed": seed, "level": level,
           "point": stats(photos), "intervals": {}}
    for key in out["point"]:
        vals = sorted(s[key] for s in samples if key in s)
        out["intervals"][key] = {
            "low": vals[int(lo_q * len(vals))],
            "high": vals[min(len(vals) - 1, int(hi_q * len(vals)))],
            "valid_resamples": len(vals),
        }
    return out


def auroc(pos, neg):
    """P(score de um positivo > score de um negativo), empates valendo 1/2 (Mann-Whitney)."""
    gt = sum((a > b) + 0.5 * (a == b) for a in pos for b in neg)
    return gt / (len(pos) * len(neg))


def score_comparison(photos, threshold):
    """Compara dois escores de rejeicao sobre o mesmo log (analise post hoc).

    - similaridade de cosseno com os prototipos (o que o app usa);
    - confianca do softmax da classe exibida (o baseline de Hendrycks e Gimpel, 2017).
    Aceitar = escore acima do corte. Positivos: foto com a classe certa; negativos: foto que
    o classificador sozinho exibiria com a classe errada (erro silencioso).
    O log grava os dois escores sem arredondar. Empates, se houver, sao tratados por limiares
    nos valores distintos e entram com peso 1/2 na AUROC.
    """
    cat = photos
    ok = [p["raw"] == p["true"] for p in cat]
    scores = {"similarity": "sim", "confidence": "conf"}

    out = {"auroc_silent_error": {}, "curves": {}, "matched": {}}
    for name, key in scores.items():
        s_cat = [p[key] for p in cat]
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
            })
        out["curves"][name] = curve

    # mesmo numero de fotos rejeitadas que o detector do app rejeitou
    k = sum(p["sim"] < threshold for p in cat)
    out["matched"]["catalogue_rejected"] = k
    for name, key in scores.items():
        t = sorted(p[key] for p in cat)[k - 1]
        rej = [p[key] <= t for p in cat]
        out["matched"][name] = {
            "rejected": sum(rej),  # pode passar de k se houver empate no corte
            "rejected_wrong": sum(r and not g for r, g in zip(rej, ok)),
            "silent_left": sum((not r) and (not g) for r, g in zip(rej, ok)),
        }
    out["confidence_saturated"] = {
        # o app mostra 100%: Math.round(p * 100) == 100
        "catalogue": sum(p["conf"] >= 99.5 for p in cat),
        "catalogue_wrong": sum(p["conf"] >= 99.5 and not g for p, g in zip(cat, ok)),
    }
    return out


def _pyplot():
    """matplotlib para figuras do artigo: PDF vetorial com fontes TrueType embutidas (Type 42;
    as Type 3 do padrao costumam ser recusadas na producao) e tamanho igual ao impresso, para
    que o corpo da fonte no PDF seja o do papel (minimo de 7 pt)."""
    import matplotlib
    matplotlib.use("Agg")
    matplotlib.rcParams.update({"pdf.fonttype": 42, "ps.fonttype": 42,
                                "font.family": "DejaVu Sans", "font.size": 7.5})
    import matplotlib.pyplot as plt
    return plt


INK, INK2 = "#191919", "#555555"  # INK2: cinza com contraste suficiente para marcas e rotulos


def _axes_style(ax):
    ax.tick_params(labelsize=7, colors=INK2, length=2)
    ax.grid(axis="y", color="#e6e6e6", linewidth=0.5)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color("#bbbbbb")


def plot_scores(comp, deployed, out_path):
    """Erros silenciosos entre as fotos exibidas em funcao da cobertura, para os dois
    escores de rejeicao. Largura de uma coluna."""
    plt = _pyplot()
    style = {"similarity": ("Cosine similarity (deployed)", "#257de0", "-"),
             "confidence": ("Softmax confidence", "#f47230", "--")}
    fig, ax = plt.subplots(figsize=(3.35, 2.45))
    for name, (label, color, ls) in style.items():
        pts = [c for c in comp["curves"][name]
               if c["coverage"] >= 0.5 and c["silent_among_shown"] is not None]
        ax.plot([100 * c["coverage"] for c in pts], [100 * c["silent_among_shown"] for c in pts],
                color=color, linestyle=ls, linewidth=1.3, label=label, drawstyle="steps-post")
    x0, y0 = 100 * deployed["coverage"], 100 * deployed["silent_among_shown"]
    ax.plot([x0], [y0], marker="o", markersize=4.5, color="#257de0",
            markeredgecolor="white", markeredgewidth=0.9, zorder=5)
    ax.annotate(f"app, $\\tau$ = {deployed['threshold']:.2f}", (x0, y0),
                xytext=(0.97, 0.16), textcoords="axes fraction", ha="right",
                fontsize=7, color=INK2,
                arrowprops=dict(arrowstyle="-", color=INK2, linewidth=0.6,
                                shrinkA=2, shrinkB=4))
    ax.set_xlim(50, 100.5)
    ax.set_ylim(bottom=0)
    ax.set_xlabel("Photographs shown with a class (%)", fontsize=7.5, color=INK)
    ax.set_ylabel("Silent errors among shown (%)", fontsize=7.5, color=INK)
    _axes_style(ax)
    ax.legend(loc="upper left", fontsize=7, frameon=False, handlelength=2.4, labelcolor=INK)
    fig.tight_layout(pad=0.2)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path)
    plt.close(fig)


def plot_confusion(photos, classes, out_path):
    """Matriz de confusao do teste. Largura de 0,74 do texto (~5,2 in)."""
    plt = _pyplot()
    import numpy as np

    rows = classes
    cols = classes + [OOD_RESULT]
    counts = np.zeros((len(rows), len(cols)), dtype=int)
    for p in photos:
        counts[rows.index(p["true"]), cols.index(p["shown"])] += 1

    x_labels = ["Rejected" if c == OOD_RESULT else c for c in cols]
    y_labels = [f"{r} ({counts[i].sum()})" for i, r in enumerate(rows)]  # n de cada linha
    fig, ax = plt.subplots(figsize=(5.2, 3.45))
    ax.imshow(counts, cmap="YlGnBu", aspect="auto")
    vmax = counts.max()
    for i in range(counts.shape[0]):
        for j in range(counts.shape[1]):
            v = counts[i, j]
            ax.text(j, i, str(v), ha="center", va="center", fontsize=7.5,
                    fontweight="bold" if v else "normal",
                    color="white" if v > 0.55 * vmax else ("#1a1a1a" if v else "#8a8a8a"))
    ax.set_xticks(range(len(x_labels)), x_labels, rotation=40, ha="right", fontsize=7)
    ax.set_yticks(range(len(y_labels)), y_labels, fontsize=7)
    ax.tick_params(length=2)
    # separa a coluna de rejeicao
    ax.axvline(len(cols) - 1.5, color="#444444", linewidth=0.9)
    ax.set_xlabel("Result of the app pipeline", fontsize=8, fontweight="bold")
    ax.set_ylabel("True stone (photographs)", fontsize=8, fontweight="bold")
    fig.tight_layout(pad=0.2)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path)
    plt.close(fig)


def plot_tradeoff(result, out_path):
    """Fotos rejeitadas e erros silenciosos em funcao do limiar. Largura de uma coluna.

    Cores da paleta categorica validada (azul e verde-agua; dataviz/validate_palette.js);
    estilo de linha e rotulo direto como codificacao secundaria (impressao em cinza).
    A curva de erros silenciosos e pontilhada; a linha vertical do limiar, tracejada.
    """
    plt = _pyplot()
    sweep = [s for s in result["threshold_sweep"] if 0.60 <= s["threshold"] <= 0.95]
    n_in = result["in_domain"]["trials"]
    t = [s["threshold"] for s in sweep]
    series = [
        ("Rejected", [100 * s["in_rejected"] / n_in for s in sweep], "#257de0", "-"),
        ("Silent errors", [100 * s["in_silent"] / n_in for s in sweep], "#00b894", ":"),
    ]
    fig, ax = plt.subplots(figsize=(3.35, 2.45))
    for label, y, color, style in series:
        ax.plot(t, y, color=color, linestyle=style, linewidth=1.5, label=label)
    ax.axvline(result["threshold"], color=INK2, linewidth=0.8, linestyle=(0, (4, 2)))
    # eixo y ate a dezena acima do maior valor, para a curva nao ficar espremida no rodape
    top = 10 * (int(max(max(y) for _, y, _, _ in series) // 10) + 1)
    ax.text(result["threshold"] - 0.005, 0.97 * top,
            f"deployed\nthreshold ({result['threshold']:.2f})",
            ha="right", va="top", fontsize=7, color=INK2)
    ax.set_xlim(0.60, 0.95)
    ax.set_ylim(0, top)
    ax.set_xlabel("Cosine-similarity threshold", fontsize=7.5, color=INK)
    ax.set_ylabel("Share of photographs (%)", fontsize=7.5, color=INK)
    _axes_style(ax)
    ax.legend(fontsize=7, frameon=False, loc="lower center", bbox_to_anchor=(0.5, 1.0),
              ncol=2, handlelength=2.2, columnspacing=1.2, labelcolor=INK)
    fig.tight_layout(pad=0.2)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path)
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
    logged = load_log(args.log, classes, threshold)
    photos = [p for p in logged if p["in_catalogue"]]
    calib = centroids["calibration_info"]
    p_key = f"p{int(calib['percentile_used'])}"
    result = analyze(photos, classes, threshold, float(calib["stats"][p_key]))
    result["score_comparison"] = score_comparison(photos, threshold)
    result["capture"] = capture_stats(photos)
    result["bootstrap"] = cluster_bootstrap(photos, threshold)
    result["log_photos"] = len(logged)
    result["excluded_outside_classes"] = len(logged) - len(photos)

    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n",
                             encoding="utf-8")
    plot_confusion(photos, classes, args.fig_dir / "fig7_app_test_confusion.pdf")
    plot_tradeoff(result, args.fig_dir / "fig8_threshold_tradeoff.pdf")
    d = result["in_domain"]
    deployed = {"threshold": threshold, "coverage": d["coverage"],
                "silent_among_shown": d["wrong_class"] / d["accepted"]}
    plot_scores(result["score_comparison"], deployed,
                args.fig_dir / "fig9_rejection_scores.pdf")

    print(f"oito classes: {d['correct']}/{d['trials']} corretas, {d['rejected']} rejeitadas, "
          f"{d['wrong_class']} classe errada (sem detector: {d['raw_correct']} corretas, "
          f"kappa {d['raw_kappa']:.4f}); {result['excluded_outside_classes']} fotos do log "
          f"fora das oito classes nao entram")
    print(f"gravado: {args.out_json} e figuras em {args.fig_dir}")


if __name__ == "__main__":
    main()
