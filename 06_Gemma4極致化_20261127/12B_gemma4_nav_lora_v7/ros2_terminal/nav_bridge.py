"""TCP ↔ ROS 2 橋接：讓外部接收端（例如 192.168.0.121）直接送文字、收地點。

通訊協定：UTF-8、以 ``\\n`` 分隔一行一筆。
  請求  純文字，或 JSON {"query": "...", "request_id": "..."}
  回應  純文字 ``places_text``（無地點 = （無）），或 --json 完整結果
  特殊  PING → PONG（測連線）

用法：
  # 我們主動連到對方（預設 192.168.0.121:9000）
  ros2 run ornith_nav_ros2 nav_bridge --connect 192.168.0.121:9000

  # 對方連到我們（Jetson 192.168.0.146:9000）
  ros2 run ornith_nav_ros2 nav_bridge --listen 0.0.0.0:9000

  # JSON 模式（長文含換行時用；JSON 會把換行轉義，不會被切斷）
  ros2 run ornith_nav_ros2 nav_bridge --listen 0.0.0.0:9000 --json

多行長文請務必用 --json + {"query": "..."}，行模式只適合單行輸入。
"""

from __future__ import annotations

import json
import socket
import sys
import threading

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


def _handle_line(node: OrnithNavClient, text: str, opts: dict) -> str:
    req_id = None
    query = text
    if text.startswith("{"):
        try:
            obj = json.loads(text)
            query = str(obj.get("query", "")).strip()
            req_id = obj.get("request_id")
        except json.JSONDecodeError:
            pass
    if not query:
        return "ERROR empty query"
    res = node.ask(query, timeout_s=opts["timeout"])
    if res is not None and req_id:
        res["request_id"] = str(req_id)
    if res is not None and not opts["quiet"]:
        _log(
            f"{query[:28]!r} -> {res.get('places_text') or res.get('error', '')} "
            f"({res.get('latency_ms', 0):.0f} ms)"
        )
    return _format(res, opts["json"])


def _serve(node: OrnithNavClient, opts: dict, stop: threading.Event) -> None:
    host, port = _split_hostport(opts["listen"], "0.0.0.0")
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((host, port))
    srv.listen(8)
    srv.settimeout(0.5)
    _log(f"listening on {host}:{port}（等待接收端連入）")

    ask_lock = threading.Lock()

    def handle(conn: socket.socket, addr: tuple) -> None:
        _log(f"connect {addr[0]}:{addr[1]}")
        conn.settimeout(1.0)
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


def main(args=None) -> None:
    argv = sys.argv[1:]
    if "--ros-args" in argv:
        argv = argv[: argv.index("--ros-args")]
    opts = _parse_args(argv)

    rclpy.init(args=args)
    node = OrnithNavClient()
    stop = threading.Event()
    spin_thread = threading.Thread(target=_spin, args=(node, stop), daemon=True)
    spin_thread.start()

    try:
        if opts["mode"] == "listen":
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
