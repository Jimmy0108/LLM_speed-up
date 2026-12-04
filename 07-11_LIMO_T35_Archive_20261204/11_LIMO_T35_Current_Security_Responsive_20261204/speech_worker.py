"""Process audio locally with Breeze ASR 25, OpenVINO and Silero VAD."""
from base64 import b64decode
from contextlib import redirect_stdout
from functools import lru_cache
import json
import re
import sys
import time
import unicodedata

DESTINATION_PREFIX = re.compile(
    r'(?:前往|去|到|取消|移除|刪除|新增|加上|加入)'
    r'\s*(?:B1|1F|2F|地下一樓|一樓|二樓)?\s*$', re.IGNORECASE
)
DESTINATION_SUFFIX = re.compile(
    r'^\s*(?:$|[，。！？；、,.!?;]|然後|接著|再|並|和|與|及)'
)
TASK_ACTION = r'取消|移除|刪除|新增|加上|加入'
TASK_START = re.compile(rf'^(?:請(?:幫我)?|我要|我想(?:要)?)?\s*(?:{TASK_ACTION})')
TASK_CLAUSE = re.compile(rf'(?:(?:然後|接著|並且|並|再)\s*)?(?:{TASK_ACTION})')
ROUTE_CLAUSE = re.compile(r'(?:然後(?:再)?|接著|最後|再)\s*(?:前往|去|到)')
PAUSE = '，。！？；、,.!?;：:\n'


def punctuate_navigation(text, names):
    # The task parser already uses these verbs as clause boundaries.
    task_start = TASK_START.match(text)
    if task_start:
        breaks = TASK_CLAUSE.finditer(text, task_start.end())
    else:
        breaks = ROUTE_CLAUSE.finditer(text)

    place_endings = tuple(name.casefold() for name in names)
    for match in reversed(list(breaks)):
        before = text[:match.start()].rstrip(' \t')
        if not before or before[-1] in PAUSE or before.endswith(('不', '別', '不要', '不能', '不想', '不必', '如果')):
            continue
        if task_start and len(before) == task_start.end():
            continue
        if not task_start and not before.casefold().endswith(place_endings):
            continue
        text = before + '，' + text[match.start():]

    alternatives = '|'.join(re.escape(name) for name in sorted(set(names), key=len, reverse=True))
    place = rf'(?:(?:B1|1F|2F|地下一樓|一樓|二樓)\s*)?(?:{alternatives})'
    conjunction = r'以及|和|與|及'
    # Keep the second destination in a lookahead so lists of three or more can be processed.
    pairs = re.compile(
        rf'({place})\s*(?:{conjunction})\s*(?={place}\s*(?:$|[{PAUSE}]|{conjunction}))',
        re.IGNORECASE,
    )
    return pairs.sub(r'\1、', text)


def suggest_places(text, names):
    if not names:
        return []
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
            ranked.append((score, start, end, raw, replacement, len(matches) == 1))
    result = []
    for score, start, end, raw, replacement, unique in sorted(
        ranked, key=lambda item: (-item[0], item[1], -item[2])
    ):
        if any(start < item['end'] and item['start'] < end for item in result):
            continue
        result.append({'start': start, 'end': end, 'text': raw, 'replacement': replacement,
                       'certain': score == 100 and unique and
                       bool(DESTINATION_PREFIX.search(text[:start])) and
                       bool(DESTINATION_SUFFIX.match(text[end:]))})
        if len(result) == 4:
            break
    return result


def correct_destination_text(text, names):
    matches = suggest_places(text, names)
    corrected = text
    for match in sorted(matches, key=lambda item: item['start'], reverse=True):
        if match['certain']:
            corrected = corrected[:match['start']] + match['replacement'] + corrected[match['end']:]
    if names:
        corrected = punctuate_navigation(corrected, names)
    suggestions = matches if corrected == text else suggest_places(corrected, names)
    return {
        'text': corrected,
        'original_text': text,
        'suggestions': [{key: value for key, value in item.items() if key != 'certain'} for item in suggestions],
    }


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
        # A short, unfinished clip can make Whisper repeat or invent trailing words.
        token_budget = 128 if names else min(64, 6 + len(samples) // 1600)
        started = time.monotonic()
        result = self.pipeline.generate(samples[speech[0]['start']:speech[-1]['end']].tolist(),
                                        language='<|zh|>', task='transcribe', max_new_tokens=token_budget)
        inference_ms = round((time.monotonic() - started) * 1000, 1)
        text = result.texts[0].strip() if result.texts else ''
        if not text:
            return {'error': '沒有辨識到文字，請重新錄音。'}
        return {**correct_destination_text(text, names), 'inference_ms': inference_ms}


def main():
    protocol = sys.stdout
    recognizer = None
    for line in sys.stdin:
        try:
            payload = json.loads(line)
            with redirect_stdout(sys.stderr):
                if recognizer is None:
                    recognizer = BreezeAsr(sys.argv[1], sys.argv[2])
                result = {'ready': True} if payload.get('warmup') else recognizer.recognize(
                    b64decode(payload['pcm'], validate=True), payload['names']
                )
        except Exception as error:
            print(f'ASR error: {error}', file=sys.stderr, flush=True)
            result = {'error': 'OpenVINO 語音辨識失敗，請查看啟動終端機的訊息，或改用文字輸入。'}
        print(json.dumps(result, ensure_ascii=False), file=protocol, flush=True)


if __name__ == '__main__':
    main()
