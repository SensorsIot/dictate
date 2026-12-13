from pathlib import Path
import unittest

from macos_service import LABEL, agent_definition, service_command
from parakeet_server import MODEL as PARAKEET

REPO = Path("/repo")
CONFIG = Path("/config/config.json")


class ServiceCommandTests(unittest.TestCase):
    def test_parakeet_model_runs_the_parakeet_service_from_its_environment(self):
        self.assertEqual(service_command(PARAKEET, REPO, CONFIG), [
            "/repo/.venv-parakeet/bin/python", "/repo/local-whisper/parakeet_server.py",
            "--config", "/config/config.json"])

    def test_whisper_model_runs_the_whisper_service_on_the_apple_gpu(self):
        self.assertEqual(service_command("turbo", REPO, CONFIG), [
            "/repo/.venv-whisper/bin/python", "/repo/local-whisper/server.py",
            "--device", "mps", "--config", "/config/config.json"])

    def test_unknown_model_is_refused(self):
        with self.assertRaises(ValueError):
            service_command("scribe_v2", REPO, CONFIG)


class AgentDefinitionTests(unittest.TestCase):
    def test_agent_starts_at_load_stays_alive_and_logs_to_the_documented_file(self):
        agent = agent_definition(Path("/py/python"), REPO, CONFIG, Path("/home"))
        self.assertEqual(agent["Label"], LABEL)
        self.assertEqual(agent["ProgramArguments"], [
            "/py/python", "/repo/local-whisper/macos_service.py", "run", "--config", "/config/config.json"])
        self.assertTrue(agent["RunAtLoad"])
        self.assertTrue(agent["KeepAlive"])
        self.assertEqual(agent["StandardOutPath"], "/home/Library/Logs/dictate/speech-server.log")
        self.assertEqual(agent["StandardErrorPath"], "/home/Library/Logs/dictate/speech-server.log")


if __name__ == "__main__":
    unittest.main()
