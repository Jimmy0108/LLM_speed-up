import io
import unittest
import wave

from speech_asr import MAX_SECONDS, SAMPLE_RATE, audio_frames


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
