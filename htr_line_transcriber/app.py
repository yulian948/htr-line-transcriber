"""Інструмент транскрипції рядків (кроки 5.3, 10): локальний вебсервер без залежностей.

    python -m transcription.app --set pilot        → http://127.0.0.1:8765

Показує рядок (і контекст сторінки навколо нього), чернетки двох шарів, позначки з настанови
(transcription/guide.md), палітру історичних літер, перевірку недопустимих символів і таймер
(секунди на рядок; пауза, коли вкладка неактивна). Кожне «Зберегти» одразу атомарно пише
transcription/<набір>/lines.tsv. Зображення беруться з SHTR_DATA (не публікуються).
"""

import argparse
import csv
import io
import json
import sys
import time
import unicodedata
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from shtr import paths  # noqa: E402
from shtr.resume import atomic_path  # noqa: E402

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
    def __init__(self, set_name):
        self.set = set_name
        self.lines = list(csv.DictReader(open(ROOT / "register" / f"lines_{set_name}.csv", encoding="utf-8")))
        self.drafts = {r["line_id"]: r for r in csv.DictReader(
            open(paths.data_root() / "transcription" / set_name / "drafts.tsv", encoding="utf-8"), delimiter="\t")}
        self.path = ROOT / "transcription" / set_name / "lines.tsv"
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
                    "not_text" if ln["short"] == "1" and not d.get("draft_diplomatic") else "")),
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


def context_jpeg(ln, height=520):
    """Фрагмент сторінки навколо рядка (по ~2 рядки вище й нижче), зменшений."""
    im = Image.open(paths.scans_dir() / ln["slug"] / f"{ln['slug']}_{int(ln['idx']):04d}.jpg")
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
body{font-family:system-ui,sans-serif;margin:16px;max-width:1500px;background:#fafaf7;color:#222}
#line{max-width:100%;border:1px solid #bbb;background:#fff}
#ctxwrap{position:relative;display:inline-block;margin-top:8px}#ctx{max-width:100%;border:1px solid #ddd}
#box{position:absolute;border:2px solid #d22;pointer-events:none}
input[type=text]{width:100%;font-size:22px;padding:6px;font-family:Georgia,serif;box-sizing:border-box}
label.f{margin-right:14px;white-space:nowrap}.row{margin:10px 0}.pal button{font-size:20px;margin:2px;min-width:40px}
#warn{color:#b00;font-weight:600}#bar{display:flex;gap:16px;align-items:center;flex-wrap:wrap}
.saved{color:#080}.small{color:#666;font-size:13px}button.main{font-size:16px;padding:6px 14px}
</style></head><body>
<div id="bar"><b id="pos"></b><span id="state"></span><span>⏱ <b id="timer">0</b> с</span>
<span class="small">Ctrl+Enter — зберегти й далі; Alt+←/→ — без збереження</span></div>
<div class="row"><img id="line"></div>
<div class="row"><b>Дипломатичний шар</b> (як написано: ы, ъ, и на місці і…)
<input type="text" id="dip"><div class="pal" id="pal"></div><div id="warn"></div></div>
<div class="row"><b>Нормалізований шар</b> (ті самі слова, сучасний правопис)<input type="text" id="norm"></div>
<div class="row" id="flags"></div>
<div class="row"><b>Розмітка правок</b> <span class="small">[[закреслене]] {вписане} ⟨?⟩</span><input type="text" id="markup"></div>
<div class="row"><b>Примітки</b><input type="text" id="notes"></div>
<div class="row"><button class="main" onclick="go(-1,false)">← Назад</button>
<button class="main" onclick="go(1,true)"><b>Зберегти й далі →</b></button>
<button class="main" onclick="go(0,true)">Зберегти</button>
<button class="main" onclick="nextTodo()">До першого незбереженого</button></div>
<div id="ctxwrap"><img id="ctx"><div id="box"></div></div>
<script>
const FLAGS=__FLAGS__; const PAL="ы Ы ъ Ъ ѣ Ѣ ѳ ѵ ʼ — … « »".split(" ");
let cur=null, t0=null, acc=0, i=0;
function el(id){return document.getElementById(id)}
el('pal').innerHTML=PAL.map(c=>`<button onclick="ins('${c}')">${c}</button>`).join('');
el('flags').innerHTML='<b>Позначки:</b> '+FLAGS.map(([k,v])=>`<label class="f"><input type="checkbox" data-k="${k}"> ${v}</label>`).join('');
function ins(c){if(c==='«'||c==='»')c='"';const d=el('dip');const s=d.selectionStart,e=d.selectionEnd;d.value=d.value.slice(0,s)+c+d.value.slice(e);d.focus();d.selectionStart=d.selectionEnd=s+c.length;check()}
function check(){fetch('/check?t='+encodeURIComponent(el('dip').value)).then(r=>r.json()).then(b=>{el('warn').textContent=b.length?('Недопустимі символи: '+b.join(' ')):''})}
el('dip').addEventListener('input',check);
function tick(){el('timer').textContent=Math.round(acc+(t0?(Date.now()-t0)/1000:0))}
setInterval(tick,500);
document.addEventListener('visibilitychange',()=>{if(document.hidden&&t0){acc+=(Date.now()-t0)/1000;t0=null}else if(!document.hidden&&!t0){t0=Date.now()}});
async function load(k){const r=await fetch('/item?i='+k);cur=await r.json();i=cur.i;
 el('pos').textContent=`Рядок ${i+1} / ${cur.n}  (${cur.line.line_id})`;
 el('state').innerHTML=cur.saved?'<span class="saved">збережено</span>':'';el('state').innerHTML+=` · збережено всього: ${cur.done}`;
 el('line').src='/img/'+cur.line.line_id+'.jpg';el('dip').value=cur.diplomatic;el('norm').value=cur.normalized;
 el('markup').value=cur.markup;el('notes').value=cur.notes;
 const fl=cur.flags?cur.flags.split(','):[];document.querySelectorAll('#flags input').forEach(c=>c.checked=fl.includes(c.dataset.k));
 acc=cur.seconds;t0=Date.now();check();
 const c=await fetch('/ctx?i='+i).then(r=>r.json());el('ctx').src='data:image/jpeg;base64,'+c.img;
 el('ctx').onload=()=>{const W=el('ctx').width,H=el('ctx').height,b=el('box').style;b.left=c.box[0]*W+'px';b.top=c.box[1]*H+'px';b.width=(c.box[2]-c.box[0])*W+'px';b.height=(c.box[3]-c.box[1])*H+'px'};
 el('dip').focus()}
async function save(){const secs=acc+(t0?(Date.now()-t0)/1000:0);
 const flags=[...document.querySelectorAll('#flags input')].filter(c=>c.checked).map(c=>c.dataset.k).join(',');
 const rec={line_id:cur.line.line_id,diplomatic:el('dip').value,normalized:el('norm').value,flags,markup:el('markup').value,notes:el('notes').value,seconds:secs.toFixed(1)};
 const r=await fetch('/save',{method:'POST',body:JSON.stringify(rec)});return r.json()}
async function go(d,doSave){if(doSave){await save()}const k=Math.min(Math.max(i+d,0),cur.n-1);load(k)}
async function nextTodo(){const r=await fetch('/todo').then(r=>r.json());load(r.i)}
document.addEventListener('keydown',e=>{if(e.ctrlKey&&e.key==='Enter'){e.preventDefault();go(1,true)}
 if(e.altKey&&e.key==='ArrowRight'){e.preventDefault();go(1,false)}if(e.altKey&&e.key==='ArrowLeft'){e.preventDefault();go(-1,false)}});
nextTodo();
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
                self.send(200, PAGE.replace("__FLAGS__", json.dumps(FLAGS, ensure_ascii=False)).encode(),
                          "text/html; charset=utf-8")
            elif u.path == "/item":
                self.js(store.item(int(q.get("i", 0))))
            elif u.path == "/todo":
                i = next((k for k, l in enumerate(store.lines) if l["line_id"] not in store.saved), len(store.lines) - 1)
                self.js({"i": i})
            elif u.path == "/ctx":
                import base64
                img, box = context_jpeg(store.lines[int(q["i"])])
                self.js({"img": base64.b64encode(img).decode(), "box": box})
            elif u.path == "/check":
                self.js(sorted({c for c in q.get("t", "") if not allowed(c)}))
            elif u.path.startswith("/img/"):
                p = paths.data_root() / "lines" / Path(u.path).name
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
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", default="pilot")
    ap.add_argument("--port", type=int, default=8765)
    a = ap.parse_args()
    store = Store(a.set)
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), make_handler(store))
    print(f"Транскрипція «{a.set}»: {len(store.lines)} рядків, збережено {len(store.saved)} → http://127.0.0.1:{a.port}")
    srv.serve_forever()


if __name__ == "__main__":
    main()
