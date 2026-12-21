# StoneScan — material of the paper (IEEE Access)

Code and results behind *StoneScan: A Mobile Edge-AI Decision Support System for In-Situ
Ornamental Stone Classification in Stone Storage Yards*. Every number, results table and results
figure in the paper is produced by the scripts in `scripts/` from the files listed below.

```
.
├── modelo/      Python: training (train_rock_classifier.py), export to TFLite
│   │            (scripts/export_to_tflite.py), prototype file
│   │            (scripts/calibrate_and_generate_prototypes.py)
│   ├── scripts/evaluation/
│   │   ├── avaliar_teste_app.py               batch evaluation of the field test
│   │   ├── preparar_cache_treino.py           downloads and resizes the training photographs
│   │   ├── lista_copias_treino.py             lists the repeated training photographs
│   │   ├── validacao_cruzada_sem_copias.py    5-fold cross-validation
│   │   ├── confere_prototipos.py              recomputes the prototypes and compares them
│   │   └── simula_versao_anterior.py          similarity with the input of the app before its fix
│   └── resultados/
│       ├── detalhamento_predicoes.csv         field test, one row per photograph (2026-12-16)
│       ├── relatorio_metricas.txt, *.png      summary of that run (Portuguese labels)
│       ├── copias-no-treino.csv               repeated training photographs (column "manter")
│       └── origem-fotos-aplicadas.csv         source of each photograph of an installed stone
├── app/         React Native (Expo) app; assets/rock_centroids.json holds the prototypes and
│                the threshold of the prototype-similarity rejection used in the test
├── scripts/
│   ├── analyze_app_test.py   per-photograph log -> resultados/app_test.json (metrics and
│   │                         95% bootstrap intervals by capture sequence) + figures
│   └── generate_numbers.py   results -> numeros.tex (LaTeX macros) and tabelas/*.tex
└── resultados/
    ├── app_test.json         field test (generated)
    ├── validacao_cruzada/    cross-validation runs: sem-copias (main result, distinct images),
    │                         com-copias (repeated photographs kept) and bloco10 (blocks of ten
    │                         consecutively numbered photographs kept in the same fold)
    ├── conferencia_prototipos.json, versao_anterior_app.json   output of the two scripts above
    ├── modelo_app.json       size of the deployed .tflite (generated)
    └── figuras/              fig7, fig8, fig9 (generated, vector PDF)
```

## Regenerating the numbers of the paper

From the root of this repository:

```bash
python scripts/analyze_app_test.py    # needs matplotlib
python scripts/generate_numbers.py    # writes resultados/latex/numeros.tex, tabelas/ and figuras/
```

`numeros.tex` holds one LaTeX macro per number quoted in the paper, and `tabelas/` the results
tables. In the source of the paper, this folder sits next to the LaTeX sources, and the script
writes there instead (`--latex-dir` sets the destination).

To repeat the cross-validation (GPU recommended; about 1.3 GB of disk for the cache):

```bash
cd modelo/scripts/evaluation
python preparar_cache_treino.py --cache <cache>
python lista_copias_treino.py --cache <cache>
python validacao_cruzada_sem_copias.py --cache <cache> --saida ../../../resultados/validacao_cruzada/sem-copias
```

Add `--com-copias` or `--grupos bloco --bloco 10` for the other two runs.

`generate_numbers.py` also checks the qualitative statements of the paper (e.g. "no marble
was shown as a granite or a quartzite") and stops if the data no longer support one of them.

## Provenance

- **Field test.** 403 photographs taken on site at the partner company by a research fellow of
  the project between 2026-10-28 and 2026-12-14, after the model had been trained, and
  processed in batch by `modelo/scripts/evaluation/avaliar_teste_app.py`, which repeats the app
  pipeline (pre-processing, prototype check, classification) with the app's model and prototype
  files. The script stops if a photograph is repeated. About 20 slabs of each stone were
  photographed, as estimated by the photographer; the slab of each photograph was not recorded.
  The photographs are in the Kaggle dataset (folder `Teste app/`). The paper evaluates the app
  only on the eight trained stones: 361 of the photographs. The other 42 show a commercial stone
  outside the eight classes (labelled `Cristal` in the log); they stay in the log and on Kaggle,
  but `analyze_app_test.py` validates the whole log and then keeps only the eight classes.
- **Cross-validation.** The dataset has 1,910 photographs, of which 122 repeat another one of the
  same class (68 identical files and 54 copies of the same image saved again). The main run uses
  the 1,788 distinct images. The settings are those of `modelo/train_rock_classifier.py
  --fine-tune`, whose functions the script imports; the training images are first reduced to
  512 pixels on the shorter side. The model of the app was trained on all 1,910 photographs.
- **Photographs of installed stones.** The 521 photographs in the folders `*-a` come from two
  sources, listed per file in `modelo/resultados/origem-fotos-aplicadas.csv`: 56 taken by the
  team (the Granito Preto Via Láctea photographs first selected for the field test, matched to
  their HEIC originals) and 465 gathered from the internet. Only the team's are in the Kaggle
  dataset; the others are not redistributed. With the public data, the cross-validation covers
  1,377 of the 1,788 distinct images, so its figures will not match the paper's.
- **Rejection step.** `app/assets/rock_centroids.json` (3 prototypes per class) was produced by
  `modelo/scripts/calibrate_and_generate_prototypes.py` from the 1,910 training photographs.
  `confere_prototipos.py` repeats the procedure: the prototypes of seven classes are identical,
  and the cosine similarity of those of the eighth (Quartzito Wakanda) is at least 0.994. The
  script writes the 5th percentile of the training similarities (0.914) as the threshold; it was
  changed by hand to 0.78 on 2026-09-22, before the field test.
- **Intervals.** Photographs of the same capture sequence (one stone, consecutive photographs
  less than 60 s apart) are not independent, so `analyze_app_test.py` resamples the sequences
  (2,000 resamples, seed 42) and reports percentile 95% intervals for the field-test rates and
  for the AUROC of the two rejection scores and of their difference.
- **Input of the app.** Until 2026-11-14 the app passed the colour channels to the model in the
  wrong layout, and until 2026-12-10 it resized the whole photograph instead of cropping its
  centre. The app in this folder and the field-test log use the corrected input.
- **Technical sheets.** Table 1 of the paper is generated from the catalogue of the app
  (`app/src/services/rockApiService.js`); it shows the group, classification and recommended
  uses, not the physical values, which could not be traced to a published source. Two entries
  of the catalogue were corrected on 2026-12-19: the water absorption and apparent porosity of
  Granito Cinza Castelo had been swapped, and Mármore Arabescato was classified as a limestone,
  whereas its supplier sells it as a dolomitic marble.

## Not in this repository

- Model weights (`*.pth`, `*.onnx`, `*.tflite`): regenerate them with the training and export
  scripts. The app expects `app/assets/best_model_float16.tflite`.
- Training and field-test images: see `modelo/README.md` (Kaggle dataset). The 465 photographs
  of installed stones gathered from the internet are not redistributed.
- Firebase credentials: copy `app/.env.example` to `app/.env` and fill in your own project.

## License and citation

The code and the result files are released under the MIT license; the logos, the stone images
of the app catalogue and the sample photographs are not (see `LICENSE`). To cite this material,
see `CITATION.cff`.
