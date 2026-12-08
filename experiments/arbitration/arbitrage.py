"""Сліпий арбітраж розбіжностей між першою транскрипцією і повтором з чистого поля (69 рядків, крок 10.2).

Для кожного рядка, де перша версія й повтор розходяться, і для кожного шару з розбіжністю показує рядок,
контекст сторінки і ДВА варіанти в перемішаному порядку (без підписів «перша» / «повтор»; чернетку не показує).
Арбітр обирає: варіант 1 / варіант 2 / обидва хибні (тоді вписує правильне) / не можна вирішити.

Ключ (який варіант звідки) лежить у ключ.tsv і відкривається лише в analyse.py.
Рішення одразу пишуться в рішення.tsv; повторний запуск продовжує з першого невирішеного.

    ../../../shevchenko-synth-htr/.venv/bin/python arbitrage.py      → http://127.0.0.1:8766
"""

import os
import csv
import difflib
import html
import io
import json
import random
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

HERE = Path(__file__).resolve().parent
REPO = Path(os.environ.get("CORPUS_REPO", HERE.parents[2] / "shevchenko-synth-htr"))
sys.path.insert(0, str(REPO))
from shtr import paths  # noqa: E402

from PIL import Image  # noqa: E402

SETS = ["testA", "testB", "testC", "kulish"]
LAYERS = [("diplomatic", "Дипломатичний шар (як написано)"), ("normalized", "Нормалізований шар (сучасний правопис)")]
KEY, OUT = HERE / "ключ.tsv", HERE / "рішення.tsv"
OUT_FIELDS = ["item", "line_id", "layer", "choice", "correct_text", "note", "saved_at"]


def tsv(p):
    return {r["line_id"]: r for r in csv.DictReader(open(p, encoding="utf-8"), delimiter="\t")}


def build_items():
    rep = tsv(REPO / "transcription" / "repeat" / "lines.tsv")
    first, reg = {}, {}
    for s in SETS:
        first.update(tsv(REPO / "transcription" / s / "lines.tsv"))
        reg.update({r["line_id"]: r for r in csv.DictReader(open(REPO / "register" / f"lines_{s}.csv", encoding="utf-8"))})
    items = []
    for lid in rep:
        for layer, _ in LAYERS:
            a, b = first[lid][layer], rep[lid][layer]
            if a != b:
                items.append({"line_id": lid, "layer": layer, "first": a, "repeat": b})
    rng = random.Random(20261201)
    rng.shuffle(items)
    for n, it in enumerate(items):
        it["item"] = n
        it["v1_is"] = rng.choice(["first", "repeat"])
    return items, reg


def write_key(items):
    if KEY.exists():
        return
    with open(KEY, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, delimiter="\t")
        w.writerow(["item", "line_id", "layer", "v1_is", "first", "repeat"])
        for it in items:
            w.writerow([it["item"], it["line_id"], it["layer"], it["v1_is"], it["first"], it["repeat"]])


def load_key():
    rows = list(csv.DictReader(open(KEY, encoding="utf-8"), delimiter="\t"))
    return [{**r, "item": int(r["item"])} for r in rows]


def load_out():
    if not OUT.exists():
        return {}
    return {int(r["item"]): r for r in csv.DictReader(open(OUT, encoding="utf-8"), delimiter="\t")}


def save_out(done):
    tmp = OUT.with_suffix(".tmp")
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=OUT_FIELDS, delimiter="\t")
        w.writeheader()
        for k in sorted(done):
            w.writerow({k2: done[k].get(k2, "") for k2 in OUT_FIELDS})
    tmp.replace(OUT)


def diff_html(a, b):
    """Підсвічує символи, якими варіанти відрізняються (однаково для обох, без натяку на походження)."""
    sm = difflib.SequenceMatcher(a=a, b=b, autojunk=False)
    oa, ob = [], []
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        x, y = html.escape(a[i1:i2]), html.escape(b[j1:j2])
        if op == "equal":
            oa.append(x); ob.append(y)
        else:
            oa.append(f"<mark>{x or '∅'}</mark>"); ob.append(f"<mark>{y or '∅'}</mark>")
    return "".join(oa), "".join(ob)


def crop_jpeg(lid, reg, context):
    if not context:
        return (paths.data_root() / "lines" / f"{lid}.jpg").read_bytes()
    ln = reg[lid]
    im = Image.open(paths.scans_dir() / ln["slug"] / f"{ln['slug']}_{int(ln['idx']):04d}.jpg")
    x0, y0, x1, y1 = (int(ln[k]) for k in ("x0", "y0", "x1", "y1"))
    h = y1 - y0
    c = im.crop((max(0, x0 - 2 * h), max(0, y0 - 2 * h), min(im.width, x1 + 2 * h), min(im.height, y1 + 2 * h))).convert("RGB")
    c.thumbnail((1400, 520))
    buf = io.BytesIO()
    c.save(buf, "JPEG", quality=82)
    return buf.getvalue()


PAGE = """<!doctype html><html lang="uk"><head><meta charset="utf-8"><title>Арбітраж розбіжностей</title><style>
:root{--bg:#f6f5f1;--card:#fff;--ink:#1f2328;--muted:#6b6f76;--line:#d9d6cf;--acc:#2f5d8a;--mark:#ffe08a}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.45 system-ui,sans-serif}
header{position:sticky;top:0;background:var(--card);border-bottom:1px solid var(--line);padding:10px 20px;display:flex;gap:18px;align-items:center}
main{max-width:1400px;margin:16px auto;padding:0 20px}
.card{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:14px 16px;margin-bottom:14px}
img{max-width:100%;display:block;border:1px solid var(--line)}
.v{font:24px/1.5 Georgia,serif;padding:8px 10px;border:1px solid var(--line);border-radius:6px;margin:6px 0}
mark{background:var(--mark);padding:0 1px}
.opts label{display:block;margin:6px 0;font-size:16px;cursor:pointer}
input[type=text]{width:100%;font:20px Georgia,serif;padding:6px;box-sizing:border-box}
button{font-size:15px;padding:7px 14px;border-radius:6px;border:1px solid var(--line);background:#fff;cursor:pointer}
button.main{background:var(--acc);color:#fff;border-color:var(--acc)}
.muted{color:var(--muted);font-size:13px}
</style></head><body>
<header><b id="pos"></b><span id="done" class="muted"></span><span class="muted">1 / 2 / 3 / 4 — вибір; Ctrl+Enter — зберегти й далі</span></header>
<main>
<div class="card"><div class="muted" id="layer"></div><img id="line"></div>
<div class="card"><div class="muted">Варіант 1</div><div class="v" id="v1"></div><div class="muted">Варіант 2</div><div class="v" id="v2"></div>
<div class="opts">
<label><input type="radio" name="c" value="v1"> 1 — правильний варіант 1</label>
<label><input type="radio" name="c" value="v2"> 2 — правильний варіант 2</label>
<label><input type="radio" name="c" value="neither"> 3 — обидва хибні (впишіть правильне нижче)</label>
<label><input type="radio" name="c" value="undecidable"> 4 — за зображенням не вирішити</label></div>
<div><span class="muted">Правильне прочитання (лише для 3)</span><input type="text" id="corr"></div>
<div><span class="muted">Примітка</span><input type="text" id="note"></div>
<p><button onclick="go(-1,false)">← Назад</button> <button class="main" onclick="go(1,true)">Зберегти й далі →</button></p></div>
<div class="card"><div class="muted">Контекст сторінки</div><img id="ctx"></div>
</main><script>
let cur=null,i=0;const $=id=>document.getElementById(id);
async function load(k){cur=await (await fetch('/item?i='+k)).json();i=cur.item;
 $('pos').textContent=`Розбіжність ${i+1} / ${cur.n}`;$('done').textContent=`вирішено: ${cur.done}`;
 $('layer').textContent=cur.layer_label;$('line').src='/img?i='+i;$('ctx').src='/img?ctx=1&i='+i;
 $('v1').innerHTML=cur.v1;$('v2').innerHTML=cur.v2;$('corr').value=cur.saved.correct_text||'';$('note').value=cur.saved.note||'';
 document.querySelectorAll('input[name=c]').forEach(r=>r.checked=r.value===(cur.saved.choice||''));}
async function go(d,save){if(save){const c=document.querySelector('input[name=c]:checked');if(!c){alert('Оберіть варіант');return}
 await fetch('/save',{method:'POST',body:JSON.stringify({item:i,choice:c.value,correct_text:$('corr').value,note:$('note').value})})}
 const r=await (await fetch('/next?i='+i+'&d='+d)).json();load(r.i)}
document.addEventListener('keydown',e=>{if(e.target.tagName==='INPUT'&&e.target.type==='text'){if(e.ctrlKey&&e.key==='Enter')go(1,true);return}
 const m={'1':'v1','2':'v2','3':'neither','4':'undecidable'}[e.key];if(m){document.querySelector(`input[value=${m}]`).checked=true;if(m==='neither')$('corr').focus()}
 if(e.ctrlKey&&e.key==='Enter')go(1,true)});
fetch('/next?i=-1&d=0').then(r=>r.json()).then(r=>load(r.i));
</script></body></html>"""


def main():
    items, reg = build_items()
    write_key(items)
    key = load_key()
    done = load_out()
    label = dict(LAYERS)

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def send(self, body, ctype, code=200):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def js(self, o):
            self.send(json.dumps(o, ensure_ascii=False).encode(), "application/json; charset=utf-8")

        def do_GET(self):
            u = urlparse(self.path)
            q = {k: v[0] for k, v in parse_qs(u.query).items()}
            if u.path == "/":
                self.send(PAGE.encode(), "text/html; charset=utf-8")
            elif u.path == "/item":
                k = key[int(q["i"])]
                v1, v2 = (k["first"], k["repeat"]) if k["v1_is"] == "first" else (k["repeat"], k["first"])
                h1, h2 = diff_html(v1, v2)
                self.js({"item": k["item"], "n": len(key), "done": len(done), "layer_label": label[k["layer"]],
                         "v1": h1, "v2": h2, "saved": done.get(k["item"], {})})
            elif u.path == "/img":
                k = key[int(q["i"])]
                self.send(crop_jpeg(k["line_id"], reg, q.get("ctx") == "1"), "image/jpeg")
            elif u.path == "/next":
                i, d = int(q["i"]), int(q["d"])
                if i < 0:
                    j = next((k["item"] for k in key if k["item"] not in done), 0)
                elif d > 0:
                    j = next((k["item"] for k in key if k["item"] > i and k["item"] not in done), min(i + 1, len(key) - 1))
                else:
                    j = max(0, i + d)
                self.js({"i": j})
            else:
                self.send(b"", "text/plain", 404)

        def do_POST(self):
            rec = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
            k = key[int(rec["item"])]
            done[k["item"]] = {"item": k["item"], "line_id": k["line_id"], "layer": k["layer"], "choice": rec["choice"],
                               "correct_text": rec.get("correct_text", "").strip(), "note": rec.get("note", "").strip(),
                               "saved_at": time.strftime("%Y-%m-%dT%H:%M:%S")}
            save_out(done)
            self.js({"ok": True})

    srv = ThreadingHTTPServer(("127.0.0.1", 8766), H)
    print(f"Арбітраж: {len(key)} розбіжностей, вирішено {len(done)} → http://127.0.0.1:8766")
    srv.serve_forever()


if __name__ == "__main__":
    main()
