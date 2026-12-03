"""Process audio locally with Breeze ASR 25, OpenVINO and Silero VAD."""
from base64 import b64decode
from contextlib import redirect_stdout
from functools import lru_cache
import json
import re
import sys
import time
import unicodedata


def suggest_places(text, names):
    from pypinyin import lazy_pinyin
    from rapidfuzz.fuzz import ratio

    @lru_cache(maxsize=512)
    def phonetic(value):
        normalized = unicodedata.normalize('NFKC', value).casefold().replace(' ', '')
        return ' '.join(lazy_pinyin(normalized))

    places = list(dict.fromkeys(names))
    patterns = [(name, phonetic(name), len(name.replace(' ', ''))) for name in places]
    exact = [(m.start(), m.end()) for name in places
             for m in re.finditer(re.escape(name), text, flags=re.IGNORECASE)]
    guesses = {}
    for span in re.finditer(r'[^，。！？；、,!?;\n]+', text):
        value = span.group()
        for start in range(len(value)):
            for name, sound, length in patterns:
                if length < 2:
                    continue
                candidate = re.match(r'\S(?:[ \t]*\S){' + str(length - 1) + r'}', value[start:])
                if candidate is None:
                    continue
                raw = candidate.group()
                a, b = span.start() + start, span.start() + start + len(raw)
                if any(a < end and begin < b for begin, end in exact):
                    continue
                score = ratio(phonetic(raw), sound)
                if score < (100 if length <= 3 else 90):
                    continue
                guesses.setdefault((a, b, raw), []).append((score, name))
    ranked = []
    for (start, end, raw), matches in guesses.items():
        matches.sort(reverse=True)
        score, replacement = matches[0]
        if len(matches) == 1 or score - matches[1][0] >= 6:
            ranked.append((score, start, end, raw, replacement))
    result = []
    for _, start, end, raw, replacement in sorted(ranked, key=lambda item: (-item[0], item[1], -item[2])):
        if any(start < item['end'] and item['start'] < end for item in result):
            continue
        result.append({'start': start, 'end': end, 'text': raw, 'replacement': replacement})
        if len(result) == 4:
            break
    return result


class BreezeAsr:
    def __init__(self, model, device):
        import numpy as np
        import openvino_genai
        from silero_vad import get_speech_timestamps, load_silero_vad
        import torch

        torch.set_num_threads(1)
        self.np = np
        self.torch = torch
        self.get_speech_timestamps = get_speech_timestamps
        self.vad = load_silero_vad()
        self.pipeline = openvino_genai.WhisperPipeline(model, device)

    def recognize(self, pcm, names):
        samples = self.np.frombuffer(pcm, dtype='<i2').astype(self.np.float32) / 32768.0
        speech = self.get_speech_timestamps(self.torch.from_numpy(samples), self.vad,
                                            sampling_rate=16000, speech_pad_ms=200)
        if not speech:
            return {'error': '未偵測到清楚的人聲，請重新錄音。'}
        started = time.monotonic()
        result = self.pipeline.generate(samples[speech[0]['start']:speech[-1]['end']].tolist(),
                                        language='<|zh|>', task='transcribe', max_new_tokens=128)
        inference_ms = round((time.monotonic() - started) * 1000, 1)
        text = result.texts[0].strip() if result.texts else ''
        if not text:
            return {'error': '沒有辨識到文字，請重新錄音。'}
        return {'text': text, 'suggestions': suggest_places(text, names),
                'inference_ms': inference_ms}


def main():
    protocol = sys.stdout
    recognizer = None
    for line in sys.stdin:
        try:
            payload = json.loads(line)
            with redirect_stdout(sys.stderr):
                if recognizer is None:
                    recognizer = BreezeAsr(sys.argv[1], sys.argv[2])
                result = recognizer.recognize(b64decode(payload['pcm'], validate=True), payload['names'])
        except Exception as error:
            print(f'ASR error: {error}', file=sys.stderr, flush=True)
            result = {'error': 'OpenVINO 語音辨識失敗，請查看啟動終端機的訊息，或改用文字輸入。'}
        print(json.dumps(result, ensure_ascii=False), file=protocol, flush=True)


if __name__ == '__main__':
    main()
