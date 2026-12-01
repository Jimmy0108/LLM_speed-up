"""終端機 client：送出一句地點描述，用表格印出 TTFT / E2E / prefill / decode。

用法:
  ros2 run ornith_nav_ros2 nav_client "從大廳往會議室走，途中經過櫃檯"
  ros2 run ornith_nav_ros2 nav_client            # 互動模式
  ros2 run ornith_nav_ros2 nav_client --json "..."   # 原始 JSON
"""

from __future__ import annotations

import json
import sys
import threading
import time
import uuid

import rclpy
from rclpy.node import Node
from std_msgs.msg import String

# ---- 終端機顏色（沒有 tty 就關掉）--------------------------------------
_TTY = sys.stdout.isatty()


def _c(code: str, s: str) -> str:
    return f"\033[{code}m{s}\033[0m" if _TTY else s


def dim(s: str) -> str:
    return _c("2", s)


def bold(s: str) -> str:
    return _c("1", s)


def green(s: str) -> str:
    return _c("32", s)


def yellow(s: str) -> str:
    return _c("33", s)


def cyan(s: str) -> str:
    return _c("36", s)


def red(s: str) -> str:
    return _c("31", s)


# ---- 表格繪製 ---------------------------------------------------------
def _w(s: str) -> int:
    """顯示寬度（CJK 算 2，忽略 ANSI 顏色碼）。"""
    import re
    import unicodedata

    plain = re.sub(r"\033\[[0-9;]*m", "", s)
    return sum(2 if unicodedata.east_asian_width(ch) in "WF" else 1 for ch in plain)


def _pad(s: str, width: int) -> str:
    return s + " " * max(0, width - _w(s))


def render_table(d: dict) -> str:
    if not d.get("success", False):
        return red(f"✗ 失敗：{d.get('error', 'unknown')}")

    places = d.get("places") or []
    places_text = d.get("places_text") or "（無）"
    ttft = d.get("ttft_ms", 0) or 0
    e2e = d.get("latency_ms", 0) or 0
    pf = d.get("prefill_ms", 0) or 0
    dec = d.get("decode_ms", 0) or 0
    tps = d.get("decode_tps", 0) or 0
    cache_n = d.get("cache_n", 0) or 0
    prompt_n = d.get("prompt_n", 0) or 0
    # llama.cpp: prompt_n = 這次「新算」的 token 數，cache_n = 從快取沿用的
    # 總 token = prompt_n + cache_n
    new_tok = prompt_n
    total_tok = prompt_n + cache_n
    hit = (cache_n / total_tok * 100.0) if total_tok else 0.0
    dn, da = d.get("draft_n", 0) or 0, d.get("draft_accepted", 0) or 0
    ar = d.get("accept_rate")
    pred_n = d.get("predicted_n", 0) or 0

    # 速度條：prefill / decode 佔 E2E 的比例
    bar_w = 24
    pf_bar = int(bar_w * (pf / e2e)) if e2e else 0
    dec_bar = int(bar_w * (dec / e2e)) if e2e else 0
    other = max(0, bar_w - pf_bar - dec_bar)
    bar = (cyan("█" * pf_bar) + green("█" * dec_bar) + dim("·" * other)) if e2e else ""

    rows = [
        ("地點", bold(green(places_text)) if places else yellow(places_text)),
        ("原始", dim(repr(d.get("raw", "")))),
        ("TTFT", f"{ttft:>7.0f} ms  {dim('首字')}"),
        ("E2E", f"{e2e:>7.0f} ms  {bar}"),
        ("prefill", f"{pf:>7.0f} ms  {dim(f'新算 {new_tok} / 總 {total_tok} token')}"),
        ("decode", f"{dec:>7.0f} ms  {dim(f'{pred_n} token @ {tps:.2f} t/s')}"),
        ("KV 命中", f"{cache_n:>4d}/{total_tok:<4d}  {dim(f'{hit:.0f}%')}"),
        (
            "MTP",
            (
                f"{da:>3d}/{dn:<3d}  {dim(f'接受率 {ar * 100:.0f}%')}"
                if dn
                else dim("—")
            ),
        ),
    ]

    k_w = max(_w(k) for k, _ in rows)
    v_w = max(_w(v) for _, v in rows)
    inner = k_w + v_w + 3

    out = [
        dim("┌" + "─" * inner + "┐"),
    ]
    for k, v in rows:
        out.append(dim("│") + " " + _pad(cyan(k), k_w) + dim(" │ ") + _pad(v, v_w) + dim(" │"))
    out.append(dim("└" + "─" * inner + "┘"))
    return "\n".join(out)


class OrnithNavClient(Node):
    def __init__(self) -> None:
        super().__init__("ornith_nav_client")
        self._pub = self.create_publisher(String, "/ornith/nav/request", 10)
        self.create_subscription(String, "/ornith/nav/response", self._on_response, 10)
        self.create_subscription(String, "/ornith/nav/chunk", self._on_chunk, 50)
        self._lock = threading.Lock()
        self._events: dict[str, threading.Event] = {}
        self._responses: dict[str, dict] = {}
        self._chunks: dict[str, list] = {}
        self._seen_seq: dict[str, int] = {}
        self._discovered = False
        self._active: str | None = None
        self._final_done: set[str] = set()
        self._ask_lock = threading.Lock()
        self._on_tok = None

    def _on_chunk(self, msg: String) -> None:
        try:
            d = json.loads(msg.data)
        except Exception:  # noqa: BLE001
            return
        req_id = str(d.get("request_id", ""))
        with self._lock:
            self._chunks.setdefault(req_id, []).append(d)
            active = self._active
            cb = None
            if (self._on_tok is not None and req_id == active
                    and d.get("seq", 0) > self._seen_seq.get(req_id, 0)):
                self._seen_seq[req_id] = d.get("seq", 0)
                cb = self._on_tok
        if cb is not None:
            cb(d)
            if d.get("final"):
                with self._lock:
                    self._final_done.add(req_id)

    def _on_response(self, msg: String) -> None:
        try:
            data = json.loads(msg.data)
        except Exception:  # noqa: BLE001
            return
        req_id = str(data.get("request_id", ""))
        with self._lock:
            self._responses[req_id] = data
            if req_id not in self._chunks:
                self._chunks[req_id] = []
            event = self._events.get(req_id)
        if event is not None:
            event.set()

    def ask(self, query: str, timeout_s: float = 120.0) -> dict | None:
        # 同時間只允許一個請求（node 端也只有一個 active request）
        with self._ask_lock:
            return self._ask(query, timeout_s)

    def _ask(self, query: str, timeout_s: float = 120.0) -> dict | None:
        # 只在第一次等 ROS discovery；之後直接送
        if not self._discovered:
            for _ in range(50):
                if self._pub.get_subscription_count() > 0:
                    break
                time.sleep(0.1)
            self._discovered = True

        req_id = uuid.uuid4().hex[:8]
        event = threading.Event()
        with self._lock:
            self._events[req_id] = event
            self._chunks[req_id] = []
            self._seen_seq[req_id] = 0
            self._final_done.discard(req_id)
            self._active = req_id
        payload = {"query": query, "request_id": req_id}
        self._pub.publish(String(data=json.dumps(payload, ensure_ascii=False)))
        if not event.wait(timeout_s):
            self._cleanup(req_id)
            return None
        # chunk 與 response 走不同 publisher，DDS 可能亂序；
        # 等最後一則 chunk 真的印完（最多 0.5 s），避免尾 token 被截掉
        if self._on_tok is not None:
            deadline = time.perf_counter() + 0.5
            while time.perf_counter() < deadline:
                with self._lock:
                    if req_id in self._final_done:
                        break
                time.sleep(0.005)
        with self._lock:
            data = self._responses.pop(req_id, None)
            if self._active == req_id:
                self._active = None
        self._cleanup(req_id)
        return data

    def _cleanup(self, req_id: str) -> None:
        with self._lock:
            self._events.pop(req_id, None)
            self._chunks.pop(req_id, None)
            self._seen_seq.pop(req_id, None)
            self._final_done.discard(req_id)
            self._responses.pop(req_id, None)
            if self._active == req_id:
                self._active = None

    def take_chunks(self, req_id: str) -> list:
        with self._lock:
            return self._chunks.pop(req_id, [])


def _spin(node: OrnithNavClient, stop_evt: threading.Event | None = None) -> None:
    """背景 spin：單次例外不會讓整個 client 靜默死掉。"""
    while rclpy.ok() and (stop_evt is None or not stop_evt.is_set()):
        try:
            rclpy.spin_once(node, timeout_sec=0.1)
        except Exception:  # noqa: BLE001
            if not rclpy.ok():
                break
            time.sleep(0.05)


def main(args=None) -> None:
    as_json = "--json" in sys.argv
    stream = "--stream" in sys.argv
    argv = [a for a in sys.argv[1:] if a not in ("--json", "--stream")]

    rclpy.init(args=args)
    node = OrnithNavClient()
    stop_evt = threading.Event()
    spin_thread = threading.Thread(target=_spin, args=(node, stop_evt), daemon=True)
    spin_thread.start()

    def show(result: dict | None) -> None:
        if result is None:
            print(red("timeout"))
            return
        print(json.dumps(result, ensure_ascii=False, indent=2) if as_json else render_table(result))

    def on_tok(d: dict) -> None:
        # 串流：只吐答案，不印額外提示
        sys.stdout.write(cyan(d.get("tok", "")))
        if d.get("final"):
            sys.stdout.write("\n")
        sys.stdout.flush()

    if stream:
        node._on_tok = on_tok

    try:
        if argv:
            query = " ".join(argv).strip()
            if query:
                result = node.ask(query)
                if stream and result is not None:
                    print("\n")
                show(result)
            return

        print(bold("Gemma 4 12B / Ornith 9B nav-LoRA · 地點抽取"))
        hint = "串流模式（Enter 送出）" if stream else "輸入地點描述，Enter 送出"
        print(dim(hint + "；Ctrl-D 離開。"), "\n")
        for line in sys.stdin:
            query = line.strip()
            if not query:
                continue
            t0 = time.perf_counter()
            result = node.ask(query)
            if stream and result is not None:
                print("\n")  # 串流結束，空行分隔表格
            show(result)
            if result is not None and not stream:
                print(dim(f"wall {(time.perf_counter() - t0) * 1000:.0f} ms"), "\n")
            elif result is not None:
                print()
    except KeyboardInterrupt:
        pass
    finally:
        stop_evt.set()
        spin_thread.join(timeout=2.0)
        node.destroy_node()
        try:
            if rclpy.ok():
                rclpy.shutdown()
        except Exception:  # noqa: BLE001
            pass


if __name__ == "__main__":
    main()