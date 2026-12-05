#!/usr/bin/env python3
"""LIMO cockpit launcher with optional local-network access."""
import argparse
import base64
import binascii
from collections import deque
import errno
import functools
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from ipaddress import IPv4Address, IPv4Interface
import json
import os
from pathlib import Path
import re
import shutil
import signal
import socket
import ssl
import subprocess
import sys
import threading
import time
import webbrowser

from kws_service import KeywordService
from ros_planner import REQUEST_TOPIC, REPLY_TOPIC, RosPlanner
from speech_asr import MAX_AUDIO_BODY, SpeechBusy, SpeechRecognizer

ROOT = Path(__file__).resolve().parent
SITE = ROOT / 'site'
REQUIRED = ('index.html', 'style.css', 'refinement.css', 'app.js', 'android-auto.js',
            'navigation.js', 'dynamic-navigation.js', 'speech-ui.js', 'speech-capture.js',
            'speech-tasks.js', 'wake-navigation.js', 'voice-policy.js', 'assets/three.module.js', 'assets/reference.webp')
UDP_BRIDGE = ('192.168.0.146', 9000)
UDP_TIMEOUT_SECONDS = 10
MAX_PLAN_BODY = 4096
PUBLIC_PATHS = {'/', *('/' + path for path in REQUIRED)}
LAN_CONNECTION_LIMIT = 32
LAN_REQUEST_TIMEOUT = 10
LAN_RATE_WINDOW = 60
LAN_RATE_LIMITS = {'plan': 20, 'speech': 90, 'kws': 180}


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

    def allowed_hosts(self):
        lan = getattr(self.server, 'lan', None)
        if lan is not None:
            return (f'{lan.ip}:{self.server.server_port}',)
        return (f'127.0.0.1:{self.server.server_port}', f'localhost:{self.server.server_port}')

    def parse_request(self):
        if not super().parse_request():
            return False
        if self.headers.get('Host') not in self.allowed_hosts():
            self.send_error(403)
            return False
        return True

    def valid_page_request(self, require_origin=False):
        host = self.headers.get('Host')
        scheme = 'https' if getattr(self.server, 'tls_context', None) else 'http'
        return host in self.allowed_hosts() and (
            not require_origin or self.headers.get('Origin') == f'{scheme}://{host}'
        )

    def valid_local_request(self, require_origin=False):
        return getattr(self.server, 'lan', None) is None and self.valid_page_request(require_origin)

    def valid_speech_request(self, require_origin=False):
        return (getattr(self.server, 'tls_context', None) is not None or getattr(self.server, 'lan', None) is None
                ) and self.valid_page_request(require_origin)

    def send_android_auto(self, action=None):
        if not self.valid_local_request(require_origin=action is not None):
            self.send_error(403)
            return
        result = self.server.android_auto.status(action)
        self.send_json(409 if result['error'] else 200, result)

    def send_json(self, status, result):
        data = json.dumps(result).encode('utf-8')
        try:
            self.send_response(status)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def allow_lan_operation(self, operation):
        if getattr(self.server, 'lan', None) is None:
            return True
        if self.server.allow_operation(self.client_address[0], operation):
            return True
        self.send_json(429, {'error': '區網請求過於頻繁，請稍候再試。'})
        return False

    def read_json_body(self, limit):
        lengths = self.headers.get_all('Content-Length', [])
        if (len(lengths) != 1 or not re.fullmatch(r'[0-9]+', lengths[0]) or
                self.headers.get('Transfer-Encoding') is not None or
                self.headers.get_content_type() != 'application/json'):
            raise ValueError('invalid JSON framing')
        length = int(lengths[0])
        if not 0 < length <= limit:
            raise ValueError('invalid JSON length')
        data = self.rfile.read(length)
        if len(data) != length:
            raise ValueError('truncated body')
        return json.loads(data.decode('utf-8'))

    def request_navigation_plan(self):
        if not self.valid_page_request(require_origin=True):
            self.send_error(403)
            return
        if not self.allow_lan_operation('plan'):
            return
        try:
            payload = self.read_json_body(MAX_PLAN_BODY)
            text = payload.get('text') if isinstance(payload, dict) else None
            reuse = payload.get('reuse', True) if isinstance(payload, dict) else True
            if not isinstance(text, str) or not 0 < len(text.strip()) <= 300 or not isinstance(reuse, bool):
                raise ValueError('invalid route text')
            text.encode('utf-8')
        except (ValueError, RecursionError):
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

    def transcribe_speech(self, warmup=False):
        if not self.valid_speech_request(require_origin=True):
            self.send_error(403)
            return
        if not self.allow_lan_operation('speech'):
            return
        if not warmup:
            try:
                payload = self.read_json_body(MAX_AUDIO_BODY)
                names = payload['names']
                if not isinstance(names, list) or len(names) > 100 or not all(
                    isinstance(name, str) and 0 < len(name) <= 40 for name in names
                ):
                    raise ValueError
                wav_bytes = base64.b64decode(payload['wav'], validate=True)
            except (TypeError, KeyError, ValueError, RecursionError, binascii.Error):
                self.send_json(400, {'error': '錄音資料格式或長度有誤。'})
                return
        try:
            if self.server.speech is None:
                raise ConnectionError('本機語音辨識尚未啟用。')
            result = self.server.speech.warmup() if warmup else self.server.speech.transcribe(wav_bytes, names)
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

    def keyword_audio(self):
        if not self.valid_speech_request(require_origin=True):
            self.send_error(403)
            return
        if not self.allow_lan_operation('kws'):
            return
        try:
            data = self.read_json_body(50000)
            session = data.get('session')
            pcm = base64.b64decode(data['pcm'], validate=True)
            if not isinstance(session, str) or not re.fullmatch(r'[a-zA-Z0-9-]{16,64}', session):
                raise ValueError('無效的 KWS session。')
            if not 320 <= len(pcm) <= 32000 or len(pcm) % 2:
                raise ValueError('KWS 需 16 kHz PCM，單段最多 1 秒。')
            kws = getattr(self.server, 'kws', None)
            if kws is None:
                raise ConnectionError('KWS 未啟用。')
            self.send_json(200, kws.detect(pcm, session))
        except SpeechBusy as error:
            self.send_json(409, {'error': str(error)})
        except ConnectionError as error:
            self.send_json(503, {'error': str(error)})
        except TimeoutError as error:
            self.send_json(504, {'error': str(error)})
        except (ValueError, TypeError, KeyError, AttributeError, RecursionError):
            self.send_json(400, {'error': 'KWS 音訊格式錯誤。'})
        except OSError:
            self.send_json(503, {'error': 'KWS 程序無法啟動。'})

    def do_GET(self):
        if self.path == self.android_auto_path:
            self.send_android_auto()
        elif self.path == self.speech_path:
            if not self.valid_speech_request():
                self.send_error(403)
                return
            self.send_json(200, {'available': bool(self.server.speech and self.server.speech.available)})
        else:
            super().do_GET()

    def do_POST(self):
        if self.path == '/api/kws':
            self.keyword_audio()
            return
        if self.path == self.speech_path + '/transcribe':
            self.transcribe_speech()
            return
        if self.path == self.speech_path + '/warmup':
            self.transcribe_speech(warmup=True)
            return
        if self.path == self.navigation_plan_path:
            self.request_navigation_plan()
            return
        for action in ('start', 'stop'):
            if self.path == f'{self.android_auto_path}/{action}':
                self.send_android_auto(action)
                return
        self.send_error(404)

    def send_head(self):
        path = self.path.partition('?')[0]
        if path not in PUBLIC_PATHS:
            self.send_error(404)
            return None
        asset = Path(self.translate_path(path)).resolve()
        if asset != SITE and SITE not in asset.parents:
            self.send_error(404)
            return None
        return super().send_head()

    def end_headers(self):
        path = getattr(self, 'path', '').partition('?')[0]
        self.send_header('Cache-Control', 'no-store' if path.startswith('/api/') else 'no-cache')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        microphone = 'self' if hasattr(self, 'headers') and self.valid_speech_request() else ''
        self.send_header('Permissions-Policy', f'microphone=({microphone}), camera=(), geolocation=()')
        if path in PUBLIC_PATHS:
            ancestors = "'none'" if getattr(self.server, 'lan', None) else "'self'"
            self.send_header(
                'Content-Security-Policy',
                "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                "img-src 'self' data:; connect-src 'self'; worker-src 'self'; object-src 'none'; "
                f"base-uri 'none'; form-action 'self'; frame-ancestors {ancestors}",
            )
        super().end_headers()

    def list_directory(self, path):
        self.send_error(404, 'Directory browsing is disabled')
        return None

    def log_message(self, fmt, *args):
        if args and str(args[1] if len(args) > 1 else '') not in ('200', '304'):
            super().log_message(fmt, *args)


class CockpitServer(ThreadingHTTPServer):
    def __init__(self, address, handler):
        super().__init__(address, handler)
        self.slots = threading.BoundedSemaphore(LAN_CONNECTION_LIMIT)
        self.rates_lock = threading.Lock()
        self.rates = {}

    def verify_request(self, request, client_address):
        return self.lan is None or IPv4Address(client_address[0]) in self.lan.network

    def allow_operation(self, client, operation):
        now = time.monotonic()
        cutoff = now - LAN_RATE_WINDOW
        with self.rates_lock:
            for key, window in list(self.rates.items()):
                if window[-1] <= cutoff:
                    del self.rates[key]
            window = self.rates.setdefault((client, operation), deque())
            while window and window[0] <= cutoff:
                window.popleft()
            if len(window) >= LAN_RATE_LIMITS[operation]:
                return False
            window.append(now)
            return True

    def process_request(self, request, client_address):
        if self.lan is None:
            return super().process_request(request, client_address)
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self.slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            if self.lan is not None:
                request.settimeout(LAN_REQUEST_TIMEOUT)
            if self.tls_context:
                request = self.tls_context.wrap_socket(request, server_side=True)
            super().process_request_thread(request, client_address)
        except OSError:
            self.shutdown_request(request)
        finally:
            if self.lan is not None:
                self.slots.release()


def create_server(port, android_auto, plan_stops=None, planner_label='ROS 2', speech=None, lan=None,
                  tls_context=None):
    handler = functools.partial(LocalHandler, directory=str(SITE))
    server = CockpitServer(('127.0.0.1' if lan is None else str(lan.ip), port), handler)
    server.lan = lan
    server.tls_context = tls_context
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
    parser.add_argument('--lan', type=IPv4Interface, metavar='IP/PREFIX',
                        help='另開同區網服務，例如 192.168.0.121/24')
    parser.add_argument('--lan-https-port', type=int, default=8443, help='區網 HTTPS 埠號，預設 8443')
    parser.add_argument('--lan-tls-cert', type=Path, help='區網 HTTPS 憑證 PEM 檔')
    parser.add_argument('--lan-tls-key', type=Path, help='區網 HTTPS 私鑰 PEM 檔')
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
    parser.add_argument('--kws-threshold', type=float, default=0.25)
    parser.add_argument('--kws-score', type=float, default=1.5)
    parser.add_argument('--kws-model', type=Path, default=ROOT / 'models/kws')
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
    if not 1 <= args.lan_https_port <= 65535:
        parser.error('區網 HTTPS 埠號必須在 1 到 65535 之間。')
    tls_context = None
    if args.lan_tls_cert or args.lan_tls_key:
        if not (args.lan and args.lan_tls_cert and args.lan_tls_key):
            parser.error('區網 HTTPS 需要同時指定 --lan、--lan-tls-cert、--lan-tls-key。')
        if args.lan_https_port == args.port:
            parser.error('區網 HTTPS 需要不同於 HTTP 的埠號。')
        tls_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls_context.minimum_version = ssl.TLSVersion.TLSv1_2
        try:
            tls_context.load_cert_chain(args.lan_tls_cert.expanduser(), args.lan_tls_key.expanduser())
        except OSError as exc:
            parser.error(f'無法讀取區網 HTTPS 憑證或私鑰：{exc}')
    if args.lan and (args.lan.ip.is_loopback or args.lan.ip.is_unspecified or args.lan.ip.is_multicast
                     or args.lan.network.prefixlen == 0):
        parser.error('--lan 需要本機網卡的 IPv4 位址和實際子網路前綴。')
    if not 1 <= args.udp_bridge_port <= 65535:
        parser.error('UDP bridge 埠號必須在 1 到 65535 之間。')
    if args.planner == 'ros2' and args.ros_request_topic.lstrip('/') == args.ros_reply_topic.lstrip('/'):
        parser.error('ROS 2 請求與回覆需要使用不同的 topic。')
    if not 0 < args.kws_threshold <= 1 or not 0 < args.kws_score <= 5:
        parser.error('KWS threshold 需介於 0 和 1，score 需介於 0 和 5。')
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
    kws = KeywordService(args.asr_python.expanduser().absolute(), args.kws_model.expanduser().resolve(),
                         ROOT / 'config/kws-keywords.txt', args.kws_threshold, args.kws_score)
    server.kws = kws
    lan_servers = []
    if args.lan:
        listeners = [(server.server_port, None)]
        if tls_context:
            listeners.append((args.lan_https_port, tls_context))
        for port, context in listeners:
            try:
                lan_servers.append(create_server(port, android_auto, lan=args.lan, tls_context=context,
                                                 speech=speech if context else None))
            except OSError as exc:
                print(f'無法啟用區網位址 {args.lan.ip}:{port}：{exc}', file=sys.stderr)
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
    lan_threads = []
    for lan_server in lan_servers:
        lan_server.kws = kws if lan_server.tls_context else None
        lan_server.plan_stops = server.plan_stops
        lan_server.planner_label = server.planner_label
        lan_thread = threading.Thread(target=lan_server.serve_forever, kwargs={'poll_interval': 0.2})
        lan_thread.start()
        lan_threads.append(lan_thread)
        scheme = 'https' if lan_server.tls_context else 'http'
        print(f'區網網址：{scheme}://{args.lan.ip}:{lan_server.server_port}/（{args.lan.network}）', flush=True)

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
        for lan_server, lan_thread in zip(lan_servers, lan_threads):
            lan_server.shutdown()
            lan_thread.join()
            lan_server.server_close()
        if ros_planner is not None:
            ros_planner.close()
        kws.close()
        speech.close()
        android_auto.close()
        server.server_close()
        print('LIMO 本機服務已停止。', flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
