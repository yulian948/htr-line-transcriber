"""Підсумок хронометражу транскрипції (data/timing/<набір>.tsv) з правилом для викидів.

Правило (зафіксовано 08.12.2026 до перерахунку). Таймер рахує лише час, коли вкладка активна, тому довгі значення
є або роботою над важким рядком, або простоєм у відкритій вкладці. Розрізнити їх неможливо, тому:
- основний показник — медіана секунд на рядок (на неї викиди не впливають);
- сумарний час подається двічі: без змін і з обмеженням кожного рядка зверху CAP = 120 с (вінсоризація).
Рядки не виключаються.

    python experiments/timing/summary.py   → experiments/timing/результати.md
"""

import csv
import statistics as st
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CAP = 120.0
ORDER = ["pilot", "train1", "train2", "train3", "train4", "train5", "train6", "train7",
         "testA", "testB", "testC", "kulish", "repeat"]


def load(name):
    p = ROOT / "data" / "timing" / f"{name}.tsv"
    return [float(r["seconds"]) for r in csv.DictReader(open(p, encoding="utf-8"), delimiter="\t") if r["seconds"]]


def row(name, v):
    return (f"| {name} | {len(v)} | {st.median(v):.1f} | {sum(v) / 3600:.2f} | "
            f"{sum(min(x, CAP) for x in v) / 3600:.2f} | {sum(x > CAP for x in v)} | {max(v):.0f} |")


def main():
    out = ["# Хронометраж транскрипції", "",
           f"Правило для викидів: медіана як основний показник; сума без змін і з обмеженням рядка {CAP:.0f} с.", "",
           "| Набір | Рядків | Медіана, с | Сума, год | Сума з обмеженням, год | Рядків > 120 с | Макс., с |",
           "|---|---|---|---|---|---|---|"]
    main_all = []
    for name in ORDER:
        v = load(name)
        if name != "repeat":
            main_all += v
        out.append(row(name, v))
    out.append(row("**усі, крім повтору**", main_all))
    q = st.quantiles(main_all, n=4)
    out += ["", f"Квартилі (усі, крім повтору): Q1 = {q[0]:.1f} с, Q3 = {q[2]:.1f} с. "
                f"Частка рядків понад {CAP:.0f} с: {100 * sum(x > CAP for x in main_all) / len(main_all):.1f}%."]
    (Path(__file__).parent / "результати.md").write_text("\n".join(out) + "\n", encoding="utf-8")
    print("\n".join(out))


if __name__ == "__main__":
    main()
