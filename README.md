# htr-line-transcriber

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25330694.svg)](https://doi.org/10.5281/zenodo.25330694)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue.svg)](https://www.python.org/)
[![Dependencies: Pillow](https://img.shields.io/badge/dependencies-Pillow-lightgrey.svg)](requirements.txt)
![Runs locally](https://img.shields.io/badge/runs-locally%20(127.0.0.1)-success.svg)

Локальний вебінструмент для ручної транскрипції рядків рукопису у двох шарах: дипломатичному (літера в літеру)
і нормалізованому (сучасний правопис). Призначений для підготовки еталонів розпізнавання рукописного тексту (HTR),
зокрема для історичних українських рукописів з «ы», «ъ», «ѣ» та іншими історичними написаннями.

*A local web tool for line-by-line two-layer (diplomatic and normalized) transcription of manuscripts,
built to prepare ground truth for handwritten text recognition. Interface in Ukrainian.*

![Інтерфейс htr-line-transcriber на демонстраційному наборі](docs/screenshot.png)

## Можливості

- зображення рядка й фрагмент сторінки навколо нього з рамкою, що позначає межі рядка;
- два поля, дипломатичне й нормалізоване, з підставленими чернетками на одному екрані;
- палітра історичних літер (ы, ъ, ѣ, ѳ, ѵ) і перевірка недопустимих символів під час введення
  (латинські літери-двійники, неправильні апострофи);
- вісім позначок рядка (закреслення, вставка, нечитабельне, погана сегментація тощо), окремий шар розмітки правок
  і примітки;
- таймер на рядок, який стає на паузу, коли вкладка неактивна;
- кожне збереження атомарно переписує вихідний TSV, а робота продовжується з першого незбереженого рядка;
- керування з клавіатури (Ctrl+Enter, Alt+← / Alt+→) і перехід до рядка за адресою `#N`.

Залежності: Python ≥ 3.9 і Pillow. Інструмент складається з одного файлу, сервер слухає лише 127.0.0.1,
тож дані нікуди не надсилаються.

## Спробувати на демонстраційному наборі

```bash
git clone https://github.com/yulian948/htr-line-transcriber.git
cd htr-line-transcriber
pip install -r requirements.txt
python -m htr_line_transcriber.app --register demo/lines.csv --lines-dir demo/lines \
    --scans-dir demo/scans --drafts demo/drafts.tsv --out demo_out/lines.tsv --name demo
```

Відкрийте http://127.0.0.1:8765. Демонстраційна сторінка (Т. Шевченко, «Садок вишневий коло хати») намальована
шрифтом, а не відсканована, тому її можна вільно поширювати. Чернетки в `demo/drafts.tsv` навмисно містять кілька
помилок, які треба виправити за зображенням. Набір відтворює скрипт `demo/make_demo.py`.

## Запуск на власних даних

```bash
python -m htr_line_transcriber.app --register lines.csv --lines-dir lines/ --out transcription/lines.tsv \
    --drafts drafts.tsv --scans-dir scans/ --name pilot
```

Параметри `--drafts` і `--scans-dir` необовʼязкові. Без сканів не показується контекст сторінки,
без чернеток поля порожні. Інший порт задає `--port`.

## Формати

**Реєстр рядків** (`--register`, CSV): `line_id, slug, idx, x0, y0, x1, y1`, необовʼязково `short` (1 – короткий
рядок; без чернетки отримує позначку `not_text`). `slug` і `idx` разом з `--page-pattern`
(за замовчуванням `{slug}/{slug}_{idx:04d}.jpg`) задають скан сторінки, а `x0…y1` – рамку рядка на ньому.

**Зображення рядків** (`--lines-dir`): `<line_id>.jpg`.

**Чернетки** (`--drafts`, TSV): `line_id, draft_diplomatic, draft_normalized`, необовʼязково
`draft_flags, draft_notes`.

**Результат** (`--out`, TSV): `line_id, diplomatic, normalized, flags, markup, notes, seconds, saved_at`.

## Склад репозиторію

| Що | Де |
|---|---|
| Інструмент | `htr_line_transcriber/app.py` |
| Демонстраційний набір | `demo/` |
| Хронометраж транскрипції автографів Т. Шевченка (секунди на рядок) | `data/timing/<набір>.tsv` |
| Сліпий арбітраж розбіжностей повторної транскрипції | `experiments/arbitration/` |
| Експеримент вичитки чернеток мовними моделями | `experiments/llm_proofreading/` |
| Підсумок хронометражу | `experiments/timing/` |

Експерименти читають еталон і реєстр рядків з репозиторію корпусу `shevchenko-synth-htr`
(за замовчуванням із сусідньої теки, інший шлях задає змінна `CORPUS_REPO`).

## Ліцензія

Код поширюється за ліцензією MIT (див. [LICENSE](LICENSE)).

## Як цитувати

Baranetskyi, Yu., & Kunanets, N. (2026). *htr-line-transcriber: a local web tool for two-layer line transcription
of manuscripts* (Version 1.0.0) [Computer software]. Zenodo. https://doi.org/10.5281/zenodo.25330694

DOI 10.5281/zenodo.25330694 завжди веде на останню версію. Метадані для цитування є також у [CITATION.cff](CITATION.cff).
