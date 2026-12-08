"""Вхід для відтворюваного експерименту з чернетками: 84 рядки (42 testA + 42 testB), seed 0.

Рядки беруться лише з тих, що входять до основних метрик (без позначок виключення в остаточній транскрипції).
Аркуші — за тим самим рецептом, що й під час основної транскрипції (18.11.2026): 7 рядків на аркуш,
зображення рядка в масштабі 0,6, під ним номер і чернетка дипломатичного шару з тексту видання (синім).
Окремо — input.tsv з обома шарами чернетки видання. Остаточних транскрипцій у вході немає.
Зображення — з kobzar.ua (угода: лише дослідження, не публікувати) → тека вхід/ не публікується.
"""
import os
import csv, random, sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
HERE = Path(__file__).resolve().parent
REPO = Path(os.environ.get("CORPUS_REPO", HERE.parents[2] / "shevchenko-synth-htr"))
sys.path.insert(0, str(REPO))
from shtr import paths
EXCL = {"del", "ins", "later", "illeg", "not_text", "seg"}
rng = random.Random(0)
rows = []
for s in ("testA", "testB"):
    fin = list(csv.DictReader(open(REPO / "transcription" / s / "lines.tsv", encoding="utf-8"), delimiter="\t"))
    ok = [r["line_id"] for r in fin if not (set(filter(None, r["flags"].split(","))) & EXCL) and r["diplomatic"]]
    ed = {r["line_id"]: r for r in csv.DictReader(open(paths.data_root() / "transcription" / s / "drafts_edition.tsv", encoding="utf-8"), delimiter="\t")}
    for lid in sorted(rng.sample(ok, 42)):
        rows.append((s, lid, ed[lid]["draft_diplomatic"], ed[lid]["draft_normalized"]))
font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", 34)
out = HERE / "вхід"
with open(out / "input.tsv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f, delimiter="\t"); w.writerow(["n", "line_id", "edition_diplomatic", "edition_normalized"])
    for n, (s, lid, d, nm) in enumerate(rows): w.writerow([n, lid, d, nm])
with open(HERE / "вибірка.tsv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f, delimiter="\t"); w.writerow(["n", "set", "line_id"])
    for n, (s, lid, *_ ) in enumerate(rows): w.writerow([n, s, lid])
for k in range(0, len(rows), 7):
    part = []
    for n in range(k, min(k + 7, len(rows))):
        im = Image.open(paths.data_root() / "lines" / f"{rows[n][1]}.jpg").convert("RGB")
        part.append((n, rows[n][1], rows[n][2], im.resize((int(im.width * 0.6), int(im.height * 0.6)))))
    W = max(max(i.width for *_, i in part) + 20, 1400); H = sum(i.height + 55 for *_, i in part)
    sh = Image.new("RGB", (W, H), "white"); d = ImageDraw.Draw(sh); y = 0
    for n, lid, t, im in part:
        sh.paste(im, (10, y)); y += im.height
        d.text((10, y + 5), f"{n}  {lid[5:]}:  {t}", fill="blue", font=font); y += 55
    sh.save(out / f"s{k // 7:02d}.jpg", quality=82)
print(len(rows), "рядків,", (len(rows) + 6) // 7, "аркушів")
