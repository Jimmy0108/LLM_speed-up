"""TCP ↔ ROS 2 橋接：讓外部接收端（例如 192.168.0.121）直接送文字、收地點。

通訊協定：UTF-8、以 ``\\n`` 分隔一行一筆（UDP 一則 datagram 就是一筆）。
  請求  純文字，或 JSON {"query": "...", "request_id": "..."}
  回應  純文字 ``places_text``（無地點 = （無）），或 --json 完整結果
  特殊  PING → PONG

用法：
  # TCP：我們開 9000，對方連進來（導航建議用這個：會重傳、不重複）
  ros2 run ornith_nav_ros2 nav_bridge --listen 0.0.0.0:9000

  # TCP：我們主動連到對方
  ros2 run ornith_nav_ros2 nav_bridge --connect 192.168.0.121:9000

  # UDP 備援：一則 datagram 一筆
  ros2 run ornith_nav_ros2 nav_bridge --udp --listen 0.0.0.0:9000

  # JSON 模式（長文含換行時用）
  ros2 run ornith_nav_ros2 nav_bridge --listen 0.0.0.0:9000 --json

兩種模式都支援 request_id 冪等：同一個 id 在 5 分鐘內重送，會回同一個答案，
不會重跑推論（12B 兩次生成不保證一樣，導航不能接受）。

UDP 注意：
  - 一則 datagram 上限約 1472 bytes 才不會被 IP  fragmentation；長文建議 < 1200 bytes。
  - UDP 會掉包：請帶 request_id，重送同一筆時 bridge 會回快取結果，不會重算。
  - 建議心跳：每 30 s 送一次 PING。
"""

from __future__ import annotations

import json
import queue
import signal
import socket
import sys
import threading
import time

import rclpy

from ornith_nav_ros2.nav_client import OrnithNavClient, _spin


def _log(msg: str) -> None:
    print(f"[bridge] {msg}", file=sys.stderr, flush=True)


def _split_hostport(value: str, default_host: str) -> tuple[str, int]:
    if ":" in value:
        host, port = value.rsplit(":", 1)
        return host or default_host, int(port)
    return default_host, int(value)


def _parse_args(argv: list[str]) -> dict:
    opts = {
        "mode": "connect",
        "peer": "192.168.0.121:9000",
        "listen": "0.0.0.0:9000",
        "json": False,
        "udp": False,
        "timeout": 120.0,
        "quiet": False,
    }
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--connect":
            i += 1
            opts["mode"] = "connect"
            opts["peer"] = argv[i]
        elif a == "--listen":
            i += 1
            opts["mode"] = "listen"
            opts["listen"] = argv[i]
        elif a == "--timeout":
            i += 1
            opts["timeout"] = float(argv[i])
        elif a == "--json":
            opts["json"] = True
        elif a == "--udp":
            opts["udp"] = True
        elif a in ("--quiet", "-q"):
            opts["quiet"] = True
        elif a in ("-h", "--help"):
            print(__doc__)
            raise SystemExit(0)
        else:
            raise SystemExit(f"unknown option: {a}")
        i += 1
    return opts


def _format(res: dict | None, as_json: bool) -> str:
    if res is None:
        if as_json:
            return json.dumps({"success": False, "error": "timeout"}, ensure_ascii=False)
        return "ERROR timeout"
    if as_json:
        return json.dumps(res, ensure_ascii=False)
    if not res.get("success", False):
        return f"ERROR {res.get('error', 'unknown')}"
    if res.get("empty"):
        return "ERROR empty output"
    return res.get("places_text") or "（無）"


class _ReplyCache:
    """request_id → 回應，5 分鐘；同一個 id 同時只算一次。

    導航重送很常見（timeout、換連線），沒有這個就會同一句跑兩次，
    而 12B 兩次的輸出不保證一樣。
    """

    def __init__(self, ttl: float = 300.0, maxsize: int = 128) -> None:
        self._ttl = ttl
        self._max = maxsize
        self._lock = threading.Lock()
        self._data: dict[str, tuple[float, str]] = {}
        self._busy: dict[str, threading.Event] = {}

    def resolve(self, key: str | None, compute) -> str:
        if not key:
            return compute()
        with self._lock:
            item = self._data.get(key)
            if item is not None and time.time() - item[0] < self._ttl:
                return item[1]
            ev = self._busy.get(key)
            owner = ev is None
            if owner:
                ev = threading.Event()
                self._busy[key] = ev
        if not owner:
            ev.wait(timeout=120.0)
            with self._lock:
                item = self._data.get(key)
            return item[1] if item is not None else "ERROR timeout"
        try:
            reply = compute()
        finally:
            with self._lock:
                self._busy.pop(key, None)
            ev.set()
        with self._lock:
            self._data[key] = (time.time(), reply)
            if len(self._data) > self._max:
                oldest = min(self._data, key=lambda k: self._data[k][0])
                self._data.pop(oldest, None)
        return reply


_CACHE = _ReplyCache()


def _parse_query(text: str) -> tuple[str, str | None]:
    req_id = None
    query = text
    if text.startswith("{"):
        try:
            obj = json.loads(text)
            query = str(obj.get("query", "")).strip()
            req_id = obj.get("request_id")
        except json.JSONDecodeError:
            pass
    return query, (str(req_id) if req_id is not None else None)


def _handle_text(node: OrnithNavClient, text: str, opts: dict) -> tuple[str, str | None]:
    """回傳 (回應字串, request_id)。同一個 request_id 只會真的算一次。"""
    query, req_id = _parse_query(text)
    if not query:
        return "ERROR empty query", req_id

    def compute() -> str:
        res = node.ask(query, timeout_s=opts["timeout"])
        if res is not None and req_id:
            res["request_id"] = req_id
        if res is not None and not opts["quiet"]:
            _log(
                f"{query[:28]!r} -> {res.get('places_text') or res.get('error', '')} "
                f"({res.get('latency_ms', 0):.0f} ms)"
            )
        return _format(res, opts["json"])

    return _CACHE.resolve(req_id, compute), req_id


def _handle_line(node: OrnithNavClient, text: str, opts: dict) -> str:
    return _handle_text(node, text, opts)[0]


def _serve(node: OrnithNavClient, opts: dict, stop: threading.Event) -> None:
    host, port = _split_hostport(opts["listen"], "0.0.0.0")
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((host, port))
    srv.listen(8)
    srv.settimeout(0.5)
    _log(f"TCP listening on {host}:{port}；本機 {socket.gethostname()} {_lan_ip()}:{port}")

    ask_lock = threading.Lock()

    def handle(conn: socket.socket, addr: tuple) -> None:
        _log(f"connect {addr[0]}:{addr[1]}")
        conn.settimeout(1.0)
        try:
            conn.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
        except OSError:
            pass
        buf = b""
        try:
            while not stop.is_set():
                try:
                    data = conn.recv(65536)
                except socket.timeout:
                    continue
                if not data:
                    break
                buf += data
                while b"\n" in buf:
                    raw, buf = buf.split(b"\n", 1)
                    text = raw.decode("utf-8", "replace").strip()
                    if not text:
                        continue
                    if text.upper() == "PING":
                        conn.sendall(b"PONG\n")
                        continue
                    with ask_lock:
                        reply = _handle_line(node, text, opts)
                    conn.sendall(reply.encode("utf-8") + b"\n")
        except OSError as exc:
            _log(f"{addr[0]}:{addr[1]} error: {exc}")
        finally:
            try:
                conn.close()
            except OSError:
                pass
            _log(f"disconnect {addr[0]}:{addr[1]}")

    try:
        while not stop.is_set():
            try:
                conn, addr = srv.accept()
            except socket.timeout:
                continue
            threading.Thread(target=handle, args=(conn, addr), daemon=True).start()
    finally:
        srv.close()


def _lan_ip() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))  # 不會真的送封包，只用來問路由表
        return s.getsockname()[0]
    except OSError:
        return "?"
    finally:
        s.close()


def _serve_udp(node: OrnithNavClient, opts: dict, stop: threading.Event) -> None:
    """UDP 版：一則 datagram 一筆查詢，原路回覆。

    - 收到就丟進 queue，接收迴圈永遠不會被推論卡住（重要：UDP 會重送）。
    - request_id 相同的重送由 _CACHE 處理，不會重算。
    """
    host, port = _split_hostport(opts["listen"], "0.0.0.0")
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    # 不要 SO_REUSEADDR：UDP 允許多個 socket 綁同一個 port，
    # 舊 process 沒死時會變成多個 listener 搶封包（每個只收到一部分）。
    for opt in (socket.SO_RCVBUF, socket.SO_SNDBUF):
        try:
            sock.setsockopt(socket.SOL_SOCKET, opt, 4 << 20)
        except OSError:
            pass
    sock.bind((host, port))
    sock.settimeout(0.5)
    hostname = socket.gethostname()
    _log(f"UDP listening on {host}:{port}；本機 {hostname} {_lan_ip()}:{port}")

    q: queue.Queue = queue.Queue(maxsize=64)

    def reply(payload: str, addr: tuple) -> None:
        try:
            sock.sendto(payload.encode("utf-8"), addr)
        except OSError as exc:
            _log(f"send {addr} failed: {exc}")

    def worker() -> None:
        while not stop.is_set():
            try:
                text, addr = q.get(timeout=0.5)
            except queue.Empty:
                continue
            try:
                out, _ = _handle_text(node, text, opts)
            except Exception as exc:  # noqa: BLE001
                out = f"ERROR {exc}"
            reply(out, addr)

    threading.Thread(target=worker, daemon=True).start()

    try:
        while not stop.is_set():
            try:
                data, addr = sock.recvfrom(65535)
            except socket.timeout:
                continue
            except OSError as exc:
                _log(f"recv error: {exc}")
                continue
            text = data.decode("utf-8", "replace").strip()
            if not text:
                continue
            if len(data) > 12000:
                reply("ERROR datagram too large (>12000 bytes)", addr)
                continue
            upper = text.upper()
            if upper == "PING":
                reply("PONG", addr)
                continue

            _, req_id = _parse_query(text)
            try:
                q.put_nowait((text, addr))
            except queue.Full:
                reply("ERROR busy", addr)
    finally:
        sock.close()


def _connect_loop(node: OrnithNavClient, opts: dict, stop: threading.Event) -> None:
    host, port = _split_hostport(opts["peer"], "192.168.0.121")
    while not stop.is_set():
        try:
            sock = socket.create_connection((host, port), timeout=10)
        except OSError as exc:
            _log(f"connect {host}:{port} failed: {exc}（2 s 後重試）")
            stop.wait(2.0)
            continue
        _log(f"connected {host}:{port}")
        sock.settimeout(1.0)
        buf = b""
        try:
            while not stop.is_set():
                try:
                    data = sock.recv(65536)
                except socket.timeout:
                    continue
                if not data:
                    break
                buf += data
                while b"\n" in buf:
                    raw, buf = buf.split(b"\n", 1)
                    text = raw.decode("utf-8", "replace").strip()
                    if not text:
                        continue
                    if text.upper() == "PING":
                        sock.sendall(b"PONG\n")
                        continue
                    sock.sendall(_handle_line(node, text, opts).encode("utf-8") + b"\n")
        except OSError as exc:
            _log(f"link error: {exc}")
        finally:
            try:
                sock.close()
            except OSError:
                pass
        if not stop.is_set():
            _log("disconnected（2 s 後重連）")
            stop.wait(2.0)


def _install_signals(stop: threading.Event) -> None:
    """rclpy 會接管 SIGTERM；這裡覆寫成只設 stop，讓 recv 迴圈能乾淨結束。"""

    def _stop(signum, frame) -> None:  # noqa: ARG001
        stop.set()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            signal.signal(sig, _stop)
        except (ValueError, OSError):
            pass


def main(args=None) -> None:
    argv = sys.argv[1:]
    if "--ros-args" in argv:
        argv = argv[: argv.index("--ros-args")]
    opts = _parse_args(argv)

    rclpy.init(args=args)
    node = OrnithNavClient()
    stop = threading.Event()
    _install_signals(stop)
    spin_thread = threading.Thread(target=_spin, args=(node, stop), daemon=True)
    spin_thread.start()

    try:
        if opts["udp"] and opts["mode"] != "listen":
            raise SystemExit("UDP 目前只支援 --listen（對方送 datagram 過來）")
        if opts["udp"]:
            _serve_udp(node, opts, stop)
        elif opts["mode"] == "listen":
            _serve(node, opts, stop)
        else:
            _connect_loop(node, opts, stop)
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        spin_thread.join(timeout=2.0)
        node.destroy_node()
        try:
            if rclpy.ok():
                rclpy.shutdown()
        except Exception:  # noqa: BLE001
            pass


if __name__ == "__main__":
    main()
