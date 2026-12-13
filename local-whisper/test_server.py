import http.client
import json
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from server import MODELS, engine_options, make_server, settings, whisper_recognizer


def multipart(**fields):
    body = bytearray()
    for name, value in fields.items():
        body.extend(f'--test-boundary\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n'.encode())
        body.extend(value if isinstance(value, bytes) else value.encode())
        body.extend(b"\r\n")
    body.extend(b"--test-boundary--\r\n")
    return bytes(body)


class ConfigurationTests(unittest.TestCase):
    def test_models_are_selected_from_the_same_case_insensitive_config(self):
        for model in MODELS:
            self.assertEqual(settings({"transcriptionprovider": "localwhisper", "TRANSCRIPTIONMODEL": model}), (model, 8178))
        for default in (None, "", "  "):
            self.assertEqual(settings({"TranscriptionProvider": "LocalWhisper", "TranscriptionModel": default}), ("turbo", 8178))

    def test_invalid_settings_fail_before_loading_a_model(self):
        for values in ({}, {"TranscriptionModel": "invalid"}, {"LocalWhisperPort": 0}, {"LocalWhisperPort": True}, {"LocalWhisperPort": 1.5}):
            config = {"TranscriptionProvider": "LocalWhisper", **values}
            if not values:
                config["TranscriptionProvider"] = "ElevenLabs"
            with self.assertRaises(ValueError):
                settings(config)


class DeviceTests(unittest.TestCase):
    def test_device_selects_where_recognition_runs_and_its_compute_type(self):
        self.assertEqual(engine_options("cpu", None, 1), ("cpu", "int8"))
        self.assertEqual(engine_options("cuda", None, 0), ("cuda", "int8_float16"))
        self.assertEqual(engine_options("mps", None, 0), ("mps", "float16"))
        self.assertEqual(engine_options("auto", None, 1), ("cuda", "int8_float16"))
        self.assertEqual(engine_options("auto", None, 0), ("cpu", "int8"))

    def test_explicit_compute_type_is_kept(self):
        self.assertEqual(engine_options("mps", "float32", 0), ("mps", "float32"))
        self.assertEqual(engine_options("auto", "float16", 1), ("cuda", "float16"))


class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.engine = Mock()
        self.engine.transcribe.return_value = (iter([SimpleNamespace(text=" Hallo Zürich. ")]), SimpleNamespace(language="de"))
        self.server = make_server("turbo", whisper_recognizer(self.engine), 0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def post(self, fields, extra_headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_address[1], timeout=3)
        headers = {"Content-Type": "multipart/form-data; boundary=test-boundary", **(extra_headers or {})}
        connection.request("POST", "/v1/audio/transcriptions", multipart(**fields), headers)
        response = connection.getresponse()
        status, body = response.status, json.loads(response.read())
        connection.close()
        return status, body

    def test_audio_stays_in_memory_and_transcription_never_translates(self):
        audio = b"RIFF\x00WAVE\xff\x80"
        status, body = self.post(dict(file=audio, model="turbo", response_format="verbose_json", language="de", prompt="Zürich, ESP32"))
        self.assertEqual(status, 200)
        self.assertEqual(body, {"text": "Hallo Zürich.", "language": "de"})
        args, kwargs = self.engine.transcribe.call_args
        self.assertEqual(args[0].getvalue(), audio)
        self.assertEqual(kwargs["task"], "transcribe")
        self.assertEqual(kwargs["language"], "de")
        self.assertEqual(kwargs["initial_prompt"], "Zürich, ESP32")

    def test_automatic_language_detection_is_not_forced_to_english(self):
        self.assertEqual(self.post(dict(file=b"wav", model="turbo", response_format="verbose_json"))[0], 200)
        self.assertIsNone(self.engine.transcribe.call_args.kwargs["language"])

    def test_model_mismatch_invalid_forms_and_browser_requests_never_run_inference(self):
        valid = dict(file=b"wav", model="turbo", response_format="verbose_json")
        for changes in ({"model": "small"}, {"language": "invalid"}, {"file": b""}):
            self.assertEqual(self.post({**valid, **changes})[0], 400)
        self.assertEqual(self.post(valid, {"Origin": "https://example.com"})[0], 403)
        self.engine.transcribe.assert_not_called()

    def test_requests_arriving_while_busy_are_queued_and_answered_in_order(self):
        release = threading.Event()
        entered = threading.Event()
        lock = threading.Lock()
        order, active, peak = [], [0], [0]

        def transcribe(_audio, initial_prompt, **_kwargs):
            with lock:
                active[0] += 1
                peak[0] = max(peak[0], active[0])
                order.append(initial_prompt)
            entered.set()
            release.wait(3)
            with lock:
                active[0] -= 1
            return iter([SimpleNamespace(text=initial_prompt)]), SimpleNamespace(language="de")

        self.engine.transcribe.side_effect = transcribe
        results = {}

        def submit(name):
            results[name] = self.post(dict(file=b"wav", model="turbo", response_format="verbose_json", prompt=name))

        def wait_for_queued(count):
            for _ in range(300):
                if self.server.jobs.qsize() == count:
                    return
                threading.Event().wait(0.01)
            self.fail(f"expected {count} queued requests")

        clients = [threading.Thread(target=submit, args=(name,)) for name in ("first", "second", "third")]
        clients[0].start()
        self.assertTrue(entered.wait(3))
        clients[1].start()
        wait_for_queued(1)
        clients[2].start()
        wait_for_queued(2)
        release.set()
        for client in clients:
            client.join(5)

        for name in ("first", "second", "third"):
            self.assertEqual(results[name], (200, {"text": name, "language": "de"}))
        self.assertEqual(order, ["first", "second", "third"])
        self.assertEqual(peak[0], 1)

    def test_occupied_port_reports_the_bind_failure(self):
        with self.assertRaises(OSError):
            make_server("turbo", whisper_recognizer(self.engine), self.server.server_address[1])

    def test_inference_failures_are_errors_and_hide_input_data(self):
        self.engine.transcribe.side_effect = RuntimeError("private dictated words")
        status, body = self.post(dict(file=b"wav", model="turbo", response_format="verbose_json"))
        self.assertEqual(status, 500)
        self.assertNotIn("private dictated words", json.dumps(body))


if __name__ == "__main__":
    unittest.main()
