"""Gera latex/numeros.tex e latex/tabelas/*.tex a partir dos resultados em src/.

Toda a formatacao (casas decimais, %, separador de milhar em ingles) mora aqui.
Nada destes arquivos gerados deve ser editado a mao: corrija a entrada e rode de novo.

Fontes:
  - src/resultados/app_test.json (teste final do app; gerado por src/scripts/analyze_app_test.py
    a partir do log por foto src/modelo/resultados/detalhamento_predicoes.csv)
  - src/resultados/validacao_cruzada/ (saidas de modelo/scripts/evaluation/
    validacao_cruzada_sem_copias.py: sem-copias, com-copias e bloco10)
  - src/modelo/resultados/copias-no-treino.csv (fotos repetidas retiradas da validacao cruzada)
  - src/app/assets/rock_centroids.json (prototipos e limiar do detector usados pelo app)
  - src/resultados/conferencia_prototipos.json (confere_prototipos.py: prototipos refeitos)
  - src/resultados/versao_anterior_app.json (simula_versao_anterior.py: entrada antiga do app)
  - src/app/src/services/rockApiService.js (fichas tecnicas do catalogo do app)

Uso: python scripts/generate_numbers.py [--latex-dir <pasta>]

Sem --latex-dir, grava em ../latex quando a fonte do artigo esta ao lado desta pasta (o
monorepo do artigo) e, fora dele, em resultados/latex/, dentro do proprio repositorio.
"""
import argparse
import csv
import datetime
import json
import pathlib
import re
import shutil
from decimal import Decimal, ROUND_HALF_UP

HERE = pathlib.Path(__file__).resolve().parent
SRC = HERE.parent
PAPER_LATEX = SRC.parent / "latex"
DEFAULT_LATEX = (PAPER_LATEX if (PAPER_LATEX / "main.tex").exists()
                 else SRC / "resultados" / "latex")

# Nome curto de cada classe nos nomes de macro (macro nao aceita digito nem acento).
CLASS_KEYS = {
    "Granito Cinza Castelo": "Cinza",
    "Granito Branco Itaúnas": "Branco",
    "Granito Preto Via Láctea": "Preto",
    "Mármore Arabescato Super White": "Arabescato",
    "Mármore Matarazzo": "Matarazzo",
    "Quartzito Perla": "Perla",
    "Quartzito Wakanda": "Wakanda",
    "Quartzito Verde Gaya": "Gaya",
}
# Nome da mesma rocha no catalogo do app, quando difere do nome da classe do modelo.
CATALOGUE_NAME = {"Mármore Arabescato Super White": "Mármore Arabescato"}
SMALL_WORDS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
               "ten"]
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December"]
ORDINALS = {1: "1st", 2: "2nd", 3: "3rd"}
# Chapas fotografadas por rocha no teste de campo: estimativa da fotografa (I.F.S.), repassada
# pelo autor correspondente em 18/12/2026 ("aproximadamente 20 chapas" de cada rocha). A chapa
# de cada foto nao foi registrada, por isso o texto atribui o numero a ela.
SLABS_PER_STONE_REPORTED = 20
TEX_ACCENTS = {"á": r"\'a", "é": r"\'e", "í": r"\'{\i}", "ó": r"\'o", "ú": r"\'u",
               "ã": r"\~a", "õ": r"\~o", "ç": r"\c{c}", "â": r"\^a", "ê": r"\^e"}

# Traducao das fichas do catalogo (rockApiService.js) para o ingles do manuscrito.
MINERAL_EN = {
    "Granito": "Granite",
    "Monzogranito": "Monzogranite",
    "Diopsídio anfibolito com titanita": "Diopside amphibolite with titanite",
    "Calcário": "Limestone",
    "Mármore dolomítico": "Dolomitic marble",
    "Quartzito": "Quartzite",
}
GROUP_EN = {"Granito": "Granite", "Mármore": "Marble", "Quartzito": "Quartzite"}
USE_EN = {
    "Pisos de alto tráfego": "high-traffic floors",
    "Pisos de baixo tráfego": "low-traffic floors",
    "Áreas externas e internas": "indoor and outdoor areas",
    "Lavabos": "washbasins",
    "Lavabos (com impermeabilização)": "washbasins (sealed)",
    "Bancadas": "countertops",
    "Bancadas (com impermeabilização)": "countertops (sealed)",
    "Áreas gourmets": "gourmet areas",
    "Escadas": "stairs",
    "Fachadas de áreas externas e internas": "facades",
    "Paredes internas": "interior walls",
    "Divisórias": "partitions",
}


def tex(text):
    return "".join(TEX_ACCENTS.get(ch, ch) for ch in text)


def rounded(value, places):
    q = Decimal(1).scaleb(-places)
    return Decimal(str(value)).quantize(q, rounding=ROUND_HALF_UP)


def pct(rate, places=1):
    return f"{rounded(rate * 100, places)}\\%"


def dec(value, places=3):
    return f"{rounded(value, places)}"


def count(n):
    return f"{n:,}"


def words(n):
    return SMALL_WORDS[n] if 0 <= n < len(SMALL_WORDS) else count(n)


def day(iso, year=False):
    """2026-10-28 -> 28 October (2026)."""
    d = datetime.date.fromisoformat(iso)
    return f"{d.day} {MONTHS[d.month - 1]}" + (f" {d.year}" if year else "")


# ------------------------------------------------------------------ entradas

def parse_report(path):
    text = path.read_text(encoding="utf-8")

    def grab(pattern):
        m = re.search(pattern, text)
        if not m:
            raise ValueError(f"padrao nao encontrado em {path.name}: {pattern}")
        return m.groups()

    lab_acc, lab_n = grab(r"Accuracy \(Lab\):\s+([\d.]+) \((\d+) samples\)")
    app_acc, app_n = grab(r"Accuracy \(Applied\):\s+([\d.]+) \((\d+) samples\)")
    (overall,) = grab(r"Overall Accuracy:\s+([\d.]+)")
    (kappa,) = grab(r"Kappa Score:\s+([\d.]+)")
    per_class = []
    for name in CLASS_KEYS:
        m = re.search(re.escape(name) + r"\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+(\d+)", text)
        if not m:
            raise ValueError(f"classe {name} nao encontrada em {path.name}")
        p, r, f, s = m.groups()
        per_class.append({"class": name, "precision": float(p), "recall": float(r),
                          "f1": float(f), "support": int(s)})
    m = re.search(r"macro avg\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+(\d+)", text)
    macro = dict(zip(["precision", "recall", "f1"], map(float, m.groups()[:3])))
    n = int(lab_n) + int(app_n)
    if sum(c["support"] for c in per_class) != n:
        raise ValueError("suportes por classe nao somam o total do relatorio")
    return {
        "acc": float(overall), "kappa": float(kappa),
        "acc_lab": float(lab_acc), "n_lab": int(lab_n),
        "acc_applied": float(app_acc), "n_applied": int(app_n),
        "n": n, "per_class": per_class, "macro": macro,
    }


def parse_origin(origin_csv, folder):
    """Origem das fotos de rochas instaladas: da equipe (as do teste de julho) ou da internet.

    So as da equipe estao no Kaggle; as da internet entraram no treino e nao sao redistribuidas.
    """
    with open(origin_csv, encoding="utf-8", newline="") as fh:
        origin = {r["arquivo"]: r["origem"] for r in csv.DictReader(fh)}
    if set(origin.values()) != {"equipe", "internet"}:
        raise ValueError(f"origem desconhecida em {origin_csv.name}")

    def applied(run):
        with open(folder / run / "predicoes.csv", encoding="utf-8", newline="") as fh:
            return [r["arquivo"] for r in csv.DictReader(fh) if r["arquivo"].split("/")[1].endswith("-a")]

    every, used = applied("com-copias"), applied("sem-copias")
    if sorted(every) != sorted(origin):
        raise ValueError(f"{origin_csv.name} nao lista exatamente as fotos aplicadas do dataset")
    return {f"{scope}_{o}": sum(origin[a] == o for a in photos)
            for scope, photos in (("ds", every), ("cv", used)) for o in ("equipe", "internet")}


def parse_cross_validation(folder, copies_csv, origin_csv):
    """Relatorio principal (sem as fotos repetidas) e os dois controles."""
    cv = parse_report(folder / "sem-copias" / "classification_report.txt")
    cv["origin"] = parse_origin(origin_csv, folder)
    if cv["origin"]["cv_equipe"] + cv["origin"]["cv_internet"] != cv["n_applied"]:
        raise ValueError("origem das fotos aplicadas nao bate com o relatorio da validacao cruzada")
    runs = {k: json.loads((folder / k / "resumo.json").read_text(encoding="utf-8"))
            for k in ("sem-copias", "com-copias", "bloco10")}
    with open(copies_csv, encoding="utf-8", newline="") as fh:
        removed = [r["tipo"] for r in csv.DictReader(fh) if r["manter"] == "nao"]
    cv["dup_identical"] = removed.count("arquivo identico")
    cv["dup_resaved"] = removed.count("mesma imagem salva de novo")
    if cv["dup_identical"] + cv["dup_resaved"] != len(removed):
        raise ValueError(f"tipo de repeticao desconhecido em {copies_csv.name}")
    cv["n_all"] = runs["com-copias"]["fotos"]
    if not (cv["n"] == runs["sem-copias"]["fotos"] == runs["bloco10"]["fotos"]
            == cv["n_all"] - len(removed)):
        raise ValueError("total de fotos da validacao cruzada nao bate com a lista de repetidas")
    cv["with_copies"], cv["blocks"] = runs["com-copias"], runs["bloco10"]
    return cv


def parse_catalogue(path):
    """Fichas das oito classes no catalogo do app (lista JS de objetos literais)."""
    text = path.read_text(encoding="utf-8")
    string = r"'((?:[^'\\]|\\.)*)'"
    sheets = {}
    for cls in CLASS_KEYS:
        name = CATALOGUE_NAME.get(cls, cls)
        m = re.search(r"name:\s*'" + re.escape(name) + r"',.*?category:\s*" + string
                      + r",\s*characteristics:\s*\[(.*?)\],\s*applications:\s*\[(.*?)\]",
                      text, re.S)
        if not m:
            raise ValueError(f"ficha de {name} nao encontrada em {path.name}")
        category, chars, apps = m.groups()
        fields = {k.replace("\\'", "'"): v for k, v in
                  re.findall(r"name:\s*" + string + r",\s*value:\s*" + string, chars)}
        uses = re.findall(string, apps)
        missing = [u for u in uses if u not in USE_EN]
        if missing or fields.get("Classificação mineral") not in MINERAL_EN:
            raise ValueError(f"{name}: traducao ausente para {missing or fields}")
        sheets[cls] = {"group": category, "fields": fields, "uses": uses}
    # rochas fora do catalogo do modelo, mas com ficha no app (ex.: Cristal): so grupo e usos
    for m in re.finditer(r"name:\s*" + string + r",.*?category:\s*" + string
                         + r",.*?applications:\s*\[(.*?)\]", text, re.S):
        name, category, apps = m.groups()
        if name not in sheets and name not in CATALOGUE_NAME.values() and "name:" not in apps:
            sheets[name] = {"group": category, "fields": {}, "uses": re.findall(string, apps)}
    n_sheets = len(re.findall(r"^\s{4}name:\s*'", text, re.M))
    return sheets, n_sheets


# ------------------------------------------------------------------ macros

def model_size(tflite, cache):
    """Tamanho do .tflite do app. O arquivo e local (fora do git): quando existe, o valor e
    gravado em cache; numa copia sem o modelo, o cache e a fonte."""
    if tflite.exists():
        info = {"file": tflite.name, "bytes": tflite.stat().st_size}
        cache.write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")
        return info
    return json.loads(cache.read_text(encoding="utf-8"))


def build_macros(app, cv, centroids, n_sheets, model, protos, previous):
    m = {}
    m["appCatalogueN"] = count(n_sheets)
    m["modelSizeMB"] = dec(model["bytes"] / 1e6, 1)
    d, o, r = app["in_domain"], app["out_of_domain"], app["rejection"]
    m["appThreshold"] = dec(app["threshold"], 2)
    m["appTrialsTotal"] = count(app["trials_total"])
    m["appTrialsIn"] = count(d["trials"])
    m["appTrialsOod"] = count(o["trials"])
    m["appSupportMin"] = count(d["support_min"])
    m["appSupportMax"] = count(d["support_max"])
    m["appCorrectIn"] = count(d["correct"])
    m["appRejectedIn"] = count(d["rejected"])
    m["appWrongIn"] = count(d["wrong_class"])
    m["appAcceptedIn"] = count(d["accepted"])
    m["appAccIn"] = pct(d["accuracy_displayed"])
    m["appRejRateIn"] = pct(d["rejection_rate"])
    m["appSilentRateIn"] = pct(d["silent_error_rate"])
    m["appCoverageIn"] = pct(d["coverage"])
    m["appSelectiveAccIn"] = pct(d["selective_accuracy"])
    m["appMacroPrec"] = dec(d["macro_precision"])
    m["appMacroRecall"] = dec(d["macro_recall"])
    m["appMacroFOne"] = dec(d["macro_f1"])
    perfect = d["classes_perfect_recall"]
    m["appPerfectClasses"] = words(len(perfect))
    names = [tex(c) for c in perfect]
    m["appPerfectClassesList"] = (", ".join(names[:-1]) + " and " + names[-1]
                                  if len(names) > 1 else "".join(names))

    # classificador sem o detector e efeito do detector
    m["appRawCorrect"] = count(d["raw_correct"])
    m["appRawWrong"] = count(d["raw_wrong"])
    m["appRawAcc"] = pct(d["raw_accuracy"], 2)
    m["appRawKappa"] = dec(d["raw_kappa"], 4)
    m["appRejRawWrong"] = words(d["rejected_raw_wrong"])
    m["appRejRawCorrect"] = words(d["rejected_raw_correct"])
    m["appCatSimMedian"] = dec(d["similarity_median"])
    for band in ("high", "moderate", "low"):
        cap = band.capitalize()
        m[f"appSilent{cap}"] = count(d["silent_confidence"].get(band, 0))
        m[f"appCorrect{cap}"] = count(d["correct_confidence"].get(band, 0))
    m["appCorrectHighRate"] = pct(d["correct_confidence"].get("high", 0) / d["correct"])

    m["appOodRejected"] = count(o["rejected"])
    m["appOodAccepted"] = count(o["accepted"])
    m["appOodRejRate"] = pct(o["rejection_rate"])
    m["appOodAcceptRate"] = pct(o["accepted"] / o["trials"])
    if len(o["stones"]) != 1:
        raise ValueError("o texto descreve uma unica rocha fora do catalogo; revise o texto")
    stone = o["stones"][0]
    top_name, top_n = max(stone["displayed_as"].items(), key=lambda kv: kv[1])
    m["appOodTopName"] = tex(top_name)
    m["appOodTopCount"] = count(top_n)
    m["appOodTopPct"] = pct(top_n / stone["trials"])
    for name, n in stone["displayed_as"].items():
        m[f"appOodAs{CLASS_KEYS[name]}"] = count(n)
    raw_top, raw_top_n = max(stone["raw_displayed_as"].items(), key=lambda kv: kv[1])
    m["appOodRawTopName"] = tex(raw_top)
    m["appOodRawTopCount"] = count(raw_top_n)
    m["appOodRawClasses"] = words(len(stone["raw_displayed_as"]))
    m["appOodAcceptedHigh"] = count(stone["accepted_confidence"].get("high", 0))
    m["appOodMeanSim"] = dec(stone["mean_similarity"])

    m["appRejTotal"] = count(r["total"])
    m["appRejPrecision"] = pct(r["precision"])

    # captura das fotos do teste
    cap = app["capture"]
    m["appGapMedian"] = dec(cap["median_gap_s"], 0)
    m["appSlabsReported"] = count(SLABS_PER_STONE_REPORTED)
    if cap["first"][:4] != cap["last"][:4]:
        raise ValueError("o texto cita o ano uma vez so; revise o periodo das fotos")
    m["appFirstDate"], m["appLastDate"] = day(cap["first"]), day(cap["last"], year=True)
    preto = next(s for s in cap["stones"] if s["stone"] == "Granito Preto Via Láctea")["days"]
    if len(preto) != 1:
        raise ValueError("o texto descreve um unico dia para a Preto Via Lactea; revise o texto")
    m["appPretoDate"] = day(preto[0]["day"])
    wak = next(s for s in cap["stones"] if s["stone"] == "Quartzito Wakanda")["days"]
    if len(wak) != 2:
        raise ValueError("o texto descreve duas idas ao patio para a Wakanda; revise o texto")
    for tag, visit in zip(("One", "Two"), wak):
        m[f"appWakandaDay{tag}"] = count(visit["photos"])
        m[f"appWakandaDay{tag}AsCinza"] = words(visit["shown"].get("Granito Cinza Castelo", 0))

    for p in app["per_class"]:
        k = CLASS_KEYS[p["class"]]
        m[f"appSupport{k}"] = count(p["support"])
        m[f"appRecall{k}"] = pct(p["recall"])
        m[f"appPrec{k}"] = pct(p["precision"])
        m[f"appRej{k}"] = count(p["rejected"])
        m[f"appWrong{k}"] = count(p["wrong_class"])
        m[f"appSim{k}"] = dec(p["mean_similarity"])
        for other, n in p["displayed_as"].items():
            m[f"app{k}As{CLASS_KEYS[other]}"] = count(n)

    # limiar alternativo: o percentil de calibracao registrado no arquivo de centroides
    cal = app["operating_point_calibration"]
    m["calThreshold"] = dec(cal["threshold"])
    m["calInRejected"] = count(cal["in_rejected"])
    m["calInRejRate"] = pct(cal["in_rejected"] / d["trials"])
    m["calInSilent"] = words(cal["in_silent"])
    m["calOodRejected"] = count(cal["ood_rejected"])
    m["calOodRejRate"] = pct(cal["ood_rejected"] / o["trials"])

    # detector: prototipos e calibracao gravados no arquivo usado pelo app
    info = centroids["calibration_info"]
    pctl = int(info["percentile_used"])
    m["detPrototypes"] = words(int(centroids["n_prototypes_per_class"]))
    m["detEmbeddingDim"] = count(int(centroids["embedding_dim"]))
    m["detCalibN"] = count(int(info["total_samples"]))
    m["detPercentile"] = ORDINALS.get(pctl, f"{pctl}th")
    m["detCalibPct"] = dec(info["stats"][f"p{pctl}"])
    m["detCalibPOne"] = dec(info["stats"]["p1"])
    m["detCalibMedian"] = dec(info["stats"]["median"])
    m["detTrainRejected"] = words(protos["training_rejected_at_threshold"])
    m["appOldSimMedian"] = dec(previous["similarity_median"]["previous_input"])

    # validacao cruzada do modelo de 8 classes
    m["cvAcc"] = pct(cv["acc"], 2)
    m["cvKappa"] = dec(cv["kappa"], 4)
    m["cvN"] = count(cv["n"])
    m["cvAccLab"] = pct(cv["acc_lab"], 2)
    m["cvNLab"] = count(cv["n_lab"])
    m["cvAccApplied"] = pct(cv["acc_applied"], 2)
    m["cvNApplied"] = count(cv["n_applied"])
    m["cvNAppliedTeam"] = count(cv["origin"]["cv_equipe"])
    m["cvNAppliedWeb"] = count(cv["origin"]["cv_internet"])
    m["cvNPublic"] = count(cv["n_lab"] + cv["origin"]["cv_equipe"])
    m["dsNAppliedTeam"] = count(cv["origin"]["ds_equipe"])
    m["dsNAppliedWeb"] = count(cv["origin"]["ds_internet"])
    m["cvMacroFOne"] = dec(cv["macro"]["f1"], 4)
    m["dsN"] = count(cv["n_all"])
    m["dsDup"] = count(cv["dup_identical"] + cv["dup_resaved"])
    m["dsDupIdentical"] = count(cv["dup_identical"])
    m["dsDupResaved"] = count(cv["dup_resaved"])
    m["cvAccWithCopies"] = pct(cv["with_copies"]["acuracia"], 2)
    m["cvAccBlocks"] = pct(cv["blocks"]["acuracia"], 2)
    m["cvAccBlocksLab"] = pct(cv["blocks"]["acuracia_lab"], 2)
    m["cvAccBlocksApplied"] = pct(cv["blocks"]["acuracia_aplicada"], 2)
    m["cvBlockSize"] = words(cv["blocks"]["tamanho_bloco"])
    m["cvSupportMin"] = count(min(c["support"] for c in cv["per_class"]))
    m["cvSupportMax"] = count(max(c["support"] for c in cv["per_class"]))
    worst = min(cv["per_class"], key=lambda c: c["f1"])
    best = max(cv["per_class"], key=lambda c: c["f1"])
    m["cvWorstClass"], m["cvWorstFOne"] = tex(worst["class"]), dec(worst["f1"], 4)
    m["cvBestClass"], m["cvBestFOne"] = tex(best["class"]), dec(best["f1"], 4)
    for c in cv["per_class"]:
        m[f"cvRecall{CLASS_KEYS[c['class']]}"] = pct(c["recall"], 2)

    # similaridade x confianca do softmax como escore de rejeicao (post hoc, mesmo log)
    sc = app["score_comparison"]
    m["scoreAurocOodSim"] = dec(sc["auroc_out_of_catalogue"]["similarity"])
    m["scoreAurocOodConf"] = dec(sc["auroc_out_of_catalogue"]["confidence"])
    m["scoreAurocErrSim"] = dec(sc["auroc_silent_error"]["similarity"])
    m["scoreAurocErrConf"] = dec(sc["auroc_silent_error"]["confidence"])
    mt = sc["matched"]
    m["scoreConfRejWrong"] = words(mt["confidence"]["rejected_wrong"])
    m["scoreConfSilentLeft"] = count(mt["confidence"]["silent_left"])
    m["scoreConfOodRejected"] = count(mt["confidence"]["ood_rejected"])
    sat = sc["confidence_saturated"]
    m["scoreConfSaturated"] = count(sat["catalogue"])
    m["scoreConfSaturatedRate"] = pct(sat["catalogue"] / d["trials"])
    m["scoreConfSaturatedWrong"] = count(sat["catalogue_wrong"])
    m["scoreConfSaturatedOod"] = count(sat["out_of_catalogue"])
    runs = score_runs(sc, d["trials"])
    m["scoreSimBetterFrom"] = words(runs["sim_better_from"])
    m["scoreSimBetterTo"] = count(runs["sim_better_to"])
    return m


def score_runs(sc, n):
    """Onde cada escore deixa menos erros silenciosos, por numero de fotos do catalogo
    rejeitadas (so os cortes que os dois escores conseguem fazer, por causa dos empates)."""
    def by_rejected(curve):
        return {round(n * (1 - c["coverage"])): c for c in curve}
    sim, conf = by_rejected(sc["curves"]["similarity"]), by_rejected(sc["curves"]["confidence"])
    common = sorted(k for k in set(sim) & set(conf) if 0 < k < n)
    diff = {k: conf[k]["silent"] - sim[k]["silent"] for k in common}  # > 0: similaridade melhor
    sim_better = [k for k in common if diff[k] > 0]
    first, last = min(sim_better), max(sim_better)
    return {
        "sim_better_from": first,
        "sim_better_to": last,
        "always_better_in_range": all(diff[k] > 0 for k in common if first <= k <= last),
        "max_loss_before": max([-diff[k] for k in common if k < first], default=0),
        "never_worse_after": all(diff[k] >= 0 for k in common if k > last),
        "cristal_sim_fewer": sum(sim[k]["ood_accepted_rate"] < conf[k]["ood_accepted_rate"]
                                 for k in common),
        "cristal_conf_fewer": sum(conf[k]["ood_accepted_rate"] < sim[k]["ood_accepted_rate"]
                                  for k in common),
    }


def check_text_claims(app, cv, sheets):
    """Afirmacoes qualitativas do main.tex que dependem dos dados.

    Se os dados mudarem e uma delas deixar de valer, o gerador para em vez de deixar o
    texto afirmando o que os dados ja nao dizem. Ao falhar, reescreva o trecho citado.
    """
    d = app["in_domain"]
    by_class = {p["class"]: p for p in app["per_class"]}
    wakanda = by_class["Quartzito Wakanda"]
    matarazzo, perla = by_class["Mármore Matarazzo"], by_class["Quartzito Perla"]
    stone = app["out_of_domain"]["stones"][0]
    top = max(stone["displayed_as"].items(), key=lambda kv: kv[1])[0]
    raw_top = max(stone["raw_displayed_as"].items(), key=lambda kv: kv[1])[0]
    cal = app["operating_point_calibration"]
    sc = app["score_comparison"]
    runs = score_runs(sc, d["trials"])
    days = next(s for s in app["capture"]["stones"] if s["stone"] == "Quartzito Wakanda")["days"]
    claims = {
        "os erros silenciosos sao todos da Wakanda e do Branco Itaunas, e a maioria da Wakanda":
            wakanda["wrong_class"] * 2 > d["wrong_class"]
            and wakanda["wrong_class"] + by_class["Granito Branco Itaúnas"]["wrong_class"]
            == d["wrong_class"],
        "Branco Itaunas nao tem rejeicao; as rejeicoes sao de Perla, Wakanda e Verde Gaya":
            perla["rejected"] + wakanda["rejected"] + by_class["Quartzito Verde Gaya"]["rejected"]
            == d["rejected"],
        "no primeiro dia da Wakanda, mais fotos exibidas como Cinza Castelo do que certas":
            days[0]["shown"]["Granito Cinza Castelo"] > days[0]["shown"]["Quartzito Wakanda"],
        "as duas rodadas de controle ficam a menos de 0,5 ponto do resultado principal":
            all(abs(cv[k]["acuracia"] - cv["acc"]) < 0.005 for k in ("with_copies", "blocks")),
        "cada rocha foi fotografada em uma ou duas sequencias":
            app["capture"]["max_sequences"] == 2,
        "a Preto Via Lactea foi fotografada depois das outras rochas":
            min(v["day"] for s in app["capture"]["stones"] for v in s["days"]
                if s["stone"] == "Granito Preto Via Láctea")
            > max(v["day"] for s in app["capture"]["stones"] for v in s["days"]
                  if s["stone"] != "Granito Preto Via Láctea"),
        "nenhuma confusao Matarazzo <-> Perla nos testes do catalogo":
            "Quartzito Perla" not in matarazzo["displayed_as"]
            and "Mármore Matarazzo" not in perla["displayed_as"],
        "a rocha fora do catalogo vai sobretudo para Quartzito Perla (com e sem detector)":
            top == "Quartzito Perla" and raw_top == "Quartzito Perla",
        "a maior parte dos testes fora do catalogo foi aceita":
            app["out_of_domain"]["accepted"] > app["out_of_domain"]["rejected"],
        "ha classes com acerto em todos os testes": bool(d["classes_perfect_recall"]),
        "o detector rejeitou mais erros do que acertos do classificador":
            d["rejected_raw_wrong"] > d["rejected_raw_correct"],
        "a maioria dos erros silenciosos aparece com confianca alta":
            d["silent_confidence"].get("high", 0) * 2 > d["wrong_class"],
        "a maioria do Cristal aceito aparece com confianca alta":
            stone["accepted_confidence"].get("high", 0) * 2 > stone["accepted"],
        "o Cristal tem similaridade media menor que todas as classes do catalogo":
            all(stone["mean_similarity"] < p["mean_similarity"] for p in app["per_class"]),
        "o limiar de calibracao rejeitaria mais Cristal e mais fotos do catalogo":
            cal["ood_rejected"] > app["out_of_domain"]["rejected"]
            and cal["in_rejected"] > d["rejected"],
        "a acuracia sem detector no teste fica abaixo da validacao cruzada":
            d["raw_accuracy"] < cv["acc"],
        "nenhuma foto de marmore do catalogo foi exibida como granito ou quartzito":
            all(sheets[other]["group"] == "Mármore"
                for p in app["per_class"] if sheets[p["class"]]["group"] == "Mármore"
                for other in p["displayed_as"]),
        "Quartzito Wakanda tem a menor similaridade media das classes treinadas":
            min(app["per_class"], key=lambda p: p["mean_similarity"])["class"]
            == "Quartzito Wakanda",
        "em todo erro silencioso os usos exibidos estao contidos nos usos da rocha real":
            all(set(sheets[other]["uses"]) <= set(sheets[p["class"]]["uses"])
                for p in app["per_class"] for other in p["displayed_as"]),
        "a ficha de Quartzito Perla lista os mesmos usos que a do Cristal":
            stone["stone"] in sheets
            and set(sheets[top]["uses"]) == set(sheets[stone["stone"]]["uses"])
            and sheets[stone["stone"]]["group"] == "Quartzito",
        "Quartzito Wakanda tem o menor recall do teste e caiu em relacao a validacao cruzada":
            min(app["per_class"], key=lambda p: p["recall"])["class"] == "Quartzito Wakanda"
            and wakanda["recall"] < next(c["recall"] for c in cv["per_class"]
                                         if c["class"] == "Quartzito Wakanda"),
        "os marmores sao os unicos sem piso de alto trafego/area externa":
            all((sheets[c]["group"] == "Mármore")
                == ("Pisos de alto tráfego" not in sheets[c]["uses"]
                    and "Áreas externas e internas" not in sheets[c]["uses"]) for c in CLASS_KEYS),
        "todos os erros silenciosos do catalogo ficam no mesmo grupo ou vao para granito":
            all(sheets[other]["group"] in (sheets[p["class"]]["group"], "Granito")
                for p in app["per_class"] for other in p["displayed_as"]),
        # comparacao dos escores de rejeicao (secao de sensibilidade)
        "a similaridade separa melhor o Cristal e os erros silenciosos (AUROC)":
            sc["auroc_out_of_catalogue"]["similarity"] > sc["auroc_out_of_catalogue"]["confidence"]
            and sc["auroc_silent_error"]["similarity"] > sc["auroc_silent_error"]["confidence"],
        "no ponto do app, a confianca rejeitaria o mesmo numero de fotos, com menos erros "
        "e menos Cristal":
            sc["matched"]["confidence"]["rejected"] == d["rejected"]
            and sc["matched"]["similarity"]["rejected_wrong"] == d["rejected_raw_wrong"]
            and sc["matched"]["confidence"]["rejected_wrong"] < d["rejected_raw_wrong"]
            and sc["matched"]["confidence"]["ood_rejected"] < app["out_of_domain"]["rejected"],
        "a similaridade deixa menos erros em todos os cortes da faixa citada; antes dela, a "
        "diferenca e de no maximo uma foto":
            runs["always_better_in_range"] and runs["never_worse_after"]
            and runs["max_loss_before"] <= 1 and runs["sim_better_from"] <= d["rejected"],
        "a similaridade aceita menos Cristal na maior parte dos cortes":
            runs["cristal_sim_fewer"] > 2 * runs["cristal_conf_fewer"],
        "a maioria das fotos das classes treinadas aparece com 100% de confianca":
            sc["confidence_saturated"]["catalogue"] * 2 > d["trials"],
    }
    broken = [k for k, ok in claims.items() if not ok]
    if broken:
        raise SystemExit("afirmacoes do texto que os dados nao sustentam mais:\n  - "
                         + "\n  - ".join(broken))


# ------------------------------------------------------------------ tabelas

def table_head(cols):
    # Grupo extra em volta de cada titulo: a ieeeaccess.cls define \textbf#1 como {\bf #1}
    # e \bf com um argumento, que sem o grupo pega so o primeiro token ("$" de "$n$").
    return (r"\rowcolor{tableheadcolor} "
            + " & ".join(r"\textcolor{white}{\textbf{{" + h + "}}}" for h in cols) + r" \\")


def build_app_table(app):
    lines = [
        "% GERADO por src/scripts/generate_numbers.py -- nao editar a mao.",
        # Largura total: com 8 colunas, o \resizebox na coluna da IEEE Access deixava a
        # tabela ilegivel.
        r"\begin{table*}[!t]",
        r"\centering",
        r"\caption{Field test by true stone: photographs ($n$), correct class, wrong class "
        r"(\emph{Wrong}), rejections as out of domain (\emph{Rejected}), precision and recall. Recall "
        r"counts rejections as misses; precision counts photographs of \textit{Cristal} that "
        r"received a trained class against that class.}",
        r"\label{tab:app_test}",
        r"\begin{tabular}{lccccccc}",
        r"\toprule",
        table_head(["True stone", "$n$", "Correct", "Wrong", "Rejected", "Precision", "Recall", "F1"]),
        r"\midrule",
    ]
    for idx, p in enumerate(app["per_class"]):
        stripe = r"\rowcolor{rowstripe} " if idx % 2 == 0 else ""
        lines.append(
            f"{stripe}{tex(p['class'])} & {p['support']} & {p['correct']} & {p['wrong_class']} & "
            f"{p['rejected']} & {dec(p['precision'])} & {dec(p['recall'])} & {dec(p['f1'])} \\\\")
    d = app["in_domain"]
    lines += [
        r"\midrule",
        r"\rowcolor{highlightblue} \textbf{Trained classes (total / macro avg.)} & "
        f"\\textbf{{{d['trials']}}} & \\textbf{{{d['correct']}}} & \\textbf{{{d['wrong_class']}}} & "
        f"\\textbf{{{d['rejected']}}} & \\textbf{{{dec(d['macro_precision'])}}} & "
        f"\\textbf{{{dec(d['macro_recall'])}}} & \\textbf{{{dec(d['macro_f1'])}}} \\\\",
        r"\midrule",
    ]
    for s in app["out_of_domain"]["stones"]:
        lines.append(
            f"\\rowcolor{{highlightyellow}} {tex(s['stone'])} (untrained) & {s['trials']} & "
            f"-- & {s['accepted']} & {s['rejected']} & -- & -- & -- \\\\")
    lines += [r"\bottomrule", r"\end{tabular}", r"\end{table*}", ""]
    return "\n".join(lines)


def build_cv_table(cv):
    lines = [
        "% GERADO por src/scripts/generate_numbers.py -- nao editar a mao.",
        r"\begin{table}[!t]",
        r"\centering",
        r"\caption{Per-class results of the 5-fold cross-validation, computed over the pooled "
        r"out-of-fold predictions of the " + count(cv["n"]) + r" images (support = images per "
        r"class).}",
        r"\label{tab:cv_classes}",
        r"\resizebox{\columnwidth}{!}{%",
        r"\begin{tabular}{lcccc}",
        r"\toprule",
        table_head(["Class", "Precision", "Recall", "F1", "Support"]),
        r"\midrule",
    ]
    for idx, c in enumerate(cv["per_class"]):
        stripe = r"\rowcolor{rowstripe} " if idx % 2 == 0 else ""
        lines.append(f"{stripe}{tex(c['class'])} & {dec(c['precision'], 4)} & "
                     f"{dec(c['recall'], 4)} & {dec(c['f1'], 4)} & {count(c['support'])} \\\\")
    mac = cv["macro"]
    lines += [
        r"\midrule",
        r"\rowcolor{highlightblue} \textbf{Macro average / total} & "
        f"\\textbf{{{dec(mac['precision'], 4)}}} & \\textbf{{{dec(mac['recall'], 4)}}} & "
        f"\\textbf{{{dec(mac['f1'], 4)}}} & \\textbf{{{count(cv['n'])}}} \\\\",
        r"\bottomrule", r"\end{tabular}%", "}", r"\end{table}", "",
    ]
    return "\n".join(lines)


def build_lithology_table(sheets):
    lines = [
        "% GERADO por src/scripts/generate_numbers.py -- nao editar a mao.",
        "% Fonte: fichas do catalogo do app (src/app/src/services/rockApiService.js).",
        r"\begin{table*}[!t]",
        r"\centering",
        # Os valores fisicos das fichas (densidade, absorcao, porosidade, flexao, Mohs) sairam da
        # tabela em 2026-12-19: nenhuma fonte publicada os traz (busca em CETEM, CPRM, ABIROCHAS,
        # artigos e sites de empresas), e o manual IEL-ES (alencar2013manual) e os ensaios de
        # Camargo et al. 2015 (Cinza Castelo) e Calegari et al. 2019 (Branco Itaunas) dao outros
        # valores. Nenhuma analise do artigo usa esses numeros; a de consequencia usa os usos.
        r"\caption{Group, classification and recommended uses of the eight classes, as given by "
        r"the technical sheets of the StoneScan catalog, which cite no source. A published "
        r"characterization of Granito Branco Ita\'unas advises against its use in humid "
        r"environments~\cite{calegari2019effect}.}",
        r"\label{tab:lithological_characterization}",
        r"\footnotesize",
        r"\setlength{\tabcolsep}{4pt}",
        r"\begin{tabular}{>{\raggedright\arraybackslash}p{3.4cm}l"
        r">{\raggedright\arraybackslash}p{3.6cm}>{\raggedright\arraybackslash}p{7.6cm}}",
        r"\toprule",
        table_head(["Class", "Group", "Classification", "Recommended uses"]),
        r"\midrule",
    ]
    for idx, cls in enumerate(CLASS_KEYS):
        s = sheets[cls]
        f = s["fields"]
        stripe = r"\rowcolor{rowstripe} " if idx % 2 == 0 else ""
        uses = ", ".join(USE_EN[u] for u in s["uses"])
        lines.append(
            f"{stripe}{tex(cls)} & {GROUP_EN[s['group']]} & "
            f"{MINERAL_EN[f['Classificação mineral']]} & {uses} \\\\")
    lines += [r"\bottomrule", r"\end{tabular}", r"\end{table*}", ""]
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--latex-dir", type=pathlib.Path, default=DEFAULT_LATEX)
    args = ap.parse_args()

    app_json = SRC / "resultados" / "app_test.json"
    centroids_json = SRC / "app" / "assets" / "rock_centroids.json"
    catalogue_js = SRC / "app" / "src" / "services" / "rockApiService.js"

    app = json.loads(app_json.read_text(encoding="utf-8"))
    cv = parse_cross_validation(SRC / "resultados" / "validacao_cruzada",
                                SRC / "modelo" / "resultados" / "copias-no-treino.csv",
                                SRC / "modelo" / "resultados" / "origem-fotos-aplicadas.csv")
    centroids = json.loads(centroids_json.read_text(encoding="utf-8"))
    sheets, n_sheets = parse_catalogue(catalogue_js)
    model = model_size(SRC / "app" / "assets" / "best_model_float16.tflite",
                       SRC / "resultados" / "modelo_app.json")

    if float(centroids["threshold"]) != app["threshold"]:
        raise SystemExit("o limiar do app_test.json nao e o do arquivo de centroides do app")
    protos = json.loads((SRC / "resultados" / "conferencia_prototipos.json").read_text("utf-8"))
    previous = json.loads((SRC / "resultados" / "versao_anterior_app.json").read_text("utf-8"))
    if int(centroids["calibration_info"]["percentile_used"]) != 5:
        raise SystemExit("o texto diz que o limiar inicial aceitaria 95% das fotos de treino")
    if protos["min_cosine_to_app_prototypes"] < 0.99 or protos["threshold"] != app["threshold"]:
        raise SystemExit("o procedimento descrito no texto nao reproduz os prototipos do app")
    if previous["photos"] != app["in_domain"]["trials"]:
        raise SystemExit("rode simula_versao_anterior.py de novo: o conjunto de teste mudou")
    if int(centroids["calibration_info"]["total_samples"]) != cv["n_all"]:
        raise SystemExit("o texto diz que o modelo do app foi treinado com todas as fotos")
    if list(CLASS_KEYS) != centroids["classes"]:
        raise SystemExit("ordem das classes do app difere de CLASS_KEYS")
    check_text_claims(app, cv, sheets)
    macros = build_macros(app, cv, centroids, n_sheets, model, protos, previous)

    today = datetime.date.today().isoformat()
    out = [
        "% GERADO por src/scripts/generate_numbers.py -- nao editar a mao.",
        "% Fontes: src/resultados/app_test.json, src/resultados/validacao_cruzada/,",
        f"% src/app/assets/rock_centroids.json ({today})",
    ]
    out += [f"\\newcommand{{\\{name}}}{{{value}}}" for name, value in macros.items()]
    latex_dir = args.latex_dir
    tables = latex_dir / "tabelas"
    tables.mkdir(parents=True, exist_ok=True)
    (latex_dir / "numeros.tex").write_text("\n".join(out) + "\n", encoding="utf-8")
    (tables / "tab-app-test.tex").write_text(build_app_table(app), encoding="utf-8")
    (tables / "tab-cv-classes.tex").write_text(build_cv_table(cv), encoding="utf-8")
    (tables / "tab-lithology.tex").write_text(build_lithology_table(sheets), encoding="utf-8")

    (latex_dir / "figuras").mkdir(parents=True, exist_ok=True)
    for name in ("fig7_app_test_confusion.png", "fig8_threshold_tradeoff.png",
                 "fig9_rejection_scores.png"):
        fig = SRC / "resultados" / "figuras" / name
        if fig.exists():
            shutil.copy2(fig, latex_dir / "figuras" / name)
    print(f"{len(macros)} macros em {latex_dir / 'numeros.tex'}; 3 tabelas e 3 figuras atualizadas")


if __name__ == "__main__":
    main()
