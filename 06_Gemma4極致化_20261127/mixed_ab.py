#!/usr/bin/env python3
"""G14：n-max × adaptive 對「一般問答」的影響（含 JSON / 短答對照）。

用法（server 已在 8080）：mixed_ab.py --tag n5
輸出：raw/mixed_<tag>.jsonl
"""
import argparse, json, os, statistics, sys, time, urllib.request

sys.path.insert(0, "/home/jetson/Desktop/for_jetson")
import eval_jetson as ev

CHAT = "http://127.0.0.1:8080/v1/chat/completions"
COMP = "http://127.0.0.1:8080/completion"
CASES = [
    ("short", "用一句話解釋光合作用是什麼。", 64),
    ("medium", "用三個項目符號說明程式語言學習的三個好處。", 128),
    ("long", "詳細說明 Jetson Orin 的記憶體架構與頻寬對 LLM 的影響，至少三段。", 256),
    ("json", "用 JSON 陣列列出三個常見水果，每個含 name 與 color 欄位。", 128),
]
NAV = "從大廳往會議室走，途中經過櫃檯"


def chat(p, mt):
    b = {"messages": [{"role": "user", "content": p}], "temperature": 0,
         "max_tokens": mt, "cache_prompt": False,
         "chat_template_kwargs": {"enable_thinking": False}}
    rq = urllib.request.Request(CHAT, data=json.dumps(b).encode(),
                                headers={"Content-Type": "application/json"})
    t0 = time.perf_counter()
    r = json.loads(urllib.request.urlopen(rq, timeout=300).read())
    return (time.perf_counter() - t0) * 1000, r


def comp(p):
    b = {"prompt": p, "n_predict": 32, "temperature": 0.0, "top_k": 1,
         "stop": ["\n"], "cache_prompt": False, "stream": False}
    rq = urllib.request.Request(COMP, data=json.dumps(b).encode(),
                                headers={"Content-Type": "application/json"})
    t0 = time.perf_counter()
    r = json.loads(urllib.request.urlopen(rq, timeout=300).read())
    return (time.perf_counter() - t0) * 1000, r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True)
    ap.add_argument("--reps", type=int, default=6)
    args = ap.parse_args()
    os.makedirs("raw", exist_ok=True)
    out = open(f"raw/mixed_{args.tag}.jsonl", "w", encoding="utf-8")
    chat("暖機", 8)
    comp(ev.build_raw_prompt(NAV, rules_mode="lite"))
    summ = []
    for name, p, mt in CASES:
        rows = []
        for _ in range(args.reps):
            w, r = chat(p, mt)
            t = r.get("timings", {})
            g, a = t.get("draft_n", 0), t.get("draft_n_accepted", 0)
            rec = {"kind": name, "e2e_ms": round(w, 1),
                   "decode_tps": round(t.get("predicted_per_second", 0), 2),
                   "accept": round(a / g, 4) if g else 0.0,
                   "draft_n": g, "draft_accepted": a,
                   "prompt_ms": round(t.get("prompt_ms", 0), 1),
                   "predicted_n": t.get("predicted_n", 0)}
            rows.append(rec)
            out.write(json.dumps(rec, ensure_ascii=False) + "\n")
        out.flush()
        d = [x["decode_tps"] for x in rows]
        ac = [x["accept"] for x in rows if x["accept"]]
        s = {"tag": args.tag, "kind": name, "n": len(rows),
             "decode_median": round(statistics.median(d), 1),
             "accept": round(statistics.mean(ac), 3) if ac else 0.0}
        summ.append(s)
        print(json.dumps(s, ensure_ascii=False), flush=True)
    # nav 短答
    rows = []
    for _ in range(args.reps):
        w, r = comp(ev.build_raw_prompt(NAV, rules_mode="lite"))
        t = r.get("timings", {})
        g, a = t.get("draft_n", 0), t.get("draft_n_accepted", 0)
        rec = {"kind": "nav", "e2e_ms": round(w, 1),
               "decode_tps": round(t.get("predicted_per_second", 0), 2),
               "accept": round(a / g, 4) if g else 0.0,
               "draft_n": g, "draft_accepted": a,
               "prompt_ms": round(t.get("prompt_ms", 0), 1)}
        rows.append(rec)
        out.write(json.dumps(rec, ensure_ascii=False) + "\n")
    out.flush(); out.close()
    e = [x["e2e_ms"] for x in rows]
    ac = [x["accept"] for x in rows if x["accept"]]
    s = {"tag": args.tag, "kind": "nav", "n": len(rows),
         "e2e_median": round(statistics.median(e), 0),
         "accept": round(statistics.mean(ac), 3) if ac else 0.0}
    print(json.dumps(s, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
