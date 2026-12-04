from concurrent.futures import ThreadPoolExecutor
import json
import threading
import time
import unittest
from urllib.request import Request, urlopen
from uuid import uuid4

from ros_planner import RosPlanner
from start import AndroidAuto, create_server

try:
    import rclpy
    from rclpy.context import Context
    from rclpy.executors import SingleThreadedExecutor
    from rclpy.signals import SignalHandlerOptions
    from std_msgs.msg import String
except ImportError:
    rclpy = None


@unittest.skipIf(rclpy is None, 'source the ROS 2 environment first')
class RosPlannerTests(unittest.TestCase):
    def setUp(self):
        prefix = '/limo_test_' + uuid4().hex
        self.planner = RosPlanner(prefix + '/request', prefix + '/reply', timeout=4)
        self.addCleanup(self.planner.close)
        self.context = Context()
        rclpy.init(args=[], context=self.context, signal_handler_options=SignalHandlerOptions.NO)
        self.addCleanup(self.context.try_shutdown)
        self.node = rclpy.create_node('limo_test_peer', context=self.context)
        self.addCleanup(self.node.destroy_node)
        self.publisher = self.node.create_publisher(String, prefix + '/reply', 10)
        self.requests = []
        self.respond = self.echo
        self.node.create_subscription(String, prefix + '/request', self.on_request, 10)
        self.executor = SingleThreadedExecutor(context=self.context)
        self.executor.add_node(self.node)
        self.worker = threading.Thread(target=self.executor.spin, daemon=True)
        self.worker.start()
        self.addCleanup(self.worker.join)
        self.addCleanup(self.executor.shutdown)
        deadline = time.monotonic() + 4
        while time.monotonic() < deadline:
            if self.planner.publisher.get_subscription_count() and self.publisher.get_subscription_count():
                return
            time.sleep(.05)
        self.fail('ROS 2 test topics did not discover each other')

    def on_request(self, message):
        payload = json.loads(message.data)
        self.requests.append(payload)
        self.respond(payload)

    def reply(self, request_id, stops):
        self.publisher.publish(String(data=json.dumps({'request_id': request_id, 'stops': stops})))

    def echo(self, payload):
        self.reply(payload['request_id'], ['藥局', '護理站 A'])

    def test_local_http_request_round_trips_through_ros_topics(self):
        server = create_server(0, AndroidAuto(None), self.planner.request)
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever, kwargs={'poll_interval': .02}, daemon=True).start()
        self.addCleanup(server.shutdown)
        origin = f'http://127.0.0.1:{server.server_port}'
        text = '我要先去藥局，再去護理站 A'
        request = Request(origin + '/api/navigation/plan', json.dumps({'text': text}).encode(),
                          headers={'Origin': origin, 'Content-Type': 'application/json'})
        with urlopen(request, timeout=6) as response:
            result = json.load(response)
            self.assertEqual(result['stops'], ['藥局', '護理站 A'])
            self.assertTrue(result['request_id'])
            self.assertGreater(result['ros_round_trip_ms'], 0)
            self.assertFalse(result['cached'])
        self.assertEqual(self.requests[0]['text'], text)

    def test_reply_ids_keep_out_of_order_requests_separate(self):
        def reverse(payload):
            if len(self.requests) == 2:
                for item in reversed(self.requests):
                    self.reply(item['request_id'], [item['text']])

        self.respond = reverse
        with ThreadPoolExecutor(max_workers=2) as workers:
            first = workers.submit(self.planner.request, '藥局')
            second = workers.submit(self.planner.request, '護理站 A')
            self.assertEqual(first.result(timeout=5)['stops'], ['藥局'])
            self.assertEqual(second.result(timeout=5)['stops'], ['護理站 A'])

    def test_wrong_request_id_does_not_complete_a_request(self):
        self.planner.timeout = .2
        self.respond = lambda _: self.reply('stale-id', ['藥局'])
        with self.assertRaises(TimeoutError):
            self.planner.request('護理站 A')
        self.assertEqual(self.planner.pending, {})

    def test_ornith_reuses_server_id_without_another_ros_publish(self):
        self.planner.protocol = 'ornith'

        def ornith_reply(message):
            self.requests.append(message.data)
            payload = {'input': message.data, 'request_id': f'remote-{len(self.requests)}',
                       'success': True, 'places': ['藥局', '護理站 a']}
            self.publisher.publish(String(data=json.dumps(payload)))

        # Use a separate test topic for the plain-text protocol.
        topic = self.planner.publisher.topic_name
        for subscription in self.node.subscriptions:
            if subscription.topic_name == topic:
                self.node.destroy_subscription(subscription)
                break
        self.node.create_subscription(String, topic, ornith_reply, 10)
        text = '先去藥局再去護理站 A'
        first = self.planner.request(text)
        cached = self.planner.request(text)
        self.assertEqual(first['request_id'], 'remote-1')
        self.assertEqual(cached, {**first, 'cached': True})
        self.assertEqual(self.requests, [text])
        fresh = self.planner.request(text, reuse=False)
        self.assertEqual(fresh['request_id'], 'remote-2')
        self.assertFalse(fresh['cached'])
