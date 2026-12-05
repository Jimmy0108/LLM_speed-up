import io
from importlib.util import find_spec
import unittest
import wave

from speech_asr import MAX_SECONDS, SAMPLE_RATE, audio_frames
from speech_worker import correct_destination_text, punctuate_navigation


def wav_fixture(channels=1, rate=SAMPLE_RATE, frames=16):
    output = io.BytesIO()
    with wave.open(output, 'wb') as recording:
        recording.setnchannels(channels)
        recording.setsampwidth(2)
        recording.setframerate(rate)
        recording.writeframes(b'\0' * frames * channels * 2)
    return output.getvalue()


class SpeechAudioTests(unittest.TestCase):
    def test_reads_only_16khz_mono_pcm(self):
        self.assertEqual(audio_frames(wav_fixture()), b'\0' * 32)
        for bad in (wav_fixture(channels=2), wav_fixture(rate=48000), b'bad WAV'):
            with self.assertRaises(ValueError):
                audio_frames(bad)

    def test_rejects_empty_long_and_truncated_recordings(self):
        for invalid in (wav_fixture(frames=0), wav_fixture(frames=(MAX_SECONDS * SAMPLE_RATE + 1)),
                        wav_fixture()[:-6]):
            with self.assertRaises(ValueError):
                audio_frames(invalid)


class SpeechPunctuationTests(unittest.TestCase):
    names = ['護理站 A', '藥局', '檢驗中心', '耗材庫']

    def test_separates_task_clauses_and_lists(self):
        raw = '取消護理站 A新增1F藥局和檢驗中心以及B1耗材庫'
        self.assertEqual(
            punctuate_navigation(raw, self.names),
            '取消護理站 A，新增1F藥局、檢驗中心、B1耗材庫',
        )

    def test_separates_explicit_route_legs(self):
        self.assertEqual(
            punctuate_navigation('先去藥局再去檢驗中心，最後去耗材庫', self.names),
            '先去藥局，再去檢驗中心，最後去耗材庫',
        )

    def test_preserves_negation_and_unclear_destinations(self):
        for text in ('取消護理站 A不要新增藥局', '先去沒聽清楚再去檢驗中心', '取消，新增藥局'):
            with self.subTest(text=text):
                self.assertEqual(punctuate_navigation(text, self.names), text)


@unittest.skipUnless(find_spec('pypinyin') and find_spec('rapidfuzz'), 'requires the ASR environment')
class SpeechCorrectionTests(unittest.TestCase):
    def test_corrects_unique_homophones_in_destination_slots(self):
        raw = '取消目錢目的地，新增要局，接著去檢驗中芯'
        result = correct_destination_text(raw, ['藥局', '檢驗中心'])
        self.assertEqual(result['text'], '取消目錢目的地，新增藥局，接著去檢驗中心')
        self.assertEqual(result['original_text'], raw)

    def test_preserves_ambiguous_locations_and_does_not_rewrite_an_action(self):
        text = '要局處理，然後新增要局'
        self.assertEqual(correct_destination_text(text, ['藥局', '藥菊'])['text'], text)
        self.assertEqual(correct_destination_text(text, ['藥局'])['text'], '要局處理，然後新增藥局')
        self.assertEqual(correct_destination_text(text, [])['text'], text)
