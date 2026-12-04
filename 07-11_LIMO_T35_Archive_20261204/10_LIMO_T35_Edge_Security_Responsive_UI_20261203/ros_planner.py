"""ROS 2 transport for the web planner's request/reply topics."""
from collections import OrderedDict
from concurrent.futures import Future, TimeoutError as FutureTimeout
import json
import threading
import time
from uuid import uuid4

REQUEST_TOPIC = '/ornith/nav/request'
REPLY_TOPIC = '/ornith/nav/response'
CACHE_SIZE = 32
MAX_REPLY_LENGTH = 16384
MAX_REQUEST_ID_LENGTH = 128
MAX_STOPS = 64
MAX_STOP_LENGTH = 100


class RosPlanner:
    def __init__(self, request_topic, reply_topic, timeout=10, protocol='correlated'):
        import rclpy
        from rclpy.context import Context
        from rclpy.executors import SingleThreadedExecutor
        from rclpy.signals import SignalHandlerOptions
        from std_msgs.msg import String

        self.pending = {}
        self.cache = OrderedDict()
        self.lock = threading.Lock()
        self.closed = False
        self.timeout = timeout
        self.protocol = protocol
        self.reply_topic = reply_topic
        self.message_type = String
        self.context = Context()
        rclpy.init(args=[], context=self.context, signal_handler_options=SignalHandlerOptions.NO)
        try:
            self.node = rclpy.create_node('limo_text_planner', context=self.context)
            self.publisher = self.node.create_publisher(String, request_topic, 10)
            self.subscription = self.node.create_subscription(String, reply_topic, self.on_reply, 10)
            self.executor = SingleThreadedExecutor(context=self.context)
            self.executor.add_node(self.node)
        except Exception:
            if hasattr(self, 'node'):
                self.node.destroy_node()
            self.context.try_shutdown()
            raise
        self.worker = threading.Thread(target=self.executor.spin, daemon=True)
        self.worker.start()

    def on_reply(self, message):
        received_at = time.monotonic()
        if len(message.data) > MAX_REPLY_LENGTH:
            return
        try:
            reply = json.loads(message.data)
        except (ValueError, RecursionError):
            return
        if not isinstance(reply, dict) or not isinstance(reply.get('request_id'), str):
            return
        request_id = reply['request_id']
        if not 0 < len(request_id.strip()) <= MAX_REQUEST_ID_LENGTH:
            return
        ornith = self.protocol == 'ornith'
        key = reply.get('input') if ornith else request_id
        if not isinstance(key, str):
            return
        with self.lock:
            pending = self.pending.pop(key, None)
            if pending is None:
                return
            future, text, sent_at = pending
            stops = reply.get('places' if ornith else 'stops')
            if ornith and (reply.get('success') is not True or reply.get('truncated')):
                future.set_exception(ValueError('對方未完成文字規劃，請再試一次。'))
                return
            if not isinstance(stops, list) or not 0 < len(stops) <= MAX_STOPS or not all(
                    isinstance(stop, str) and 0 < len(stop.strip()) <= MAX_STOP_LENGTH for stop in stops):
                future.set_exception(ValueError('ROS 2 回覆沒有有效的地點順序。'))
                return
            result = {
                'stops': [stop.strip() for stop in stops],
                'request_id': request_id,
                'ros_round_trip_ms': round((received_at - sent_at) * 1000, 1),
                'cached': False,
            }
            self.cache[text] = result
            self.cache.move_to_end(text)
            if len(self.cache) > CACHE_SIZE:
                self.cache.popitem(last=False)
            future.set_result(result)

    def request(self, text, reuse=True):
        deadline = time.monotonic() + self.timeout
        discovery_deadline = min(deadline, time.monotonic() + 2)
        ornith = self.protocol == 'ornith'
        key = text if ornith else uuid4().hex
        data = text if ornith else json.dumps({'request_id': key, 'text': text}, ensure_ascii=False)
        message = self.message_type(data=data)
        future = Future()

        while True:
            with self.lock:
                if self.closed:
                    raise ConnectionError('ROS 2 規劃服務已停止')
                if reuse and text in self.cache:
                    self.cache.move_to_end(text)
                    return {**self.cache[text], 'cached': True}
                if ornith and self.pending:
                    raise ConnectionError('上一筆文字規劃正在等候回覆，請稍後再送出。')
                if self.publisher.get_subscription_count() and self.node.count_publishers(self.reply_topic):
                    self.pending[key] = (future, text, time.monotonic())
                    try:
                        self.publisher.publish(message)
                    except Exception as error:
                        self.pending.pop(key, None)
                        raise ConnectionError('ROS 2 無法送出規劃請求') from error
                    break
            remaining = discovery_deadline - time.monotonic()
            if remaining <= 0:
                raise ConnectionError('找不到 ROS 2 規劃請求或回覆 topic 的對端。')
            time.sleep(min(remaining, .05))

        try:
            return future.result(timeout=max(0, deadline - time.monotonic()))
        except FutureTimeout:
            raise TimeoutError('ROS 2 規劃回覆逾時') from None
        finally:
            with self.lock:
                if self.pending.get(key, (None,))[0] is future:
                    self.pending.pop(key)

    def close(self):
        with self.lock:
            if self.closed:
                return
            self.closed = True
            for future, _, _ in self.pending.values():
                future.set_exception(ConnectionError('ROS 2 規劃服務已停止'))
            self.pending.clear()
        self.executor.shutdown()
        self.worker.join()
        self.node.destroy_node()
        self.context.try_shutdown()
