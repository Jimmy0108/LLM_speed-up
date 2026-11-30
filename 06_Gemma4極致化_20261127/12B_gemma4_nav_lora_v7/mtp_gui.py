#!/usr/bin/env python3
"""
12B + MTP 導航地點抽取 —— GUI 實測介面

為什麼需要這一層：
  這個 LoRA 是 raw completion 模型，必須帶「規則 + few-shot」才會進入抽取模式。
  直接用 /v1/chat/completions 會退化成一般助手（會幫你改寫句子）。
  本服務在背後組好正確 prompt，再呼叫 /completion。

啟動：python3 mtp_gui.py
瀏覽：http://127.0.0.1:8090
"""
import json, sys, time, statistics, urllib.request, urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, "/home/jetson/Desktop/for_jetson")
import eval_jetson as ev

LLAMA = "http://127.0.0.1:8080"
SHOTS = 6
RULES = "lite"


def call_llama(prompt, max_tokens=48, stream=False, on_token=None):
    body = {
        "prompt": prompt,
        "n_predict": max_tokens,
        "temperature": 0.0,
        "top_k": 1,
        "stop": ["\n"],
        # 固定前綴（規則 + few-shot）每次一模一樣，開啟後只 prefill 新的查詢 token。
        # 實測 124 題：prefill 1238 → 197 ms，E2E 1849 → 872 ms，EM 不變。
        "cache_prompt": True,
        "stream": stream,
    }
    rq = urllib.request.Request(
        f"{LLAMA}/completion",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    t0 = time.perf_counter()
    resp = urllib.request.urlopen(rq, timeout=300)
    if not stream:
        wall = (time.perf_counter() - t0) * 1000
        r = json.loads(resp.read())
        return _pack(r, wall)

    # 串流：逐段取出增量 content，最後一段帶 timings
    r, buf = None, []
    for line in resp:
        line = line.decode("utf-8", "replace").strip()
        if not line.startswith("data:"):
            continue
        try:
            chunk = json.loads(line[5:].strip())
        except json.JSONDecodeError:
            continue
        piece = chunk.get("content") or ""
        if piece:
            buf.append(piece)
            if on_token:
                on_token(piece)
        if chunk.get("timings"):
            r = chunk
    wall = (time.perf_counter() - t0) * 1000
    if r is None:
        raise RuntimeError("stream ended without timings")
    r = dict(r)
    r["content"] = "".join(buf)
    return _pack(r, wall)


def _pack(r, wall):
    t = r.get("timings", {})
    raw = (r.get("content") or "").strip()
    dn, da = t.get("draft_n", 0), t.get("draft_n_accepted", 0)
    return {
        "answer": raw,
        "tokens": ev.parse_tokens(raw),
        "e2e_ms": round(wall, 1),
        "prefill_ms": round(t.get("prompt_ms", 0), 1),
        "decode_tps": round(t.get("predicted_per_second", 0), 2),
        "predicted_n": t.get("predicted_n", 0),
        "draft_n": dn,
        "draft_accepted": da,
        "accept_rate": round(da / dn, 3) if dn else None,
    }


def extract(text, shots=SHOTS, stream=False, on_token=None):
    prompt = ev.build_raw_prompt(text, shots=shots, rules_mode=RULES)
    return call_llama(prompt, stream=stream, on_token=on_token)


HTML = r"""<!doctype html>
<html lang="zh-Hant"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>12B + MTP 地點抽取</title>
<style>
:root{--bg:#0f1115;--card:#171a21;--line:#262b36;--fg:#e6e9ef;--mut:#8b93a7;--acc:#4ea1ff;--ok:#3ddc97;--warn:#ffb74d}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.6 -apple-system,"Noto Sans TC",sans-serif;padding:24px}
h1{font-size:19px;margin:0 0 4px}
.sub{color:var(--mut);font-size:13px;margin-bottom:20px}
.wrap{max-width:940px;margin:0 auto}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:18px;margin-bottom:16px}
textarea{width:100%;min-height:76px;background:#0c0e13;color:var(--fg);border:1px solid var(--line);
 border-radius:8px;padding:12px;font:inherit;resize:vertical}
.row{display:flex;gap:10px;align-items:center;margin-top:12px;flex-wrap:wrap}
button{background:var(--acc);color:#04121f;border:0;border-radius:8px;padding:10px 18px;
 font:inherit;font-weight:700;cursor:pointer}
button.ghost{background:transparent;color:var(--fg);border:1px solid var(--line);font-weight:400}
button:disabled{opacity:.5;cursor:not-allowed}
label{color:var(--mut);font-size:13px}
input[type=number]{width:64px;background:#0c0e13;color:var(--fg);border:1px solid var(--line);
 border-radius:6px;padding:6px;text-align:center}
.ans{font-size:22px;font-weight:700;color:var(--ok);word-break:break-all;min-height:34px}
.chips{display:flex;gap:8px;flex-wrap:wrap;margin-top:8px}
.chip{background:#1e2430;border-radius:999px;padding:3px 11px;font-size:12px;color:var(--mut)}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(128px,1fr));gap:10px;margin-top:14px}
.kpi{background:#0c0e13;border:1px solid var(--line);border-radius:8px;padding:10px 12px}
.kpi .k{color:var(--mut);font-size:11px;letter-spacing:.06em;text-transform:uppercase}
.kpi .v{font-size:19px;font-weight:700;margin-top:2px}
.kpi .v small{font-size:11px;color:var(--mut);font-weight:400}
.hit{color:var(--ok)} .miss{color:var(--warn)}
table{width:100%;border-collapse:collapse;font-size:13px;margin-top:10px}
th,td{text-align:left;padding:6px 8px;border-bottom:1px solid var(--line)}
th{color:var(--mut);font-weight:400;font-size:11px;text-transform:uppercase}
.err{color:#ff6b6b}
.hint{color:var(--mut);font-size:12px;margin-top:10px}
</style></head><body><div class="wrap">
<h1>Gemma 4 12B nav-LoRA + MTP</h1>
<div class="sub">地點抽取實測介面 · llama.cpp /completion · draft head 已掛載</div>

<div class="card">
  <textarea id="q" placeholder="輸入路線描述，例如：從大廳往會議室走，途中經過櫃檯">從大廳往會議室走，途中經過櫃檯</textarea>
  <div class="row">
    <button id="go">抽取</button>
    <button class="ghost" id="bench">跑 20 次（測穩定度）</button>
    <label>shots <input type="number" id="shots" value="6" min="0" max="6"></label>
  </div>
</div>

<div class="card">
  <div class="ans" id="ans">—</div>
  <div class="chips" id="chips"></div>
  <div class="grid">
    <div class="kpi"><div class="k">E2E</div><div class="v"><span id="e2e">—</span> <small>ms</small></div></div>
    <div class="kpi"><div class="k">prefill</div><div class="v"><span id="pf">—</span> <small>ms</small></div></div>
    <div class="kpi"><div class="k">decode</div><div class="v"><span id="dts">—</span> <small>t/s</small></div></div>
    <div class="kpi"><div class="k">draft 接受</div><div class="v"><span id="acc">—</span></div></div>
  </div>
  <div class="hint" id="hint"></div>
</div>

<div class="card" id="benchcard" style="display:none">
  <div class="k" style="color:var(--mut);font-size:11px;letter-spacing:.06em;text-transform:uppercase">穩定度</div>
  <table><thead><tr><th>項目</th><th>p50</th><th>p95</th><th>min</th><th>max</th></tr></thead>
  <tbody id="bt"></tbody></table>
</div>

<script>
const $ = id => document.getElementById(id);
async function post(url, body){
  const r = await fetch(url, {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  const j = await r.json();
  if(!r.ok) throw new Error(j.error || 'HTTP '+r.status);
  return j;
}
function render(d){
  $('ans').textContent = d.answer || '(空)';
  $('ans').className = 'ans' + (d.answer ? '' : ' err');
  $('chips').innerHTML = (d.tokens||[]).map(t=>`<span class="chip">${t}</span>`).join('');
  $('e2e').textContent = d.e2e_ms;
  $('pf').textContent = d.prefill_ms;
  $('dts').textContent = d.decode_tps;
  $('acc').innerHTML = d.accept_rate==null ? '—'
     : `<span class="hit">${(d.accept_rate*100).toFixed(0)}%</span> <small>${d.draft_accepted}/${d.draft_n}</small>`;
  $('hint').textContent = `輸出 ${d.predicted_n} token · draft 提案 ${d.draft_n} 個、接受 ${d.draft_accepted} 個`
    + (d.ttft_ms!=null ? ` · 首字 ${d.ttft_ms} ms` : '');
}
// 串流：SSE 逐段更新，讓「感覺速度」跟得上實際速度
async function extractStream(text, shots){
  const r = await fetch('/api/extract', {method:'POST',
    headers:{'Content-Type':'application/json'},
    body: JSON.stringify({text, shots, stream:true})});
  if(!r.ok) throw new Error('HTTP '+r.status);
  const reader = r.body.getReader(), dec = new TextDecoder();
  let buf = '', acc = '', t0 = performance.now(), ttft = null, last = null;
  $('ans').textContent = ''; $('chips').innerHTML = '';
  while(true){
    const {value, done} = await reader.read();
    if(done) break;
    buf += dec.decode(value, {stream:true});
    let i;
    while((i = buf.indexOf('\n\n')) >= 0){
      const line = buf.slice(0, i).trim(); buf = buf.slice(i + 2);
      if(!line.startsWith('data:')) continue;
      const j = JSON.parse(line.slice(5));
      if(j.tok){ acc += j.tok; $('ans').textContent = acc;
                 if(ttft===null) ttft = Math.round(performance.now() - t0); }
      else if(j.error) throw new Error(j.error);
      else if(j.done) last = j.done;
    }
  }
  if(!last) throw new Error('no result');
  last.ttft_ms = ttft;
  render(last);
}
$('go').onclick = async () => {
  $('go').disabled = true;
  try { await extractStream($('q').value, +$('shots').value); }
  catch(e){ $('ans').textContent = '錯誤：'+e.message; $('ans').className='ans err'; }
  finally { $('go').disabled = false; }
};
$('bench').onclick = async () => {
  $('bench').disabled = true; $('benchcard').style.display='block';
  $('bt').innerHTML = '<tr><td colspan="5">執行中…</td></tr>';
  try {
    const j = await post('/api/bench', {text:$('q').value, shots:+$('shots').value, n:20});
    $('bt').innerHTML = `<tr><td>E2E (ms)</td><td>${j.e2e_p50}</td><td>${j.e2e_p95}</td><td>${j.e2e_min}</td><td>${j.e2e_max}</td></tr>
      <tr><td>decode (t/s)</td><td>${j.tps_p50}</td><td>${j.tps_p95}</td><td>${j.tps_min}</td><td>${j.tps_max}</td></tr>
      <tr><td>接受率</td><td colspan="4">${j.acc}</td></tr>
      <tr><td>輸出唯一值</td><td colspan="4">${j.unique} / ${j.n}</td></tr>`;
  } catch(e){ $('bt').innerHTML = '<tr><td colspan="5" class="err">'+e.message+'</td></tr>'; }
  finally { $('bench').disabled = false; }
};
</script></div></body></html>"""


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json"):
        data = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _sse(self, obj):
        self.wfile.write(("data: " + json.dumps(obj, ensure_ascii=False) + "\n\n").encode())
        self.wfile.flush()

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            self._send(200, HTML, "text/html")
        elif self.path == "/health":
            self._send(200, json.dumps({"ok": True}))
        else:
            self._send(404, json.dumps({"error": "not found"}))

    def do_POST(self):
        try:
            n = int(self.headers.get("Content-Length", 0))
            req = json.loads(self.rfile.read(n) or b"{}")
        except Exception as e:
            self._send(400, json.dumps({"error": f"bad request: {e}"}))
            return

        try:
            if self.path == "/api/extract":
                shots = req.get("shots", SHOTS)
                if req.get("stream"):
                    # SSE：每個 token 一段，最後一段是完整結果
                    self.send_response(200)
                    self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                    self.send_header("Cache-Control", "no-cache")
                    self.send_header("X-Accel-Buffering", "no")
                    self.end_headers()
                    try:
                        d = extract(req.get("text", ""), shots, stream=True,
                                    on_token=lambda s: self._sse({"tok": s}))
                    except Exception as e:
                        self._sse({"error": f"{type(e).__name__}: {e}"})
                        return
                    self._sse({"done": d})
                    return
                self._send(200, json.dumps(extract(req.get("text", ""), shots), ensure_ascii=False))

            elif self.path == "/api/bench":
                shots = req.get("shots", SHOTS)
                text = req.get("text", "")
                runs = int(req.get("n", 20))
                e2es, tpss, accs, outs = [], [], [], []
                dn = da = 0
                for _ in range(runs):
                    d = extract(text, shots)
                    e2es.append(d["e2e_ms"])
                    tpss.append(d["decode_tps"])
                    outs.append(d["answer"])
                    dn += d["draft_n"]
                    da += d["draft_accepted"] or 0
                    if d["accept_rate"] is not None:
                        accs.append(d["accept_rate"])
                e2es.sort(); tpss.sort()
                q = lambda a, p: a[min(len(a) - 1, int(len(a) * p))]
                self._send(200, json.dumps({
                    "n": runs,
                    "e2e_p50": round(q(e2es, .50), 1), "e2e_p95": round(q(e2es, .95), 1),
                    "e2e_min": round(e2es[0], 1), "e2e_max": round(e2es[-1], 1),
                    "tps_p50": round(q(tpss, .50), 2), "tps_p95": round(q(tpss, .95), 2),
                    "tps_min": round(tpss[0], 2), "tps_max": round(tpss[-1], 2),
                    "acc": f"{da}/{dn} = {da/dn:.3f}" if dn else "—",
                    "unique": len(set(outs)),
                }, ensure_ascii=False))
            else:
                self._send(404, json.dumps({"error": "not found"}))
        except Exception as e:
            self._send(500, json.dumps({"error": f"{type(e).__name__}: {e}"}))


if __name__ == "__main__":
    print("GUI: http://127.0.0.1:8090   (backend llama-server:8080)")
    ThreadingHTTPServer(("0.0.0.0", 8090), H).serve_forever()
