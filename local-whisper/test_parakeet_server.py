import http.client
import io
import json
import threading
import unittest
import wave

from parakeet_server import MODEL, decode_wav, parakeet_recognizer
from server import make_server, settings


def wav(frames, rate=16000, channels=1, width=2):
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as writer:
        writer.setnchannels(channels)
        writer.setsampwidth(width)
        writer.setframerate(rate)
        writer.writeframes(frames)
    return buffer.getvalue()


def multipart(**fields):
    body = bytearray()
    for name, value in fields.items():
        body.extend(f'--test-boundary\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n'.encode())
        body.extend(value if isinstance(value, bytes) else value.encode())
        body.extend(b"\r\n")
    body.extend(b"--test-boundary--\r\n")
    return bytes(body)


SAMPLES = bytes(range(256)) * 4


class ConfigurationTests(unittest.TestCase):
    def test_parakeet_is_selected_from_the_shared_config_and_whisper_models_are_refused(self):
        self.assertEqual(settings({"TranscriptionProvider": "LocalWhisper", "TranscriptionModel": MODEL, "LocalWhisperPort": 8179},
                                  (MODEL,), MODEL), (MODEL, 8179))
        self.assertEqual(settings({"TranscriptionProvider": "LocalWhisper"}, (MODEL,), MODEL), (MODEL, 8178))
        with self.assertRaises(ValueError):
            settings({"TranscriptionProvider": "LocalWhisper", "TranscriptionModel": "turbo"}, (MODEL,), MODEL)


class AudioTests(unittest.TestCase):
    def test_dictate_wav_is_decoded_in_memory(self):
        self.assertEqual(decode_wav(wav(SAMPLES)), SAMPLES)

    def test_other_audio_formats_are_refused(self):
        for audio in (wav(SAMPLES, rate=44100), wav(SAMPLES, channels=2), wav(SAMPLES[:512], width=1),
                      wav(b""), b"not a wav file"):
            with self.assertRaises(ValueError):
                decode_wav(audio)


class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.received = []

        def transcribe(samples):
            self.received.append(samples)
            return " Hallo Zürich. "

        self.server = make_server(MODEL, parakeet_recognizer(transcribe), 0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def post(self, **fields):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_address[1], timeout=3)
        connection.request("POST", "/v1/audio/transcriptions", multipart(**fields),
                           {"Content-Type": "multipart/form-data; boundary=test-boundary"})
        response = connection.getresponse()
        status, body = response.status, json.loads(response.read())
        connection.close()
        return status, body

    def test_samples_reach_the_recognizer_and_language_is_left_to_the_model(self):
        status, body = self.post(file=wav(SAMPLES), model=MODEL, response_format="verbose_json",
                                 language="de", prompt="ESP32, LoRa")
        self.assertEqual(status, 200)
        self.assertEqual(body, {"text": "Hallo Zürich.", "language": None})
        self.assertEqual(self.received, [SAMPLES])

    def test_invalid_audio_and_whisper_models_never_reach_the_recognizer(self):
        self.assertEqual(self.post(file=wav(SAMPLES, rate=48000), model=MODEL, response_format="verbose_json")[0], 400)
        self.assertEqual(self.post(file=b"not a wav file", model=MODEL, response_format="verbose_json")[0], 400)
        self.assertEqual(self.post(file=wav(SAMPLES), model="turbo", response_format="verbose_json")[0], 400)
        self.assertEqual(self.received, [])


if __name__ == "__main__":
    unittest.main()
