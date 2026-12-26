"""Optional CPU-only fixture regeneration. Use a separate destination."""
import argparse
from hashlib import sha256
from importlib.metadata import version
import os
from pathlib import Path
import subprocess
import wave

import numpy as np
import onnxruntime as ort
from kokoro_onnx import Kokoro

from design import VOICES, phrases


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    dst = parser.parse_args().output
    dst.mkdir(exist_ok=False)
    models = Path(os.environ["MODEL_HOME"])
    model, voices = (models / name for name in ("kokoro-v1.0.onnx", "voices-v1.0.bin"))
    for path in (model, voices):
        print(path.name, sha256(path.read_bytes()).hexdigest())
    print("kokoro-onnx", version("kokoro-onnx"), "onnxruntime", ort.__version__)
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 2
    opts.inter_op_num_threads = 1
    session = ort.InferenceSession(str(model), sess_options=opts, providers=["CPUExecutionProvider"])
    engine = Kokoro.from_session(session, str(voices))
    for j, (voice, speed) in enumerate(VOICES):
        for i, text in enumerate(phrases()):
            samples, rate = engine.create(text, voice=voice, speed=speed,
                                          lang="en-us" if voice[0] == "a" else "en-gb")
            out = subprocess.check_output([
                "ffmpeg", "-v", "error", "-f", "f32le", "-ar", str(rate), "-ac", "1",
                "-i", "-", "-f", "s16le", "-ar", "16000", "-ac", "1", "-"],
                input=samples.astype("<f4").tobytes())
            arr = np.frombuffer(out, "<i2")
            active = np.flatnonzero(abs(arr.astype(float)) > 200)
            clip = arr[active[0]:active[-1] + 1].tobytes()
            name = f"{j}-{i:02d}.wav"
            with wave.open(str(dst / name), "wb") as wav:
                wav.setparams((1, 2, 16000, 0, "NONE", "NONE"))
                wav.writeframes(clip)
            print(name, len(clip), sha256(clip).hexdigest(), flush=True)


if __name__ == "__main__":
    main()
