"""Типи помилок чернеток (дипломатичний шар) відносно остаточної транскрипції на вибірці 84 рядків.
Кожну правку вирівнювання (difflib) віднесено до класу: пробіл, пунктуація, ы/и/і, ъ, інша літера, слово (≥3 символи)."""
import os
import csv, difflib, sys
from collections import Counter
from pathlib import Path
HERE = Path(__file__).resolve().parent; REPO = Path(os.environ.get("CORPUS_REPO", HERE.parents[2] / "shevchenko-synth-htr"))
sys.path.insert(0, str(REPO)); from shtr import paths
P = set(".,;:!?—-()\"…'ʼ")
def cls(a, b):
    s = set(a + b)
    if not (a + b).strip(): return "пробіл"
    if s <= P | {" "}: return "пунктуація"
    if s <= set("ыиіЫИІ"): return "ы/и/і"
    if s <= set("ъЪ"): return "ъ"
    if max(len(a), len(b)) >= 3: return "слово/фрагмент"
    return "інша літера"
def tsv(p): return {r["line_id"]: r for r in csv.DictReader(open(p, encoding="utf-8"), delimiter="\t")} if p.exists() else {}
sample = [r["line_id"] for r in csv.DictReader(open(HERE / "вибірка.tsv", encoding="utf-8"), delimiter="\t")]
fin, dr, v1 = {}, {}, {}
for s in ("testA", "testB"):
    fin.update(tsv(REPO / "transcription" / s / "lines.tsv"))
    dr.update(tsv(paths.data_root() / "transcription" / s / "drafts.tsv"))
    v1.update(tsv(paths.data_root() / "transcription" / s / "drafts_v1.tsv"))
srcs = {"pipeline": {k: (v1.get(k) or dr[k])["draft_diplomatic"] for k in sample}}
for f in sorted((HERE / "виходи").glob("*.tsv")):
    if f.stem != "тривалість": srcs[f.stem] = {k: r["diplomatic"] for k, r in tsv(f).items()}
for name, d in srcs.items():
    c = Counter()
    for k in sample:
        a, b = d.get(k, ""), fin[k]["diplomatic"]
        for op, i1, i2, j1, j2 in difflib.SequenceMatcher(a=a, b=b, autojunk=False).get_opcodes():
            if op != "equal": c[cls(a[i1:i2], b[j1:j2])] += 1
    print(name, dict(c.most_common()))
