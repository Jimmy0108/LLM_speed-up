#!/usr/bin/env python3
"""12B nav-LoRA 評測：nav 正確率 + 推論速度 + 100 次穩定性。

用法（server 已在 8080）：
    eval12_ab.py --tag base [--reps 100] [--limit 0]
輸出：raw12/nav12_<tag>.jsonl、raw12/nav12_<tag>_summary.json
"""
import argparse
import json
import os
import statistics
import sys
import time
import urllib.request

sys.path.insert(0, "/home/jetson/Desktop/for_jetson")
import eval_jetson as ev  # noqa: E402

NAV = "/home/jetson/Desktop/for_jetson/datasets/nav_testset.jsonl"
COMP = "http://127.0.0.1:8080/completion"
PROMPT = "從大廳往會議室走，途中經過櫃檯"


def complete(prompt, max_tokens=48, cache=False):
    body = json.dumps({
        "prompt": prompt, "n_predict": max_tokens, "temperature": 0.0,
        "top_k": 1, "stop": ["\n"], "cache_prompt": cache, "stream": False,
    }).encode()
    req = urllib.request.Request(COMP, data=body,
                                 headers={"Content-Type": "application/json"})
    t0 = time.perf_counter()
    r = json.loads(urllib.request.urlopen(req, timeout=300).read())
    return (time.perf_counter() - t0) * 1000, r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True)
    ap.add_argument("--reps", type=int, default=100)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--rules", default="lite", choices=["lite", "full", "none"])
    ap.add_argument("--shots", type=int, default=None,
                    help="few-shot 數量（None=全部）")
    ap.add_argument("--cache", action="store_true",
                    help="開啟 KV prefix cache（cache_prompt=true）")
    ap.add_argument("--prefix", default="", choices=["", "gemma"],
                    help="prompt 尾端接關閉的思考通道（gemma）")
    args = ap.parse_args()
    os.makedirs("raw12", exist_ok=True)
    out = open(f"raw12/nav12_{args.tag}.jsonl", "w", encoding="utf-8")

    rows = [json.loads(l) for l in open(NAV, encoding="utf-8") if l.strip()]
    if args.limit:
        rows = rows[: args.limit]

    PFX = "<|channel>thought\n<channel|>" if args.prefix == "gemma" else ""

    complete(ev.build_raw_prompt("暖機", shots=args.shots, rules_mode=args.rules) + PFX, 8, cache=args.cache)

    items = []
    for i, r in enumerate(rows, 1):
        p = ev.build_raw_prompt(r["prompt"], shots=args.shots, rules_mode=args.rules) + PFX
        e2e, resp = complete(p, 48, cache=args.cache)
        raw = (resp.get("content") or "").strip()
        t = resp.get("timings", {})
        pred = ev.parse_tokens(raw)
        gold = [str(g).strip().lower() for g in r["expected"]]
        _, _, f1 = ev.set_scores(pred, gold)
        rec = {
            "kind": "nav", "id": r["id"], "cat": r.get("category", "?"),
            "cache_n": t.get("cache_n", 0),
            "em": pred == gold, "f1": round(f1, 4), "raw": raw,
            "e2e_ms": round(e2e, 1),
            "prompt_n": t.get("prompt_n", 0),
            "prompt_ms": round(t.get("prompt_ms", 0), 1),
            "prompt_tps": round(t.get("prompt_per_second", 0), 1),
            "predicted_n": t.get("predicted_n", 0),
            "decode_tps": round(t.get("predicted_per_second", 0), 2),
            "draft_n": t.get("draft_n", 0),
            "draft_accepted": t.get("draft_n_accepted", 0),
        }
        items.append(rec)
        out.write(json.dumps(rec, ensure_ascii=False) + "\n")
        out.flush()
        if i % 20 == 0:
            print(f"  nav {i}/{len(rows)}", flush=True)

    n = len(items)
    em = sum(x["em"] for x in items) / n
    f1 = statistics.mean(x["f1"] for x in items)
    e2e = [x["e2e_ms"] for x in items]
    pm = [x["prompt_ms"] for x in items[1:]]
    dt = [x["decode_tps"] for x in items if x["decode_tps"]]
    pt = [x["prompt_tps"] for x in items if x["prompt_tps"]]
    print(f"NAV n={n} EM={em:.4f} F1={f1:.4f} "
          f"E2E中位={statistics.median(e2e):.0f}ms "
          f"prefill中位={statistics.median(pm):.0f}ms "
          f"prefill={statistics.median(pt):.1f}t/s "
          f"decode={statistics.median(dt):.1f}t/s", flush=True)

    # 100 次連續穩定性
    stab = []
    t0 = time.perf_counter()
    fixed = ev.build_raw_prompt(PROMPT, shots=args.shots, rules_mode=args.rules) + PFX
    for i in range(args.reps):
        e2e_ms, resp = complete(fixed, 32, cache=args.cache)
        t = resp.get("timings", {})
        rec = {
            "kind": "stability", "rep": i, "e2e_ms": round(e2e_ms, 1),
            "prompt_n": t.get("prompt_n", 0),
            "prompt_ms": round(t.get("prompt_ms", 0), 1),
            "predicted_n": t.get("predicted_n", 0),
            "decode_tps": round(t.get("predicted_per_second", 0), 2),
            "draft_n": t.get("draft_n", 0),
            "draft_accepted": t.get("draft_n_accepted", 0),
            "content": (resp.get("content") or "").strip(),
        }
        stab.append(rec)
        out.write(json.dumps(rec, ensure_ascii=False) + "\n")
        out.flush()
        if (i + 1) % 20 == 0:
            print(f"  stab {i+1}/{args.reps}  {time.perf_counter()-t0:.0f}s", flush=True)
    out.close()

    se = [x["e2e_ms"] for x in stab]
    summary = {
        "tag": args.tag, "rules": args.rules, "shots": args.shots,
        "cache": args.cache, "nav_n": n,
        "em": round(em, 4), "f1": round(f1, 4),
        "nav_e2e_median_ms": round(statistics.median(e2e), 1),
        "nav_prefill_ms_median": round(statistics.median(pm), 1),
        "nav_prefill_tps_median": round(statistics.median(pt), 1),
        "nav_decode_tps_median": round(statistics.median(dt), 2),
        "stab_n": len(stab),
        "stab_e2e_median_ms": round(statistics.median(se), 1),
        "stab_e2e_p95_ms": round(sorted(se)[int(len(se) * 0.95)], 1),
        "stab_e2e_max_ms": round(max(se), 1),
        "stab_unique_outputs": len({x["content"] for x in stab}),
    }
    with open(f"raw12/nav12_{args.tag}_summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=1)
    print("SUMMARY " + json.dumps(summary, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()