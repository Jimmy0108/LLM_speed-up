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
        self._lock = threading.Lock()
        self._events: dict[str, threading.Event] = {}
        self._responses: dict[str, dict] = {}

    def _on_response(self, msg: String) -> None:
        try:
            data = json.loads(msg.data)
        except Exception:  # noqa: BLE001
            return
        req_id = str(data.get("request_id", ""))
        with self._lock:
            self._responses[req_id] = data
            event = self._events.get(req_id)
        if event is not None:
            event.set()

    def ask(self, query: str, timeout_s: float = 120.0) -> dict | None:
        # 等 ROS discovery 完成，避免第一筆發布掉在還沒連上的 subscription 前
        for _ in range(50):
            if self._pub.get_subscription_count() > 0:
                break
            time.sleep(0.1)

        req_id = uuid.uuid4().hex[:8]
        event = threading.Event()
        with self._lock:
            self._events[req_id] = event
        payload = {"query": query, "request_id": req_id}
        self._pub.publish(String(data=json.dumps(payload, ensure_ascii=False)))
        if not event.wait(timeout_s):
            with self._lock:
                self._events.pop(req_id, None)
            return None
        with self._lock:
            self._events.pop(req_id, None)
            return self._responses.pop(req_id, None)


def _spin(node: OrnithNavClient) -> None:
    try:
        rclpy.spin(node)
    except Exception:  # noqa: BLE001
        pass


def main(args=None) -> None:
    as_json = "--json" in sys.argv
    argv = [a for a in sys.argv[1:] if a != "--json"]

    rclpy.init(args=args)
    node = OrnithNavClient()
    spin_thread = threading.Thread(target=_spin, args=(node,), daemon=True)
    spin_thread.start()

    def show(result: dict | None) -> None:
        if result is None:
            print(red("timeout"))
            return
        print(json.dumps(result, ensure_ascii=False, indent=2) if as_json else render_table(result))

    try:
        if argv:
            query = " ".join(argv).strip()
            if query:
                show(node.ask(query))
            return

        print(bold("Gemma 4 12B nav-LoRA · 地點抽取"))
        print(dim("輸入地點描述，Enter 送出；Ctrl-D 離開。"), "\n")
        for line in sys.stdin:
            query = line.strip()
            if not query:
                continue
            t0 = time.perf_counter()
            result = node.ask(query)
            show(result)
            if result is not None:
                print(dim(f"wall {(time.perf_counter() - t0) * 1000:.0f} ms"), "\n")
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        try:
            rclpy.shutdown()
        except Exception:  # noqa: BLE001
            pass


if __name__ == "__main__":
    main()