"""Інструмент транскрипції рядків рукопису: локальний вебсервер (стандартна бібліотека Python + Pillow).

    python -m htr_line_transcriber.app --register lines.csv --lines-dir lines/ --out transcription/lines.tsv
        [--drafts drafts.tsv] [--scans-dir scans/] [--name назва] [--port 8765]   → http://127.0.0.1:8765

Показує зображення рядка і контекст сторінки навколо нього, чернетки двох шарів (дипломатичного й нормалізованого),
позначки, палітру історичних літер, перевірку недопустимих символів і таймер (секунди на рядок; пауза, коли вкладка
неактивна). Кожне «Зберегти» одразу атомарно переписує вихідний TSV. Формати вхідних файлів описано в README.
"""

import argparse
import csv
import io
import json
import os
import time
import unicodedata
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from PIL import Image


@contextmanager
def atomic_path(path):
    """Тимчасовий файл поруч із path; після успішного запису — os.replace на path."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp-{os.getpid()}-{time.monotonic_ns()}")
    try:
        yield tmp
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()


FIELDS = ["line_id", "diplomatic", "normalized", "flags", "markup", "notes", "seconds", "saved_at"]
FLAGS = [("del", "закреслення"), ("ins", "вставка"), ("later", "інша рука / пізніша правка"),
         ("illeg", "нечитабельно"), ("stress", "наголос"), ("space?", "сумнівний пробіл"),
         ("not_text", "не рядок тексту (номер, риска, шум)"), ("seg", "погана сегментація (обрізано / два рядки)")]
ALLOWED_EXTRA = set(" .,;:!?—-()[]\"…'ʼ") | set("ыЫъЪѣѢѳѲѵѴ")


def allowed(c):
    if c in ALLOWED_EXTRA or c.isdigit():
        return True
    return "CYRILLIC" in unicodedata.name(c, "")


class Store:
    def __init__(self, name, register, out, drafts=None, lines_dir=None, scans_dir=None,
                 page_pattern="{slug}/{slug}_{idx:04d}.jpg"):
        self.set = name
        self.lines = list(csv.DictReader(open(register, encoding="utf-8")))
        self.drafts = {}
        if drafts and Path(drafts).exists():
            self.drafts = {r["line_id"]: r for r in csv.DictReader(open(drafts, encoding="utf-8"), delimiter="\t")}
        self.path = Path(out)
        self.lines_dir = Path(lines_dir) if lines_dir else None
        self.scans_dir = Path(scans_dir) if scans_dir else None
        self.page_pattern = page_pattern
        self.saved = {}
        if self.path.exists():
            self.saved = {r["line_id"]: r for r in csv.DictReader(open(self.path, encoding="utf-8"), delimiter="\t")}

    def item(self, i):
        ln = self.lines[i]
        lid = ln["line_id"]
        s = self.saved.get(lid, {})
        d = self.drafts.get(lid, {})
        return {"i": i, "n": len(self.lines), "line": ln, "saved": bool(s),
                "diplomatic": s.get("diplomatic", d.get("draft_diplomatic", "")),
                "normalized": s.get("normalized", d.get("draft_normalized", "")),
                # вичитана чернетка (крок 10.0) може мати позначки й примітки — підставляємо, доки рядок не збережено
                "flags": s.get("flags", d.get("draft_flags") or (
                    "not_text" if ln.get("short") == "1" and not d.get("draft_diplomatic") else "")),
                "markup": s.get("markup", ""), "notes": s.get("notes", d.get("draft_notes", "")),
                "seconds": float(s.get("seconds") or 0), "done": len(self.saved)}

    def save(self, rec):
        rec = {k: rec.get(k, "") for k in FIELDS}
        rec["diplomatic"] = unicodedata.normalize("NFC", rec["diplomatic"]).strip()
        rec["normalized"] = unicodedata.normalize("NFC", rec["normalized"]).strip()
        rec["saved_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        self.saved[rec["line_id"]] = rec
        order = {l["line_id"]: k for k, l in enumerate(self.lines)}
        with atomic_path(self.path) as tmp:
            with open(tmp, "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=FIELDS, delimiter="\t")
                w.writeheader()
                for r in sorted(self.saved.values(), key=lambda r: order.get(r["line_id"], 1e9)):
                    w.writerow(r)
        return [c for c in rec["diplomatic"] if not allowed(c)]


def context_jpeg(store, ln, height=520):
    """Фрагмент сторінки навколо рядка (по ~2 рядки вище й нижче), зменшений."""
    im = Image.open(store.scans_dir / store.page_pattern.format(slug=ln["slug"], idx=int(ln["idx"])))
    x0, y0, x1, y1 = (int(ln[k]) for k in ("x0", "y0", "x1", "y1"))
    h = y1 - y0
    box = (max(0, x0 - 2 * h), max(0, y0 - 2 * h), min(im.width, x1 + 2 * h), min(im.height, y1 + 2 * h))
    c = im.crop(box).convert("RGB")
    c.thumbnail((1400, height))
    buf = io.BytesIO()
    c.save(buf, "JPEG", quality=80)
    return buf.getvalue(), [(x0 - box[0]) / (box[2] - box[0]), (y0 - box[1]) / (box[3] - box[1]),
                            (x1 - box[0]) / (box[2] - box[0]), (y1 - box[1]) / (box[3] - box[1])]


PAGE = """<!doctype html><html lang="uk"><head><meta charset="utf-8"><title>Транскрипція</title>
<style>
:root{--bg:#f4f2ed;--card:#fff;--ink:#1d2127;--muted:#69707a;--line:#dcd8cf;--acc:#2c5a85;--acc2:#e8eff6;--ok:#2e7d4f;--bad:#b3261e}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.45 system-ui,-apple-system,"Segoe UI",sans-serif}
#bar{position:sticky;top:0;z-index:5;display:flex;gap:18px;align-items:center;flex-wrap:wrap;padding:10px 22px;
 background:var(--card);border-bottom:1px solid var(--line)}
#bar .app{font-weight:650;letter-spacing:.2px}#bar .set{color:var(--muted)}
#prog{flex:0 0 160px;height:6px;background:var(--acc2);border-radius:3px;overflow:hidden}#prog i{display:block;height:100%;background:var(--acc)}
.chip{font-size:13px;padding:2px 9px;border-radius:999px;background:var(--acc2);color:var(--acc)}.chip.saved{background:#e3f1e8;color:var(--ok)}
#timerbox{margin-left:auto;font-variant-numeric:tabular-nums}.small{color:var(--muted);font-size:12.5px}
main{max-width:1500px;margin:18px auto;padding:0 22px}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 16px;margin-bottom:14px}
.card h3{margin:0 0 8px;font-size:12.5px;font-weight:600;text-transform:uppercase;letter-spacing:.6px;color:var(--muted)}
.card h3 span{text-transform:none;letter-spacing:0;font-weight:400}
#line{display:block;max-width:100%;border-radius:4px}
input[type=text]{width:100%;font:22px/1.35 Georgia,"Times New Roman",serif;padding:7px 10px;border:1px solid var(--line);border-radius:6px;background:#fffdf8}
input[type=text]:focus{outline:2px solid var(--acc);outline-offset:-1px;background:#fff}
.layer+.layer{margin-top:12px}
.pal{margin-top:6px;display:flex;flex-wrap:wrap;gap:4px}
.pal button{font:18px Georgia,serif;min-width:36px;padding:2px 8px;border:1px solid var(--line);border-radius:5px;background:#fff;cursor:pointer}
.pal button:hover{background:var(--acc2)}
#warn{color:var(--bad);font-weight:600;font-size:13px;min-height:1em;margin-top:4px}
#flags{display:flex;flex-wrap:wrap;gap:6px}
label.f{display:inline-flex;align-items:center;gap:6px;padding:4px 10px;border:1px solid var(--line);border-radius:999px;cursor:pointer;font-size:13.5px;user-select:none}
label.f:has(input:checked){background:var(--acc2);border-color:var(--acc);color:var(--acc)}
.two{display:grid;grid-template-columns:1fr 1fr;gap:14px}.two input[type=text]{font-size:17px}
.btns{display:flex;gap:8px;flex-wrap:wrap}
.btns button{font-size:15px;padding:8px 14px;border-radius:6px;border:1px solid var(--line);background:#fff;cursor:pointer}
.btns button.primary{background:var(--acc);border-color:var(--acc);color:#fff;font-weight:600}
#ctxwrap{position:relative;display:inline-block}#ctx{max-width:100%;border-radius:4px;display:block}
#box{position:absolute;border:2px solid #d23b2f;border-radius:3px;pointer-events:none}
</style></head><body>
<div id="bar"><span class="app">Транскрипція рядків</span><span class="set">набір «__SET__»</span>
<b id="pos"></b><div id="prog"><i></i></div><span id="state"></span>
<span class="small">Ctrl+Enter — зберегти й далі · Alt+←/→ — без збереження</span>
<span id="timerbox">⏱ <b id="timer">0</b> с</span></div>
<main>
<div class="card"><h3>Рядок <span id="lid"></span></h3><img id="line"></div>
<div class="card">
<div class="layer"><h3>Дипломатичний шар <span>— як написано: ы, ъ, и на місці і, злиті написання</span></h3>
<input type="text" id="dip"><div class="pal" id="pal"></div><div id="warn"></div></div>
<div class="layer"><h3>Нормалізований шар <span>— ті самі слова, сучасний правопис і поділ на слова</span></h3><input type="text" id="norm"></div>
</div>
<div class="card"><h3>Позначки рядка</h3><div id="flags"></div></div>
<div class="card two"><div><h3>Розмітка правок <span>[[закреслене]] {вписане} ⟨?⟩</span></h3><input type="text" id="markup"></div>
<div><h3>Примітки</h3><input type="text" id="notes"></div></div>
<div class="btns"><button onclick="go(-1,false)">← Назад</button>
<button class="primary" onclick="go(1,true)">Зберегти й далі →</button>
<button onclick="go(0,true)">Зберегти</button>
<button onclick="nextTodo()">До першого незбереженого</button></div>
<div class="card" id="ctxcard" style="margin-top:14px"><h3>Контекст сторінки</h3><div id="ctxwrap"><img id="ctx"><div id="box"></div></div></div>
</main>
<script>
const FLAGS=__FLAGS__; const PAL="ы Ы ъ Ъ ѣ Ѣ ѳ ѵ ʼ — … « »".split(" ");
let cur=null, t0=null, acc=0, i=0;
function el(id){return document.getElementById(id)}
el('pal').innerHTML=PAL.map(c=>`<button onclick="ins('${c}')">${c}</button>`).join('');
el('flags').innerHTML=FLAGS.map(([k,v])=>`<label class="f"><input type="checkbox" data-k="${k}"> ${v}</label>`).join('');
function ins(c){if(c==='«'||c==='»')c='"';const d=el('dip');const s=d.selectionStart,e=d.selectionEnd;d.value=d.value.slice(0,s)+c+d.value.slice(e);d.focus();d.selectionStart=d.selectionEnd=s+c.length;check()}
function check(){fetch('/check?t='+encodeURIComponent(el('dip').value)).then(r=>r.json()).then(b=>{el('warn').textContent=b.length?('Недопустимі символи: '+b.join(' ')):''})}
el('dip').addEventListener('input',check);
function tick(){el('timer').textContent=Math.round(acc+(t0?(Date.now()-t0)/1000:0))}
setInterval(tick,500);
document.addEventListener('visibilitychange',()=>{if(document.hidden&&t0){acc+=(Date.now()-t0)/1000;t0=null}else if(!document.hidden&&!t0){t0=Date.now()}});
async function load(k){const r=await fetch('/item?i='+k);cur=await r.json();i=cur.i;
 el('pos').textContent=`Рядок ${i+1} / ${cur.n}`;el('lid').textContent=cur.line.line_id;
 el('prog').firstChild.style.width=(100*cur.done/cur.n)+'%';
 el('state').innerHTML=(cur.saved?'<span class="chip saved">збережено</span> ':'<span class="chip">новий</span> ')+`<span class="small">збережено всього: ${cur.done}</span>`;
 el('line').src='/img/'+cur.line.line_id+'.jpg';el('dip').value=cur.diplomatic;el('norm').value=cur.normalized;
 el('markup').value=cur.markup;el('notes').value=cur.notes;
 const fl=cur.flags?cur.flags.split(','):[];document.querySelectorAll('#flags input').forEach(c=>c.checked=fl.includes(c.dataset.k));
 acc=cur.seconds;t0=Date.now();check();
 el('dip').focus();
 const rc=await fetch('/ctx?i='+i);el('ctxcard').style.display=rc.ok?'':'none';if(!rc.ok)return;
 const c=await rc.json();el('ctx').src='data:image/jpeg;base64,'+c.img;
 el('ctx').onload=()=>{const W=el('ctx').width,H=el('ctx').height,b=el('box').style;b.left=c.box[0]*W+'px';b.top=c.box[1]*H+'px';b.width=(c.box[2]-c.box[0])*W+'px';b.height=(c.box[3]-c.box[1])*H+'px'}}
async function save(){const secs=acc+(t0?(Date.now()-t0)/1000:0);
 const flags=[...document.querySelectorAll('#flags input')].filter(c=>c.checked).map(c=>c.dataset.k).join(',');
 const rec={line_id:cur.line.line_id,diplomatic:el('dip').value,normalized:el('norm').value,flags,markup:el('markup').value,notes:el('notes').value,seconds:secs.toFixed(1)};
 const r=await fetch('/save',{method:'POST',body:JSON.stringify(rec)});return r.json()}
async function go(d,doSave){if(doSave){await save()}const k=Math.min(Math.max(i+d,0),cur.n-1);load(k)}
async function nextTodo(){const r=await fetch('/todo').then(r=>r.json());load(r.i)}
document.addEventListener('keydown',e=>{if(e.ctrlKey&&e.key==='Enter'){e.preventDefault();go(1,true)}
 if(e.altKey&&e.key==='ArrowRight'){e.preventDefault();go(1,false)}if(e.altKey&&e.key==='ArrowLeft'){e.preventDefault();go(-1,false)}});
if(/^#\\d+$/.test(location.hash))load(+location.hash.slice(1)-1);else nextTodo();
</script></body></html>"""


def make_handler(store):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def send(self, code, body, ctype):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def js(self, obj):
            self.send(200, json.dumps(obj, ensure_ascii=False).encode(), "application/json; charset=utf-8")

        def do_GET(self):
            u = urlparse(self.path)
            q = {k: v[0] for k, v in parse_qs(u.query).items()}
            if u.path == "/":
                self.send(200, PAGE.replace("__FLAGS__", json.dumps(FLAGS, ensure_ascii=False))
                          .replace("__SET__", store.set).encode(),
                          "text/html; charset=utf-8")
            elif u.path == "/item":
                self.js(store.item(int(q.get("i", 0))))
            elif u.path == "/todo":
                i = next((k for k, l in enumerate(store.lines) if l["line_id"] not in store.saved), len(store.lines) - 1)
                self.js({"i": i})
            elif u.path == "/ctx":
                import base64
                if store.scans_dir is None:
                    return self.send(404, b"", "text/plain")
                img, box = context_jpeg(store, store.lines[int(q["i"])])
                self.js({"img": base64.b64encode(img).decode(), "box": box})
            elif u.path == "/check":
                self.js(sorted({c for c in q.get("t", "") if not allowed(c)}))
            elif u.path.startswith("/img/"):
                p = store.lines_dir / Path(u.path).name
                self.send(200, p.read_bytes(), "image/jpeg") if p.exists() else self.send(404, b"", "text/plain")
            else:
                self.send(404, b"", "text/plain")

        def do_POST(self):
            if self.path == "/save":
                n = int(self.headers.get("Content-Length", 0))
                self.js({"bad": store.save(json.loads(self.rfile.read(n)))})
            else:
                self.send(404, b"", "text/plain")
    return H


def main():
    ap = argparse.ArgumentParser(description="Інструмент транскрипції рядків рукопису")
    ap.add_argument("--register", required=True, help="CSV рядків: line_id, slug, idx, x0, y0, x1, y1 [, short]")
    ap.add_argument("--lines-dir", required=True, help="тека із зображеннями рядків <line_id>.jpg")
    ap.add_argument("--out", required=True, help="TSV, куди зберігаються транскрипції")
    ap.add_argument("--drafts", help="TSV чернеток: line_id, draft_diplomatic, draft_normalized [, draft_flags, draft_notes]")
    ap.add_argument("--scans-dir", help="тека зі сканами сторінок для показу контексту")
    ap.add_argument("--page-pattern", default="{slug}/{slug}_{idx:04d}.jpg", help="шлях скану сторінки в --scans-dir")
    ap.add_argument("--name", help="назва набору в заголовку (за замовчуванням — назва теки --out)")
    ap.add_argument("--port", type=int, default=8765)
    a = ap.parse_args()
    store = Store(a.name or Path(a.out).resolve().parent.name, a.register, a.out, a.drafts, a.lines_dir,
                  a.scans_dir, a.page_pattern)
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), make_handler(store))
    print(f"Транскрипція «{store.set}»: {len(store.lines)} рядків, збережено {len(store.saved)} → http://127.0.0.1:{a.port}")
    srv.serve_forever()


if __name__ == "__main__":
    main()
