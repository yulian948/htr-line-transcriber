"""Аналіз арбітражу: чи «прилипають» помилки чернетки до першої транскрипції (ефект прив'язки).

Еталон після арбітражу для 69 рядків повтору: там, де перша версія й повтор збігаються, — спільне прочитання;
де розходяться — рішення арбітра (варіант / вписане правильне); «не вирішити» — рядок-шар виключається.
Далі для кожного шару: CER чернетки, першої версії й повтору відносно еталона; помилки першої версії
поділено на успадковані з чернетки (перша = чернетка ≠ еталон) і власні.

    ../../../shevchenko-synth-htr/.venv/bin/python analyse.py [рішення.tsv]   → результати_арбітражу.md
"""

import os
import csv
import difflib
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = Path(os.environ.get("CORPUS_REPO", HERE.parents[2] / "shevchenko-synth-htr"))
sys.path.insert(0, str(REPO))
from shtr import paths  # noqa: E402

SETS = ["testA", "testB", "testC", "kulish"]
LAYERS = ["diplomatic", "normalized"]


def lev(a, b):
    p = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        c = [i]
        for j, cb in enumerate(b, 1):
            c.append(min(p[j] + 1, c[j - 1] + 1, p[j - 1] + (ca != cb)))
        p = c
    return p[-1]


def edits(truth, x):
    """Множина правок еталон → x: (початок, кінець у еталоні, текст у x)."""
    sm = difflib.SequenceMatcher(a=truth, b=x, autojunk=False)
    return {(i1, i2, x[j1:j2]) for op, i1, i2, j1, j2 in sm.get_opcodes() if op != "equal"}


def tsv(p):
    return {r["line_id"]: r for r in csv.DictReader(open(p, encoding="utf-8"), delimiter="\t")}


def main():
    dec_path = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "рішення.tsv"
    key = {(r["line_id"], r["layer"]): r for r in csv.DictReader(open(HERE / "ключ.tsv", encoding="utf-8"), delimiter="\t")}
    dec = {(r["line_id"], r["layer"]): r for r in csv.DictReader(open(dec_path, encoding="utf-8"), delimiter="\t")}
    rep = tsv(REPO / "transcription" / "repeat" / "lines.tsv")
    first, draft, src = {}, {}, {}
    for s in SETS:
        for lid, r in tsv(REPO / "transcription" / s / "lines.tsv").items():
            first[lid], src[lid] = r, s
        draft.update(tsv(paths.data_root() / "transcription" / s / "drafts.tsv"))

    out = ["# Результати арбітражу (повтор 69 рядків)", "",
           f"Рішень: {len(dec)} з {len(key)}.", ""]
    choices = {}
    for k, r in key.items():
        d = dec.get(k)
        if not d:
            continue
        c = d["choice"]
        who = r["v1_is"] if c == "v1" else ({"first": "repeat", "repeat": "first"}[r["v1_is"]] if c == "v2" else c)
        choices[who] = choices.get(who, 0) + 1
    out += ["Хто правий у розбіжностях: " + ", ".join(f"{k} — {v}" for k, v in sorted(choices.items())), ""]

    for layer in LAYERS:
        tot = {"draft": [0, 0], "first": [0, 0], "repeat": [0, 0]}
        inherited = own = 0
        lines_inh = lines_own = lines_rep = 0
        skipped = 0
        d_err = d_in_first = d_in_rep = 0
        empty_rep = [0, 0]  # порожній шар у повторі: символи еталона, рядки
        rep_ne = [0, 0]  # CER повтору без порожніх рядків
        for lid in rep:
            a, b, dr = first[lid][layer], rep[lid][layer], draft[lid]["draft_" + layer]
            if a == b:
                truth = a
            else:
                d, k = dec.get((lid, layer)), key[(lid, layer)]
                if not d or d["choice"] == "undecidable":
                    skipped += 1
                    continue
                if d["choice"] == "neither":
                    truth = d["correct_text"]
                else:
                    pick_first = (d["choice"] == "v1") == (k["v1_is"] == "first")
                    truth = a if pick_first else b
            for name, x in (("draft", dr), ("first", a), ("repeat", b)):
                tot[name][0] += lev(x, truth)
                tot[name][1] += len(truth)
            ed_all, ea_all, eb_all = edits(truth, dr), edits(truth, a), edits(truth, b)
            d_err += len(ed_all); d_in_first += len(ed_all & ea_all); d_in_rep += len(ed_all & eb_all)
            if not b.strip() and truth:
                empty_rep[0] += len(truth); empty_rep[1] += 1
            else:
                rep_ne[0] += lev(b, truth); rep_ne[1] += len(truth)
            if a != truth:
                # помилки першої версії на рівні правок відносно еталона: правка успадкована, якщо така сама правка
                # (те саме місце еталона, той самий текст) є й у чернетці
                ea, ed = edits(truth, a), edits(truth, dr)
                inh = len(ea & ed)
                inherited += inh; own += len(ea) - inh
                if inh:
                    lines_inh += 1
                else:
                    lines_own += 1
            if b != truth:
                lines_rep += 1
        cer = {k: 100 * v[0] / max(1, v[1]) for k, v in tot.items()}
        out += [f"## {layer}", "",
                f"Рядків у розрахунку: {len(rep) - skipped} (не вирішено: {skipped})", "",
                "| Версія | CER відносно еталона після арбітражу, % |", "|---|---|",
                f"| Чернетка | {cer['draft']:.1f} |", f"| Перша транскрипція (з чернетки) | {cer['first']:.1f} |",
                f"| Повтор (з чистого поля) | {cer['repeat']:.1f} |", "",
                f"Рядків з помилкою в першій версії: {lines_inh + lines_own}, з них з успадкованою з чернетки "
                f"помилкою: {lines_inh}; лише з власними: {lines_own}. "
                f"Правок-помилок першої версії, що збігаються з помилками чернетки: {inherited}; власних: {own}.",
                f"Рядків з помилкою в повторі: {lines_rep}.", "",
                f"Помилок-правок чернетки: {d_err}; збереглися в першій версії: {d_in_first} "
                f"({100 * d_in_first / max(1, d_err):.0f}%); збіглися з повтором (контроль): {d_in_rep} "
                f"({100 * d_in_rep / max(1, d_err):.0f}%).",
                f"Порожній шар у повторі: {empty_rep[1]} рядк.; CER повтору без них: "
                f"{100 * rep_ne[0] / max(1, rep_ne[1]):.1f}%.", ""]
    (HERE / "результати_арбітражу.md").write_text("\n".join(out), encoding="utf-8")
    print("\n".join(out))


if __name__ == "__main__":
    main()
