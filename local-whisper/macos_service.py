"""Run the local speech-to-text service on a Mac as a LaunchAgent of the current user (FR-16.5).

  macos_service.py install [--config PATH]   install or replace the agent and start it
  macos_service.py uninstall                 stop and remove the agent
  macos_service.py run --config PATH         what the agent runs: start the configured service

Run it with the Python of .venv-whisper or .venv-parakeet: the agent keeps that
interpreter, and both environments provide json5 for reading the configuration.
"""

import argparse
import os
from pathlib import Path
import plistlib
import subprocess
import sys

from parakeet_server import MODEL as PARAKEET
from server import MODELS as WHISPER_MODELS, settings


LABEL = "dictate.speech-server"
REPO = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = Path.home() / "Library/Application Support/dictate-speech-server/config.json"


def service_command(model, repo, config):
    """The service process for the configured model: Parakeet, or Whisper on the Apple GPU."""
    if model == PARAKEET:
        return [str(repo / ".venv-parakeet/bin/python"), str(repo / "local-whisper/parakeet_server.py"),
                "--config", str(config)]
    if model in WHISPER_MODELS:
        return [str(repo / ".venv-whisper/bin/python"), str(repo / "local-whisper/server.py"),
                "--device", "mps", "--config", str(config)]
    raise ValueError(f"No local service serves the model '{model}'.")


def agent_definition(python, repo, config, home):
    log = str(home / "Library/Logs/dictate/speech-server.log")
    return {
        "Label": LABEL,
        "ProgramArguments": [str(python), str(repo / "local-whisper/macos_service.py"), "run", "--config", str(config)],
        "RunAtLoad": True,
        "KeepAlive": True,
        "StandardOutPath": log,
        "StandardErrorPath": log,
    }


def agent_path():
    return Path.home() / "Library/LaunchAgents" / f"{LABEL}.plist"


def domain():
    return f"gui/{os.getuid()}"


def run(config):
    import json5

    model, _port = settings(json5.loads(config.read_text(encoding="utf-8-sig")), WHISPER_MODELS + (PARAKEET,), "turbo")
    command = service_command(model, REPO, config)
    # caffeinate -w follows this process ID, which the service keeps after exec:
    # the Mac stays awake exactly as long as the service runs.
    subprocess.Popen(["/usr/bin/caffeinate", "-s", "-i", "-w", str(os.getpid())])
    os.execv(command[0], command)


def uninstall():
    # bootout fails when the agent is not loaded; that is the state we want.
    subprocess.run(["launchctl", "bootout", f"{domain()}/{LABEL}"], stderr=subprocess.DEVNULL)
    if agent_path().exists():
        agent_path().unlink()


def install(config):
    if not config.is_file():
        raise SystemExit(f"Create the service configuration first: {config}")
    uninstall()
    agent = agent_definition(Path(sys.executable), REPO, config.resolve(), Path.home())
    Path(agent["StandardOutPath"]).parent.mkdir(parents=True, exist_ok=True)
    agent_path().parent.mkdir(parents=True, exist_ok=True)
    with agent_path().open("wb") as file:
        plistlib.dump(agent, file)
    subprocess.run(["launchctl", "bootstrap", domain(), str(agent_path())], check=True)
    print(f"Installed {LABEL}; log: {agent['StandardOutPath']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=("install", "uninstall", "run"))
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    args = parser.parse_args()
    if args.action == "install":
        install(args.config)
    elif args.action == "uninstall":
        uninstall()
        print(f"Removed {LABEL}.")
    else:
        run(args.config)


if __name__ == "__main__":
    main()
