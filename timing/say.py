"""Optional regeneration of the synthetic source speech. Keep reference WAVs for replay."""

import os
import subprocess
import wave
from pathlib import Path

import numpy as np
from kokoro_onnx import Kokoro

from calls import HOME, SCRIPTS, VOICES


def main():
    models = Path(os.environ["MODEL_HOME"])
    engine = Kokoro(str(models / "kokoro-v1.0.onnx"), str(models / "voices-v1.0.bin"))
    (HOME / "voice").mkdir(exist_ok=True)
    for j, (voice, speed) in enumerate(VOICES):
        for i, script in enumerate(SCRIPTS):
            for pos, text in enumerate(script[3:]):
                samples, rate = engine.create(
                    text,
                    voice=voice,
                    speed=speed,
                    lang="en-us" if voice.startswith("a") else "en-gb",
                )
                pcm = np.frombuffer(
                    subprocess.check_output(
                        [
                            "ffmpeg",
                            "-v",
                            "error",
                            "-f",
                            "f32le",
                            "-ar",
                            str(rate),
                            "-ac",
                            "1",
                            "-i",
                            "-",
                            "-f",
                            "s16le",
                            "-ar",
                            "16000",
                            "-ac",
                            "1",
                            "-",
                        ],
                        input=samples.astype("<f4").tobytes(),
                    ),
                    "<i2",
                )
                audible = np.flatnonzero(abs(pcm.astype(float)) > 200)
                with wave.open(str(HOME / "voice" / f"{i}{j}-{pos}.wav"), "wb") as f:
                    f.setparams((1, 2, 16000, 0, "NONE", "NONE"))
                    f.writeframes(pcm[audible[0] : audible[-1] + 1].tobytes())
            print(voice, i, flush=True)


if __name__ == "__main__":
    main()
