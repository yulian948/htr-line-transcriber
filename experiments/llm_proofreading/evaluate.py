"""Оцінка чернеток на 84 рядках вибірки відносно остаточної ручної транскрипції.

Умови: чернетка видання за правилами; чернетка основного пайплайну (вичитка LLM 18.11.2026; для testB — і до,
і після адаптації до звичок транскриптора); повтор вичитки за фіксованою інструкцією різними моделями (виходи/*.tsv).
CER — мікросереднє (сума відстаней Левенштейна / сума довжин еталона), окремо для шарів.
Час моделей — з виходи/тривалість.tsv (секунди від запуску до завершення агента).

    ../../../shevchenko-synth-htr/.venv/bin/python evaluate.py   → результати.md
"""

import os
import csv
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = Path(os.environ.get("CORPUS_REPO", HERE.parents[2] / "shevchenko-synth-htr"))
sys.path.insert(0, str(REPO))
from shtr import paths  # noqa: E402


def lev(a, b):
    p = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        c = [i]
        for j, cb in enumerate(b, 1):
            c.append(min(p[j] + 1, c[j - 1] + 1, p[j - 1] + (ca != cb)))
        p = c
    return p[-1]


def tsv(p, key="line_id"):
    return {r[key]: r for r in csv.DictReader(open(p, encoding="utf-8"), delimiter="\t")} if p.exists() else {}


def main():
    sample = list(csv.DictReader(open(HERE / "вибірка.tsv", encoding="utf-8"), delimiter="\t"))
    final, drafts, v1, ed = {}, {}, {}, {}
    D = paths.data_root() / "transcription"
    for s in ("testA", "testB"):
        final.update(tsv(REPO / "transcription" / s / "lines.tsv"))
        drafts.update(tsv(D / s / "drafts.tsv"))
        v1.update(tsv(D / s / "drafts_v1.tsv"))
        ed.update(tsv(D / s / "drafts_edition.tsv"))
    conds = [("Чернетка видання за правилами", lambda lid, L: ed[lid]["draft_" + L]),
             ("Пайплайн 18.11: вичитка LLM", lambda lid, L: (v1.get(lid) or drafts[lid])["draft_" + L]),
             ("Пайплайн: + адаптація до звичок (лише testB)", lambda lid, L: drafts[lid]["draft_" + L])]
    dur = {r["model"]: r for r in csv.DictReader(open(HERE / "виходи" / "тривалість.tsv", encoding="utf-8"), delimiter="\t")} \
        if (HERE / "виходи" / "тривалість.tsv").exists() else {}
    for f in sorted((HERE / "виходи").glob("*.tsv")):
        if f.stem == "тривалість":
            continue
        out = tsv(f)
        conds.append((f"Фіксована інструкція: {f.stem}", lambda lid, L, out=out: out.get(lid, {}).get(L, "")))
    lines = ["# Відтворюваний експеримент: вичитка чернеток мультимодальною моделлю", "",
             f"Вибірка: {len(sample)} рядків (testA і testB по 42, лише рядки основних метрик).", "",
             "| Умова | Набір | CER дипл., % | Без правок дипл., % | CER норм., % |", "|---|---|---|---|---|"]
    for name, get in conds:
        for sel in ("testA", "testB", "разом"):
            ids = [r["line_id"] for r in sample if sel == "разом" or r["set"] == sel]
            if name.startswith("Пайплайн: +") and sel != "testB":
                continue
            row = []
            for L, Lf in (("diplomatic", "diplomatic"), ("normalized", "normalized")):
                e = sum(lev(get(lid, L), final[lid][Lf]) for lid in ids)
                n = sum(len(final[lid][Lf]) for lid in ids)
                row.append(100 * e / n)
                if L == "diplomatic":
                    row.append(100 * sum(get(lid, L) == final[lid][Lf] for lid in ids) / len(ids))
            lines.append(f"| {name} | {sel} | {row[0]:.1f} | {row[1]:.0f} | {row[2]:.1f} |")
    if dur:
        lines += ["", "| Модель | Час, с | с/рядок |", "|---|---|---|"]
        for m, r in dur.items():
            lines.append(f"| {m} | {float(r['seconds']):.0f} | {float(r['seconds']) / len(sample):.1f} |")
    (HERE / "результати.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
