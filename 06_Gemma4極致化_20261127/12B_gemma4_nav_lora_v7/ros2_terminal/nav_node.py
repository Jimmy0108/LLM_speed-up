"""ROS 2 Jazzy node: Gemma 4 12B nav-LoRA v7 導航地點抽取。

訂閱:
  /ornith/nav/request   std_msgs/String
      可為純文字，或 JSON: {"query": "...", "request_id": "..."}

發布:
  /ornith/nav/response  std_msgs/String (JSON)
      {request_id, success, input, lang, places, places_text, raw,
       ttft_ms, latency_ms, queue_ms, prefill_ms, decode_ms,
       cache_n, prompt_n, prompt_tps, decode_tps, predicted_n,
       draft_n, draft_accepted, accept_rate, error?}

  /ornith/nav/chunk     std_msgs/String (JSON)  ← 串流，每個 token 一則
      {request_id, seq, tok, t_ms}
      第一則的 t_ms 就是 TTFT；最後一則之後才會收到 response。

為什麼走 /completion 而不是 /v1/chat/completions：
  這個 LoRA 是 raw completion 模型，沒有 chat template。chat 端點會退化成
  一般助手（實測回「幫你改寫句子」），0 shot EM = 0。必須用 /completion
  並自行注入「lite rules + 6 shots」前綴。

為什麼 cache_prompt=True：
  前綴（規則 + shots）每次一模一樣，佔 ~167/191 token。開啟後只 prefill
  新的查詢 token：prefill 1116 → 175 ms，E2E 1612 → 778 ms，EM 不變。

為什麼 stream=True：
  要量 TTFT（首字延遲）。非串流只能量到整段 E2E。

為什麼要處理思考通道：
  長 prompt 會讓 Gemma 4 先吐 `<|channel>thought\n<channel|>`，而 stop="\n"
  會停在思考通道的換行，整題變成 `<|channel>thought` 或空答案。
  解法是把「已關閉的思考通道」接在 prompt 尾端（answer_prefix=gemma），
  模型直接從答案第一個字開始；ThinkFilter 再把任何殘留的通道標記過濾掉，
  串流 topic 也不會漏出去。
"""

from __future__ import annotations

import http.client
import json
import threading
import time
import uuid
from urllib.parse import urlparse

import rclpy
from rclpy.executors import MultiThreadedExecutor
from rclpy.node import Node
from std_msgs.msg import String

from ornith_nav_ros2.prompts import (
    ThinkFilter,
    build_system_prompt,
    clean_answer,
    parse_places,
)


class OrnithNavNode(Node):
    def __init__(self) -> None:
        super().__init__("ornith_nav_node")

        self.declare_parameter("server_url", "http://127.0.0.1:8080")
        self.declare_parameter("max_tokens", 192)
        self.declare_parameter("timeout_s", 120.0)
        self.declare_parameter("shots", 6)
        self.declare_parameter("rules_mode", "lite")
        self.declare_parameter("cache_prompt", True)
        # "gemma" = 直接把關閉的思考通道接在 prompt 尾端；"" / "none" = 不接
        self.declare_parameter("answer_prefix", "gemma")
        self.declare_parameter("request_topic", "/ornith/nav/request")
        self.declare_parameter("response_topic", "/ornith/nav/response")
        self.declare_parameter("chunk_topic", "/ornith/nav/chunk")

        self.server_url = str(self.get_parameter("server_url").value)
        self.max_tokens = int(self.get_parameter("max_tokens").value)
        self.timeout_s = float(self.get_parameter("timeout_s").value)
        self.shots = int(self.get_parameter("shots").value)
        self.rules_mode = str(self.get_parameter("rules_mode").value)
        self.cache_prompt = bool(self.get_parameter("cache_prompt").value)
        self.answer_prefix = str(self.get_parameter("answer_prefix").value)

        self._lock = threading.Lock()
        self._http_lock = threading.Lock()
        self._http: http.client.HTTPConnection | None = None

        req_topic = str(self.get_parameter("request_topic").value)
        res_topic = str(self.get_parameter("response_topic").value)
        chunk_topic = str(self.get_parameter("chunk_topic").value)
        self._pub = self.create_publisher(String, res_topic, 10)
        self._chunk_pub = self.create_publisher(String, chunk_topic, 50)
        self.create_subscription(String, req_topic, self._on_request, 10)

        self.get_logger().info(
            f"nav node ready: {req_topic} -> {res_topic}, server={self.server_url}, "
            f"shots={self.shots}, rules={self.rules_mode}, cache={self.cache_prompt}"
        )

    # ---- HTTP ---------------------------------------------------------
    def _post_stream(self, payload: dict, req_id: str = "") -> tuple[dict, float]:
        """回傳 (完整回應, TTFT 秒)。TTFT = 從送出到第一個非空 token。
        若 req_id 非空，每個 token 會即時發到 chunk_topic。"""
        url = urlparse(self.server_url)
        host = url.hostname or "127.0.0.1"
        port = url.port or 80
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers = {"Content-Type": "application/json"}

        with self._http_lock:
            last_exc: Exception | None = None
            for attempt in range(2):
                try:
                    if self._http is None:
                        self._http = http.client.HTTPConnection(host, port, timeout=self.timeout_s)
                    self._http.request("POST", "/completion", body=body, headers=headers)
                    resp = self._http.getresponse()
                    if resp.status != 200:
                        data = resp.read()
                        raise RuntimeError(
                            f"HTTP {resp.status}: {data[:300].decode('utf-8', 'replace')}"
                        )

                    t0 = time.perf_counter()
                    ttft: float | None = None
                    pieces: list[str] = []
                    final: dict = {}
                    seq = 0
                    filt = ThinkFilter()

                    def emit(text: str) -> None:
                        nonlocal ttft, seq
                        if not text:
                            return
                        if ttft is None:
                            ttft = time.perf_counter() - t0
                        pieces.append(text)
                        seq += 1
                        if req_id:
                            self._chunk_pub.publish(String(data=json.dumps({
                                "request_id": req_id,
                                "seq": seq,
                                "tok": text,
                                "t_ms": round((time.perf_counter() - t0) * 1000.0, 1),
                            }, ensure_ascii=False)))

                    while True:
                        raw_line = resp.readline()
                        if not raw_line:
                            break
                        line = raw_line.decode("utf-8", "replace").strip()
                        if not line.startswith("data:"):
                            continue
                        try:
                            chunk = json.loads(line[5:].strip())
                        except json.JSONDecodeError:
                            continue
                        emit(filt.feed(chunk.get("content") or ""))
                        if chunk.get("timings"):
                            final = chunk
                    emit(filt.flush())
                    if not final:
                        if not pieces:
                            raise RuntimeError("stream ended without timings or content")
                        # 連線被切斷但已有部分輸出：回傳部分結果
                        return (
                            {"content": "".join(pieces), "timings": {}, "truncated": True},
                            (ttft if ttft is not None else 0.0),
                        )
                    if req_id:
                        self._chunk_pub.publish(String(data=json.dumps({
                            "request_id": req_id,
                            "seq": seq,
                            "tok": "",
                            "t_ms": round((time.perf_counter() - t0) * 1000.0, 1),
                            "final": True,
                        })))
                    out = dict(final)
                    out["content"] = "".join(pieces)
                    return out, (ttft if ttft is not None else 0.0)
                except Exception as exc:  # noqa: BLE001
                    last_exc = exc
                    try:
                        if self._http is not None:
                            self._http.close()
                    except Exception:  # noqa: BLE001
                        pass
                    self._http = None
            assert last_exc is not None
            raise last_exc

    # ---- extraction ---------------------------------------------------
    def _resolve_prefix(self) -> str:
        v = self.answer_prefix
        if v in ("", "none", "off", "false"):
            return ""
        if v == "gemma":
            return "<|channel>thought\n<channel|>"
        return v

    def _extract(self, query: str, req_id: str = "") -> dict:
        system, lang = build_system_prompt(
            query, shots=self.shots, rules_mode=self.rules_mode
        )
        # 與 eval_jetson.build_raw_prompt 一致的 raw 組裝；尾端接關閉的思考通道
        prompt = f"{system}\n\n{query}\n" if system else f"{query}\n"
        prompt += self._resolve_prefix()

        payload = {
            "prompt": prompt,
            "n_predict": self.max_tokens,
            "temperature": 0.0,
            "top_k": 1,
            "stop": ["\n"],
            "cache_prompt": self.cache_prompt,
            "stream": True,
        }

        t0 = time.perf_counter()
        resp, ttft_s = self._post_stream(payload, req_id=req_id)
        latency_ms = (time.perf_counter() - t0) * 1000.0

        content = clean_answer(resp.get("content") or "")
        places = parse_places(content)
        timings = resp.get("timings") or {}

        prompt_n = int(timings.get("prompt_n", 0))
        cache_n = int(timings.get("cache_n", 0))
        prompt_ms = float(timings.get("prompt_ms", 0.0))
        # llama.cpp: prompt_n 是「這次新算」的 token 數（不含 cache_n）
        new_tok = prompt_n
        prompt_tps = (new_tok / (prompt_ms / 1000.0)) if prompt_ms > 0 else 0.0

        draft_n = int(timings.get("draft_n", 0))
        draft_acc = int(timings.get("draft_n_accepted", 0))

        return {
            "success": True,
            "empty": not bool(content),
            "truncated": bool(resp.get("truncated", False)),
            "input": query,
            "lang": lang,
            "places": places,
            "places_text": ",".join(places),
            "raw": content,
            "ttft_ms": round(ttft_s * 1000.0, 1),
            "latency_ms": round(latency_ms, 1),
            "prefill_ms": round(prompt_ms, 1),
            "decode_ms": round(float(timings.get("predicted_ms", 0.0)), 1),
            "cache_n": cache_n,
            "prompt_n": prompt_n,
            "prompt_tps": round(prompt_tps, 1),
            "decode_tps": round(float(timings.get("predicted_per_second", 0.0)), 2),
            "predicted_n": int(timings.get("predicted_n", 0)),
            "draft_n": draft_n,
            "draft_accepted": draft_acc,
            "accept_rate": round(draft_acc / draft_n, 3) if draft_n else None,
        }

    # ---- callbacks ----------------------------------------------------
    @staticmethod
    def _parse_request(data: str) -> tuple[str, str | None]:
        text = (data or "").strip()
        if text.startswith("{"):
            try:
                obj = json.loads(text)
                return str(obj.get("query", "")).strip(), obj.get("request_id")
            except Exception:  # noqa: BLE001
                pass
        return text, None

    def _on_request(self, msg: String) -> None:
        query, provided_id = self._parse_request(msg.data)
        if not query:
            return
        req_id = str(provided_id) if provided_id else uuid.uuid4().hex[:8]
        t_cb = time.perf_counter()

        try:
            with self._lock:
                queue_ms = (time.perf_counter() - t_cb) * 1000.0
                result = self._extract(query, req_id=req_id)
            result["request_id"] = req_id
            result["queue_ms"] = round(queue_ms, 1)
        except Exception as exc:  # noqa: BLE001
            result = {
                "request_id": req_id,
                "success": False,
                "input": query,
                "error": str(exc),
                "latency_ms": round((time.perf_counter() - t_cb) * 1000.0, 1),
            }

        self._pub.publish(String(data=json.dumps(result, ensure_ascii=False)))
        self.get_logger().info(
            f"[{req_id}] {result.get('places_text', result.get('error', ''))} "
            f"(E2E {result.get('latency_ms', 0):.0f} ms, "
            f"TTFT {result.get('ttft_ms', 0):.0f} ms, "
            f"cache_n={result.get('cache_n', 0)})"
        )


def main(args=None) -> None:
    rclpy.init(args=args)
    node = OrnithNavNode()
    executor = MultiThreadedExecutor(num_threads=2)
    executor.add_node(node)
    try:
        executor.spin()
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