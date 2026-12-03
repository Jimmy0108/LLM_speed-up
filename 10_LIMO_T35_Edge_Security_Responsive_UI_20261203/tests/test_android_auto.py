import functools
from http.client import HTTPConnection
import io
from ipaddress import IPv4Interface
import json
import os
from pathlib import Path
import shutil
import socketserver
import subprocess
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
import unittest
from unittest.mock import patch

from start import AndroidAuto, LocalHandler, SITE, create_server, find_dhu, request_udp_stops

API = '/api/android-auto'
HOST = '127.0.0.1:8765'
ORIGIN = f'http://{HOST}'


class MemoryHandler(LocalHandler):
    def setup(self):
        self.rfile, self.wfile = self.request

    def finish(self):
        pass

    def log_message(self, *args):
        pass


def request(receiver, method, path=API, host=HOST, origin=ORIGIN):
    server = type('LocalServer', (), {'android_auto': receiver, 'server_port': 8765})
    headers = f'{method} {path} HTTP/1.0\r\nHost: {host}\r\n'
    if origin:
        headers += f'Origin: {origin}\r\n'
    response = io.BytesIO()
    request_data = io.BytesIO((headers + '\r\n').encode('ascii'))
    MemoryHandler((request_data, response), ('127.0.0.1', 1025), server, directory=str(SITE))
    headers, data = response.getvalue().split(b'\r\n\r\n', 1)
    status = int(headers.split()[1])
    return status, json.loads(data) if b'application/json' in headers else data


class ReceiverTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix='limo-test-')
        self.addCleanup(directory.cleanup)
        self.sdk = Path(directory.name)
        self.dhu = self.sdk / 'extras/google/auto/desktop-head-unit'
        self.dhu.parent.mkdir(parents=True)
        self.dhu.write_text(
            '#!/usr/bin/env python3\n'
            'import sys\n'
            'from pathlib import Path\n'
            'assert sys.argv[1:] == ["--usb"]\n'
            'assert sys.stdin.readline() == "quit\\n"\n'
            'Path("stopped").touch()\n',
            encoding='utf-8',
        )
        self.dhu.chmod(0o700)
        self.receiver = AndroidAuto(self.dhu)
        self.addCleanup(self.receiver.close)

    def test_sdk_lookup(self):
        self.assertEqual(find_dhu(self.dhu), self.dhu)
        with patch.dict(os.environ, {'ANDROID_HOME': str(self.sdk)}):
            self.assertEqual(find_dhu(None), self.dhu)

    def test_local_api(self):
        missing = AndroidAuto(None)
        self.assertEqual(request(missing, 'GET')[1]['installed'], False)
        self.assertEqual(request(missing, 'POST', API + '/start')[1]['error'], 'missing')
        self.assertEqual(request(missing, 'GET', host='example.invalid')[0], 403)
        self.assertEqual(request(missing, 'POST', API + '/start', origin=None)[0], 403)
        self.assertEqual(request(missing, 'POST', API + '/stop', origin='https://example.invalid')[0], 403)

    def test_lan_allows_simulation_and_plan_but_keeps_device_apis_local(self):
        lan = IPv4Interface('127.0.0.2/8')
        with create_server(0, self.receiver, lambda text, reuse: {'stops': [text]}, lan=lan) as server:
            self.assertFalse(server.verify_request(None, ('192.0.2.1', 1234)))
            worker = threading.Thread(target=server.serve_forever)
            worker.start()
            connection = HTTPConnection(str(lan.ip), server.server_port)
            origin = f'http://{lan.ip}:{server.server_port}'

            def send(method, path, headers=None, body=None):
                connection.request(method, path, body=body, headers=headers or {})
                response = connection.getresponse()
                return response.status, response.read()

            try:
                self.assertEqual(send('GET', '/')[0], 200)
                self.assertEqual(send('HEAD', '/', {'Host': 'other.invalid'})[0], 403)
                self.assertEqual(send('POST', API + '/start', {'Origin': origin})[0], 403)
                self.assertEqual(send('POST', '/api/speech/warmup', {'Origin': origin})[0], 403)
                plan = '/api/navigation/plan'
                payload = json.dumps({'text': '藥局', 'reuse': False})
                headers = {'Content-Type': 'application/json', 'Origin': origin}
                self.assertEqual(send('POST', plan, {**headers, 'Origin': 'http://other.invalid'}, payload)[0], 403)
                # A client on the LAN listener cannot pass the local device check by using a loopback Host.
                self.assertEqual(send('GET', API, {'Host': f'127.0.0.1:{server.server_port}'})[0], 403)
                status, data = send('POST', plan, headers, payload)
                self.assertEqual((status, json.loads(data)), (200, {'stops': ['藥局']}))
                with patch.dict('start.LAN_RATE_LIMITS', {'plan': 1}):
                    self.assertEqual(send('POST', plan, headers, payload)[0], 429)
                self.assertEqual(send('GET', '/api/speech')[0], 403)
                self.assertEqual(send('GET', '/assets/')[0], 404)
                nested = '[' * 1500 + ']' * 1500
                self.assertEqual(send('POST', plan, headers, nested)[0], 400)
            finally:
                connection.close()
                server.shutdown()
                worker.join()

    def test_desktop_required(self):
        with patch.dict(os.environ, {'DISPLAY': '', 'WAYLAND_DISPLAY': ''}):
            self.assertEqual(request(self.receiver, 'POST', API + '/start')[1]['error'], 'no_display')

    def test_parallel_start_stop_and_restart(self):
        with patch.dict(os.environ, {'DISPLAY': ':99'}):
            with ThreadPoolExecutor(4) as workers:
                results = list(workers.map(lambda _: request(self.receiver, 'POST', API + '/start'), range(4)))
            self.assertTrue(all(code == 200 and state['running'] for code, state in results))
            process = self.receiver.process
            self.assertTrue(request(self.receiver, 'POST', API + '/start')[1]['running'])
            self.assertIs(self.receiver.process, process)
            self.assertFalse(request(self.receiver, 'POST', API + '/stop')[1]['running'])
            self.assertEqual(process.returncode, 0)
            self.assertTrue(self.dhu.with_name('stopped').is_file())
            self.assertTrue(request(self.receiver, 'POST', API + '/start')[1]['running'])
            self.assertIsNot(process, self.receiver.process)
            self.receiver.close()
            self.assertFalse(request(self.receiver, 'GET')[1]['running'])

    def test_unexpected_exit_reports_code(self):
        self.dhu.write_text('#!/bin/sh\nexit 7\n', encoding='utf-8')
        with patch.dict(os.environ, {'DISPLAY': ':99'}):
            request(self.receiver, 'POST', API + '/start')
            self.receiver.process.wait(timeout=3)
            self.assertEqual(request(self.receiver, 'GET')[1]['exit_code'], 7)

    def test_close_after_receiver_exits(self):
        self.dhu.write_text('#!/bin/sh\nexit 7\n', encoding='utf-8')
        with patch.dict(os.environ, {'DISPLAY': ':99'}):
            request(self.receiver, 'POST', API + '/start')
            self.receiver.process.wait(timeout=3)
            self.receiver.close()
            self.assertIsNone(self.receiver.process)

    @unittest.skipUnless(shutil.which('google-chrome') or shutil.which('chromium'), 'Chrome/Chromium is required')
    def test_browser_layout_and_workflow(self):
        udp_messages = []

        class TestBridge(socketserver.BaseRequestHandler):
            def handle(self):
                data, reply_socket = self.request
                udp_messages.append(data.decode('utf-8'))
                reply_socket.sendto('藥局,護理站 a'.encode('utf-8'), self.client_address)

        try:
            bridge = socketserver.UDPServer(('127.0.0.1', 0), TestBridge)
        except PermissionError as error:
            self.skipTest(f'local UDP listener blocked: {error}')
        self.addCleanup(bridge.server_close)
        try:
            server = create_server(0, self.receiver, lambda text, reuse: {
                'stops': request_udp_stops(text, bridge.server_address),
            }, 'UDP bridge')
        except PermissionError as error:
            self.skipTest(f'local TCP listener blocked: {error}')
        self.addCleanup(server.server_close)
        threading.Thread(target=bridge.serve_forever, daemon=True).start()
        self.addCleanup(bridge.shutdown)
        fixture = Path(__file__).with_name('browser_smoke.html').read_bytes()
        class SmokeHandler(LocalHandler):
            def do_GET(self):
                if self.path != '/__smoke__':
                    return super().do_GET()
                self.send_response(200)
                self.send_header('Content-Type', 'text/html; charset=utf-8')
                self.send_header('Content-Length', str(len(fixture)))
                self.end_headers()
                self.wfile.write(fixture)

        server.RequestHandlerClass = functools.partial(SmokeHandler, directory=str(SITE))
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        self.addCleanup(server.shutdown)
        browser = shutil.which('google-chrome') or shutil.which('chromium')
        with patch.dict(os.environ, {'DISPLAY': ':99'}):
            response = subprocess.run(
                [browser, '--headless', '--disable-gpu', '--no-first-run', '--window-size=1440,900',
                 f'--user-data-dir={self.sdk / "chrome"}', '--dump-dom',
                 '--virtual-time-budget=65000',
                 f'http://127.0.0.1:{server.server_port}/__smoke__'],
                capture_output=True, text=True, timeout=40,
            )
        self.assertEqual(response.returncode, 0, response.stderr)
        self.assertIn('data-result="passed"', response.stdout, response.stdout + response.stderr)
        self.assertEqual(udp_messages, ['我要先去藥局，再去護理站 A'] * 3)


if __name__ == '__main__':
    unittest.main()
