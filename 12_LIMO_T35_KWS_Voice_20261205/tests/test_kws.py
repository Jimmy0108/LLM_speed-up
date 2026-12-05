import base64
import json
from pathlib import Path
import threading
import unittest
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from start import create_server


class FakeKws:
    def detect(self, pcm, session):
        return {'detected': False, 'keyword': '', 'kws_ms': 1}


class KwsTransportTests(unittest.TestCase):
    def setUp(self):
        self.server = create_server(0, None)
        self.server.kws = FakeKws()
        self.origin = f'http://127.0.0.1:{self.server.server_port}'
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def send(self, payload, origin=None):
        req=Request(self.origin+'/api/kws',json.dumps(payload).encode(),
                    headers={'Content-Type':'application/json','Origin':origin or self.origin})
        try:
            with urlopen(req) as response:return response.status,json.load(response)
        except HTTPError as error:return error.code,None

    def test_valid_chunk_and_invalid_size_session_origin(self):
        data={'session':'test-session-00000001','pcm':base64.b64encode(b'\0'*16000).decode()}
        self.assertEqual(self.send(data)[0],200)
        self.assertEqual(self.send(data,'http://untrusted.example')[0],403)
        self.assertEqual(self.send({**data,'session':'bad'})[0],400)
        self.assertEqual(self.send({**data,'pcm':base64.b64encode(b'\0'*32002).decode()})[0],400)
        self.assertEqual(self.send({**data,'pcm':'@bad'})[0],400)
        self.assertEqual(self.send([])[0],400)

    def test_lan_http_cannot_upload_wake_audio(self):
        from ipaddress import IPv4Interface
        self.server.lan = IPv4Interface('127.0.0.1/8')
        self.assertEqual(self.send({'session':'test-session-00000001',
                                   'pcm':base64.b64encode(b'\0'*16000).decode()})[0],403)

    def test_unconfigured_endpoint_fails_closed(self):
        self.server.kws=None
        self.assertEqual(self.send({'session':'test-session-00000001','pcm':base64.b64encode(b'\0'*16000).decode()})[0],503)
