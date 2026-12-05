"""KWS transport isolated from ROS and the GPU ASR worker."""
import base64
import json
import os
from pathlib import Path
import select
import subprocess
import threading
from speech_asr import SpeechBusy


class KeywordService:
    def __init__(self, python, model, keywords, threshold=0.25, score=1.5):
        self.python, self.model, self.keywords = Path(python), Path(model), Path(keywords)
        self.threshold, self.score = threshold, score
        self.process = None
        self.lock = threading.Lock()

    @property
    def available(self):
        return self.python.is_file() and self.keywords.is_file() and all(
            (self.model / name).is_file() for name in ['tokens.txt'] + [
                f'{part}-epoch-12-avg-2-chunk-16-left-64.int8.onnx'
                for part in ('encoder', 'decoder', 'joiner')])

    def detect(self, pcm, session):
        if not self.available:
            raise ConnectionError('KWS 模型尚未安裝，請先依 KWS 部署手冊準備。')
        if not self.lock.acquire(blocking=False):
            raise SpeechBusy('KWS 正在處理另一筆音訊，請重試。')
        try:
            if self.process is None or self.process.poll() is not None:
                self.stop()
                env = {**os.environ, 'OMP_NUM_THREADS': '1', 'OPENBLAS_NUM_THREADS': '1'}
                self.process = subprocess.Popen(
                    [str(self.python), str(Path(__file__).with_name('kws_worker.py')),
                     str(self.model), str(self.keywords), str(self.threshold), str(self.score)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env)
            self.process.stdin.write(json.dumps({'pcm': base64.b64encode(pcm).decode(), 'session': session}).encode() + b'\n')
            self.process.stdin.flush()
            if not select.select([self.process.stdout], [], [], 15)[0]:
                self.stop()
                raise TimeoutError('KWS 回覆逾時。')
            result = json.loads(self.process.stdout.readline())
            if 'error' in result:
                raise ValueError(result['error'])
            return result
        except (BrokenPipeError, json.JSONDecodeError) as error:
            self.stop()
            raise ConnectionError('KWS 程序已中止。') from error
        finally:
            self.lock.release()

    def stop(self):
        if self.process:
            self.process.terminate()
            try:
                self.process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
            self.process.stdin.close()
            self.process.stdout.close()
            self.process = None

    def close(self):
        with self.lock:
            self.stop()
