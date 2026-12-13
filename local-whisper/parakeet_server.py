"""Resident local Parakeet speech-to-text service for Apple Silicon (MLX). Audio and transcripts stay in memory."""

import argparse
import io
import os
from pathlib import Path
import sys
import wave

from server import default_config_path, make_server, settings


MODEL = "parakeet-tdt-0.6b-v3"
REPOSITORY = "mlx-community/parakeet-tdt-0.6b-v3"
SAMPLE_RATE = 16000


def decode_wav(data):
    """Return the 16-bit PCM frames of dictate's 16 kHz mono WAV; refuse anything else."""
    try:
        with wave.open(io.BytesIO(data)) as reader:
            if (reader.getnchannels(), reader.getsampwidth(), reader.getframerate()) != (1, 2, SAMPLE_RATE):
                raise ValueError("Expected 16 kHz mono 16-bit WAV audio.")
            frames = reader.readframes(reader.getnframes())
    except (wave.Error, EOFError) as error:
        raise ValueError("Expected 16 kHz mono 16-bit WAV audio.") from error
    if not frames:
        raise ValueError("The WAV audio is empty.")
    return frames


def parakeet_recognizer(transcribe):
    """Turn transcribe(pcm_frames) -> text into the service's recognize(fields) -> (status, body)."""

    def recognize(fields):
        # Parakeet detects the language itself and has no prompt: language and
        # prompt are accepted and not used (FR-10.12).
        try:
            frames = decode_wav(fields["file"])
        except ValueError as error:
            return 400, {"error": str(error)}
        try:
            text = transcribe(frames).strip()
        except Exception:
            # Engine error messages may carry input data. Keep content out of logs.
            print("Local transcription failed. Check the MLX runtime and the audio input.", file=sys.stderr)
            return 500, {"error": "Local transcription failed. Check the Parakeet runtime installation."}
        return 200, {"text": text, "language": None}

    return recognize


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=default_config_path())
    parser.add_argument("--offline", action="store_true", help="Use cached model files only; no downloads.")
    args = parser.parse_args()
    try:
        import json5

        model_name, port = settings(json5.loads(args.config.read_text(encoding="utf-8-sig")), (MODEL,), MODEL)
        if args.offline:
            # Read by huggingface_hub when it is imported below.
            os.environ["HF_HUB_OFFLINE"] = "1"
        import mlx.core as mx
        import numpy as np
        from parakeet_mlx import DecodingConfig, Greedy, from_pretrained
        from parakeet_mlx.audio import get_logmel

        print(f"Loading {model_name} on the Apple GPU (MLX)...", flush=True)
        model = from_pretrained(REPOSITORY)
        # The weights load lazily on a stream of this thread, and MLX streams
        # are per thread: evaluate them here, before the worker thread uses them.
        mx.eval(model.parameters())
        # Greedy: parakeet-mlx's beam decoding drops the final words (FR-10.12).
        decoding = DecodingConfig(decoding=Greedy())

        def transcribe(frames):
            audio = mx.array(np.frombuffer(frames, np.int16)).astype(mx.float32) / 32768.0
            return model.generate(get_logmel(audio, model.preprocessor_config), decoding_config=decoding)[0].text

        with make_server(model_name, parakeet_recognizer(transcribe), port) as server:
            print(f"Ready: http://127.0.0.1:{port} — model {model_name}. Keep this process running.", flush=True)
            server.serve_forever()
    except KeyboardInterrupt:
        return 0
    except Exception as error:
        print(f"Local Parakeet could not start: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
