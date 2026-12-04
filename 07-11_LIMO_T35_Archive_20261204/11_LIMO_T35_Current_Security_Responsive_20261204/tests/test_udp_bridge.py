import socket
import socketserver
import threading
import unittest

from start import request_udp_stops


class UdpBridgeTests(unittest.TestCase):
    def setUp(self):
        self.sent = []
        self.reply = b''

        class Bridge(socketserver.BaseRequestHandler):
            def handle(request):
                data, udp_socket = request.request
                self.sent.append(data)
                if self.reply is not None:
                    udp_socket.sendto(self.reply, request.client_address)

        try:
            self.bridge = socketserver.UDPServer(('127.0.0.1', 0), Bridge)
        except PermissionError as error:
            self.skipTest(f'local UDP listener blocked: {error}')
        self.addCleanup(self.bridge.server_close)
        threading.Thread(target=self.bridge.serve_forever, kwargs={'poll_interval': .02}, daemon=True).start()
        self.addCleanup(self.bridge.shutdown)

    def test_utf8_request_and_csv_reply(self):
        text = '我要先去藥局，再去護理站 A'
        self.reply = '藥局,護理站 a\n'.encode('utf-8')
        self.assertEqual(request_udp_stops(text, self.bridge.server_address), ['藥局', '護理站 a'])
        self.assertEqual(self.sent, [text.encode('utf-8')])

    def test_array_reply_preserves_order(self):
        self.reply = '["2f-duty-room", "藥局", "2f-duty-room"]'.encode('utf-8')
        self.assertEqual(request_udp_stops('test', self.bridge.server_address),
                         ['2f-duty-room', '藥局', '2f-duty-room'])

    def test_rejects_invalid_responses(self):
        for reply in (b'', b'[123]', b'["place"', b'\xff', b'a' * 4097):
            with self.subTest(reply=reply[:12]):
                self.reply = reply
                with self.assertRaises(ValueError):
                    request_udp_stops('test', self.bridge.server_address)

    def test_timeout_without_automatic_retry(self):
        self.reply = None
        with self.assertRaises(socket.timeout):
            request_udp_stops('test', self.bridge.server_address, timeout=.1)
        self.assertEqual(self.sent, [b'test'])
