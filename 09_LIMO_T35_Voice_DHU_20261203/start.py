#!/usr/bin/env python3
"""LIMO cockpit local launcher. Python standard library only; binds loopback."""
import argparse
import base64
import binascii
import errno
import functools
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import shutil
import signal
import socket
import subprocess
import sys
import threading
import webbrowser

from ros_planner import REQUEST_TOPIC, REPLY_TOPIC, RosPlanner
from speech_asr import MAX_AUDIO_BODY, SpeechBusy, SpeechRecognizer

ROOT = Path(__file__).resolve().parent
SITE = ROOT / 'site'
REQUIRED = ('index.html', 'style.css', 'refinement.css', 'app.js', 'android-auto.js',
            'navigation.js', 'dynamic-navigation.js', 'speech-ui.js', 'speech-capture.js',
            'speech-tasks.js', 'assets/three.module.js', 'assets/reference.webp')
UDP_BRIDGE = ('192.168.0.146', 9000)
UDP_TIMEOUT_SECONDS = 10
MAX_PLAN_BODY = 4096


def request_udp_stops(text, address, timeout=UDP_TIMEOUT_SECONDS):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
        client.settimeout(timeout)
        client.connect(address)
        client.send(text.encode('utf-8'))
        packet = client.recv(MAX_PLAN_BODY + 1)

    if len(packet) > MAX_PLAN_BODY:
        raise ValueError('UDP 回覆過長')
    reply = packet.decode('utf-8').strip('\x00 \r\n\t')
    if reply.startswith(('[', '{')):
        stops = json.loads(reply)
    else:
        stops = re.split(r'[,，\r\n]+', reply)
    if not isinstance(stops, list) or not stops or not all(
            isinstance(stop, str) and stop.strip() for stop in stops):
        raise ValueError('UDP 回覆需要包含地點名稱或代碼')
    return [stop.strip() for stop in stops]


def find_dhu(explicit):
    if explicit is not None:
        path = explicit.expanduser().resolve()
        if not path.is_file() or not os.access(path, os.X_OK):
            raise ValueError('--android-auto-dhu 需要指向可執行的 desktop-head-unit')
        return path

    sdk_dirs = [Path(os.environ[key]).expanduser()
                for key in ('ANDROID_HOME', 'ANDROID_SDK_ROOT') if os.environ.get(key)]
    sdk_dirs.append(Path.home() / 'Android' / 'Sdk')
    for sdk in sdk_dirs:
        candidate = sdk / 'extras' / 'google' / 'auto' / 'desktop-head-unit'
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return candidate.resolve()
    return None


class AndroidAuto:
    def __init__(self, executable):
        self.executable = executable
        self.process = None
        self.last_exit = None
        self.closed = False
        self.lock = threading.Lock()

    def status(self, action=None):
        with self.lock:
            if self.process is not None:
                self.last_exit = self.process.poll()
                if self.last_exit is not None:
                    self.release_process()

            error = None
            if action == 'start' and self.process is None and not self.closed:
                if self.executable is None:
                    error = 'missing'
                elif not (os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY')):
                    error = 'no_display'
                else:
                    try:
                        # Keep the receiver console open without sharing the launcher's stdin.
                        self.process = subprocess.Popen(
                            [str(self.executable), '--usb'], cwd=self.executable.parent,
                            stdin=subprocess.PIPE, bufsize=0, start_new_session=True)
                        self.last_exit = None
                    except OSError as exc:
                        print('Android Auto 啟動失敗：{}'.format(exc), file=sys.stderr, flush=True)
                        error = 'launch_failed'
            if action == 'stop':
                self.stop_process()

            return dict(installed=self.executable is not None, running=self.process is not None,
                        exit_code=self.last_exit, error=error)

    def release_process(self):
        self.process.stdin.close()
        self.process = None

    def stop_process(self):
        if self.process is not None:
            # Let DHU finish its USB session through its console when it can.
            try:
                self.process.stdin.write(b'quit\n')
            except BrokenPipeError:
                pass
            try:
                self.process.wait(timeout=1)
            except subprocess.TimeoutExpired:
                self.process.terminate()
                try:
                    self.process.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                    self.process.wait()
            self.release_process()
        self.last_exit = None

    def close(self):
        with self.lock:
            self.closed = True
            self.stop_process()


class LocalHandler(SimpleHTTPRequestHandler):
    extensions_map = dict(SimpleHTTPRequestHandler.extensions_map,
                          **{'.js': 'text/javascript', '.css': 'text/css',
                             '.webp': 'image/webp'})

    android_auto_path = '/api/android-auto'
    navigation_plan_path = '/api/navigation/plan'
    speech_path = '/api/speech'

    def valid_local_request(self, require_origin=False):
        host = self.headers.get('Host')
        allowed_hosts = (f'127.0.0.1:{self.server.server_port}',
                         f'localhost:{self.server.server_port}')
        return host in allowed_hosts and (
            not require_origin or self.headers.get('Origin') == f'http://{host}'
        )

    def send_android_auto(self, action=None):
        if not self.valid_local_request(require_origin=action is not None):
            self.send_error(403)
            return
        result = self.server.android_auto.status(action)
        self.send_json(409 if result['error'] else 200, result)

    def send_json(self, status, result):
        data = json.dumps(result).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def request_navigation_plan(self):
        if not self.valid_local_request(require_origin=True):
            self.send_error(403)
            return
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length <= MAX_PLAN_BODY or self.headers.get_content_type() != 'application/json':
                raise ValueError('invalid plan request')
            payload = json.loads(self.rfile.read(length).decode('utf-8'))
            text = payload.get('text') if isinstance(payload, dict) else None
            reuse = payload.get('reuse', True) if isinstance(payload, dict) else True
            if not isinstance(text, str) or not 0 < len(text.strip()) <= 300 or not isinstance(reuse, bool):
                raise ValueError('invalid route text')
            text.encode('utf-8')
        except ValueError:
            self.send_json(400, {'error': '請輸入 1 到 300 字的規劃文字。'})
            return

        planner = self.server.plan_stops
        if planner is None:
            self.send_json(503, {'error': 'ROS 2 規劃服務尚未啟用，請載入 ROS 2 環境後重新啟動 LIMO。'})
            return
        label = self.server.planner_label
        try:
            result = planner(text.strip(), reuse=reuse)
        except (socket.timeout, TimeoutError):
            self.send_json(504, {'error': f'{label}回覆逾時，請確認對方服務後再送出。'})
        except ConnectionError as error:
            message = str(error) if label == 'ROS 2' else '無法連到 UDP bridge，請確認網路和對方服務。'
            self.send_json(503, {'error': message})
        except OSError:
            self.send_json(502, {'error': f'無法連到 {label}，請確認網路和對方服務。'})
        except ValueError:
            self.send_json(502, {'error': f'{label}回覆格式無法辨識，需提供地點順序。'})
        else:
            self.send_json(200, result)

    def transcribe_speech(self):
        if not self.valid_local_request(require_origin=True):
            self.send_error(403)
            return
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length <= MAX_AUDIO_BODY or self.headers.get_content_type() != 'application/json':
                raise ValueError
            payload = json.loads(self.rfile.read(length))
            names = payload['names']
            if not isinstance(names, list) or len(names) > 100 or not all(
                isinstance(name, str) and 0 < len(name) <= 40 for name in names
            ):
                raise ValueError
            wav_bytes = base64.b64decode(payload['wav'], validate=True)
        except (TypeError, KeyError, ValueError, binascii.Error):
            self.send_json(400, {'error': '錄音資料格式或長度有誤。'})
            return
        try:
            if self.server.speech is None:
                raise ConnectionError('本機語音辨識尚未啟用。')
            result = self.server.speech.transcribe(wav_bytes, names)
        except SpeechBusy as error:
            self.send_json(409, {'error': str(error)})
        except TimeoutError as error:
            self.send_json(504, {'error': str(error)})
        except ConnectionError as error:
            self.send_json(503, {'error': str(error)})
        except ValueError as error:
            self.send_json(422, {'error': str(error)})
        except OSError:
            self.send_json(503, {'error': '本機語音程序無法啟動。'})
        else:
            self.send_json(200, result)

    def do_GET(self):
        if self.path == self.android_auto_path:
            self.send_android_auto()
        elif self.path == self.speech_path:
            if not self.valid_local_request():
                self.send_error(403)
                return
            self.send_json(200, {'available': bool(self.server.speech and self.server.speech.available)})
        else:
            super().do_GET()

    def do_POST(self):
        if self.path == self.speech_path + '/transcribe':
            self.transcribe_speech()
            return
        if self.path == self.navigation_plan_path:
            self.request_navigation_plan()
            return
        for action in ('start', 'stop'):
            if self.path == f'{self.android_auto_path}/{action}':
                self.send_android_auto(action)
                return
        self.send_error(404)

    def end_headers(self):
        self.send_header('Cache-Control', 'no-cache')
        super().end_headers()

    def list_directory(self, path):
        self.send_error(404, 'Directory browsing is disabled')
        return None

    def log_message(self, fmt, *args):
        if args and str(args[1] if len(args) > 1 else '') not in ('200', '304'):
            super().log_message(fmt, *args)


def create_server(port, android_auto, plan_stops=None, planner_label='ROS 2', speech=None):
    handler = functools.partial(LocalHandler, directory=str(SITE))
    server = ThreadingHTTPServer(('127.0.0.1', port), handler)
    server.android_auto = android_auto
    server.plan_stops = plan_stops
    server.planner_label = planner_label
    server.speech = speech
    return server


def launch_browser(url, kiosk):
    if kiosk:
        for name in ('google-chrome', 'google-chrome-stable', 'chromium', 'chromium-browser'):
            browser = shutil.which(name)
            if browser:
                subprocess.Popen([browser, '--new-window', '--kiosk', url],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return
        browser = shutil.which('firefox')
        if browser:
            subprocess.Popen([browser, '--new-window', '--kiosk', url],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
        print('沒有找到支援全螢幕啟動的瀏覽器，嘗試預設瀏覽器。', flush=True)
    try:
        if not webbrowser.open(url, new=1):
            print('無法自動開啟瀏覽器，請手動貼上上方網址。', flush=True)
    except webbrowser.Error:
        print('無法自動開啟瀏覽器，請手動貼上上方網址。', flush=True)


def main():
    parser = argparse.ArgumentParser(description='LIMO T35 本機車機啟動器')
    parser.add_argument('--port', type=int, default=8765, help='本機埠號，預設 8765')
    parser.add_argument('--kiosk', action='store_true', help='以瀏覽器全螢幕模式開啟')
    parser.add_argument('--no-browser', action='store_true', help='只啟動本機服務')
    parser.add_argument('--check', action='store_true', help='檢查檔案後結束')
    parser.add_argument('--android-auto-dhu', type=Path,
                        help='Android Auto Desktop Head Unit 執行檔路徑')
    parser.add_argument('--planner', choices=('ros2', 'udp'), default='ros2',
                        help='文字規劃傳輸方式，預設 ros2')
    parser.add_argument('--ros-request-topic', default=REQUEST_TOPIC, help='ROS 2 文字規劃請求 topic')
    parser.add_argument('--ros-reply-topic', default=REPLY_TOPIC, help='ROS 2 文字規劃回覆 topic')
    parser.add_argument('--ros-protocol', choices=('ornith', 'correlated'), default='ornith',
                        help='ROS 2 規劃格式，ornith 為純文字與 places，correlated 為自帶 request_id 的 JSON')
    parser.add_argument('--udp-bridge-host', default=UDP_BRIDGE[0], help='文字規劃 UDP bridge 位址')
    parser.add_argument('--udp-bridge-port', type=int, default=UDP_BRIDGE[1], help='文字規劃 UDP bridge 埠號')
    parser.add_argument('--asr-model', type=Path, default=ROOT / 'models/breeze-asr-25-int8',
                        help='Breeze ASR 25 OpenVINO 匯出目錄')
    parser.add_argument('--asr-python', type=Path, default=ROOT / '.venv-asr/bin/python',
                        help='語音推論虛擬環境的 Python')
    parser.add_argument('--asr-device', default='GPU', choices=('GPU', 'CPU'), help='OpenVINO 推論裝置')
    args = parser.parse_args()
    if sys.version_info < (3, 8):
        parser.error('需要 Python 3.8 或以上版本；Ubuntu 22.04 的 Python 3.10 可使用。')
    if not 1 <= args.port <= 65535:
        parser.error('埠號必須在 1 到 65535 之間。')
    if not 1 <= args.udp_bridge_port <= 65535:
        parser.error('UDP bridge 埠號必須在 1 到 65535 之間。')
    if args.planner == 'ros2' and args.ros_request_topic.lstrip('/') == args.ros_reply_topic.lstrip('/'):
        parser.error('ROS 2 請求與回覆需要使用不同的 topic。')
    missing = [name for name in REQUIRED if not (SITE / name).is_file()]
    if missing:
        parser.error('檔案不完整：' + ', '.join(missing) + '；請重新解壓縮整個資料夾。')
    try:
        android_auto = AndroidAuto(find_dhu(args.android_auto_dhu))
    except ValueError as exc:
        parser.error(str(exc))
    if args.check:
        print('OK：Python 版本與車機檔案完整。')
        print('Android Auto DHU：' + ('已找到' if android_auto.executable else '尚未安裝'))
        return 0
    speech = SpeechRecognizer(args.asr_python.expanduser().absolute(),
                              args.asr_model.expanduser().resolve(), args.asr_device)
    try:
        server = create_server(args.port, android_auto, speech=speech)
    except OSError as exc:
        print('無法使用本機埠號 {}：{}'.format(args.port, exc), file=sys.stderr)
        if exc.errno == errno.EADDRINUSE:
            print('可改用：bash start.sh --port 8766', file=sys.stderr)
        elif exc.errno in (errno.EACCES, errno.EPERM):
            print('目前環境禁止建立本機服務。請從 T35 的圖形桌面啟動。', file=sys.stderr)
        return 1
    ros_planner = None
    if args.planner == 'ros2':
        try:
            ros_planner = RosPlanner(args.ros_request_topic, args.ros_reply_topic, protocol=args.ros_protocol)
        except Exception as error:
            print(f'ROS 2 文字規劃尚未啟用：{error}', file=sys.stderr, flush=True)
        else:
            server.plan_stops = ros_planner.request
        planner_description = f'ROS 2 {args.ros_request_topic} → {args.ros_reply_topic}'
    else:
        udp_bridge = (args.udp_bridge_host, args.udp_bridge_port)
        server.plan_stops = lambda text, reuse: {'stops': request_udp_stops(text, udp_bridge)}
        server.planner_label = 'UDP bridge'
        planner_description = 'UDP bridge {}:{}'.format(*udp_bridge)
    url = 'http://127.0.0.1:{}/'.format(server.server_port)
    print('\nLIMO T35 Cockpit v1.1\n網址：{}\n'.format(url), flush=True)
    print('按 Ctrl+C 停止本機服務；全螢幕可用 Alt+F4 關閉視窗。', flush=True)
    print(f'車況與導航執行使用模擬資料。文字規劃使用 {planner_description}。\n', flush=True)

    def request_stop(signum, frame):
        # shutdown must run in another thread while serve_forever owns this thread.
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGINT, request_stop)
    signal.signal(signal.SIGTERM, request_stop)
    browser_timer = None
    if not args.no_browser:
        browser_timer = threading.Timer(0.35, launch_browser, args=(url, args.kiosk))
        browser_timer.daemon = True
        browser_timer.start()
    try:
        server.serve_forever(poll_interval=0.2)
    finally:
        if browser_timer is not None:
            browser_timer.cancel()
        if ros_planner is not None:
            ros_planner.close()
        speech.close()
        android_auto.close()
        server.server_close()
        print('LIMO 本機服務已停止。', flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
