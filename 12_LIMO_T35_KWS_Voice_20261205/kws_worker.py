"""Bounded CPU-only streaming KWS worker; JSON lines, no audio stored on disk."""
import base64
from contextlib import redirect_stdout
import json
import os
from pathlib import Path
import sys
import time


def main():
    protocol = sys.stdout
    os.environ['OMP_NUM_THREADS'] = '1'
    os.environ['OPENBLAS_NUM_THREADS'] = '1'
    try:
        os.nice(5)
    except OSError:
        pass
    with redirect_stdout(sys.stderr):
        import numpy as np
        import sherpa_onnx
        root = Path(sys.argv[1])
        model = lambda name: str(root / f'{name}-epoch-12-avg-2-chunk-16-left-64.int8.onnx')
        detector = sherpa_onnx.KeywordSpotter(
            tokens=str(root / 'tokens.txt'), encoder=model('encoder'), decoder=model('decoder'),
            joiner=model('joiner'), keywords_file=sys.argv[2], num_threads=1, provider='cpu',
            keywords_threshold=float(sys.argv[3]), keywords_score=float(sys.argv[4]),
        )
    streams = {}
    for line in sys.stdin:
        try:
            started = time.monotonic()
            data = json.loads(line)
            streams = {key: value for key, value in streams.items() if started - value[1] < 15}
            key = data['session']
            if key not in streams and len(streams) >= 4:
                raise ValueError('KWS 同時使用者已滿，請稍後再試。')
            stream = streams.get(key, (None, 0))[0] or detector.create_stream()
            samples = np.frombuffer(base64.b64decode(data['pcm'], validate=True), dtype='<i2').astype(np.float32) / 32768
            stream.accept_waveform(16000, samples)
            found = False
            with redirect_stdout(sys.stderr):
                while detector.is_ready(stream):
                    detector.decode_stream(stream)
                    if detector.get_result(stream):
                        found = True
                        detector.reset_stream(stream)
            streams[key] = (stream, started)
            result = {'detected': found, 'keyword': '小蔣' if found else '',
                      'kws_ms': round((time.monotonic() - started) * 1000, 2)}
        except Exception as error:
            print(str(error), file=sys.stderr, flush=True)
            result = {'error': 'KWS 串流無法處理，請關閉後重新啟用。'}
        print(json.dumps(result, ensure_ascii=False), file=protocol, flush=True)


if __name__ == '__main__':
    main()
