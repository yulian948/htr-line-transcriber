"""Зведення повторних прогонів фіксованої інструкції: виходи/<модель>.tsv (прогін 1), <модель>_2.tsv, <модель>_3.tsv.

Для кожної моделі: CER дипл./норм. і частка рядків без правок у кожному прогоні, середнє і розмах; час з тривалість.tsv.
Еталон і вибірка як в evaluate.py.

    ../../../shevchenko-synth-htr/.venv/bin/python aggregate.py   → прогони.md
"""

import csv
import statistics as st
from collections import defaultdict
from pathlib import Path

from evaluate import HERE, REPO, lev, tsv

LAYERS = ("diplomatic", "normalized")


def main():
    sample = [r["line_id"] for r in csv.DictReader(open(HERE / "вибірка.tsv", encoding="utf-8"), delimiter="\t")]
    final = {}
    for s in ("testA", "testB"):
        final.update(tsv(REPO / "transcription" / s / "lines.tsv"))
    dur = {r["model"]: float(r["seconds"]) for r in
           csv.DictReader(open(HERE / "виходи" / "тривалість.tsv", encoding="utf-8"), delimiter="\t")}
    runs = defaultdict(list)
    for f in sorted((HERE / "виходи").glob("*.tsv")):
        if f.stem == "тривалість":
            continue
        model = f.stem.split("_")[0]
        out = tsv(f)
        row = {}
        for L in LAYERS:
            e = sum(lev(out.get(lid, {}).get(L, ""), final[lid][L]) for lid in sample)
            n = sum(len(final[lid][L]) for lid in sample)
            row[L] = 100 * e / n
        row["exact"] = 100 * sum(out.get(lid, {}).get("diplomatic", "") == final[lid]["diplomatic"] for lid in sample) / len(sample)
        row["sec"] = dur.get(f.stem, float("nan")) / len(sample)
        row["run"] = f.stem
        runs[model].append(row)
    lines = ["# Повторні прогони фіксованої інструкції", "", "| Прогін | CER дипл., % | Без правок, % | CER норм., % | с/рядок |",
             "|---|---|---|---|---|"]
    for m, rs in runs.items():
        for r in rs:
            lines.append(f"| {r['run']} | {r['diplomatic']:.1f} | {r['exact']:.0f} | {r['normalized']:.1f} | {r['sec']:.1f} |")
    lines += ["", "| Модель | Прогонів | CER дипл., середнє (мін–макс) | Без правок, середнє | CER норм., середнє (мін–макс) | с/рядок, середнє |",
              "|---|---|---|---|---|---|"]
    for m, rs in runs.items():
        d = [r["diplomatic"] for r in rs]; nn = [r["normalized"] for r in rs]
        lines.append(f"| {m} | {len(rs)} | {st.mean(d):.1f} ({min(d):.1f}–{max(d):.1f}) | {st.mean(r['exact'] for r in rs):.0f} | "
                     f"{st.mean(nn):.1f} ({min(nn):.1f}–{max(nn):.1f}) | {st.mean(r['sec'] for r in rs):.1f} |")
    (HERE / "прогони.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
