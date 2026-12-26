"""Optional independent VAD and ASR replay using the logged audio cutoffs."""

import argparse
import json

import numpy as np
from faster_whisper.vad import get_vad_model

from agent import LocalASR
from audit import verify
from calls import HOME, audio, catalog


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", choices=("small.en", "tiny.en"), default="small.en")
    parser.add_argument("--case", nargs="+", type=int, choices=range(1, 145))
    args = parser.parse_args()
    model = LocalASR(args.model)
    folder = HOME / ("proof" if args.model == "small.en" else "faster")
    total = 0
    for row in catalog():
        index = row["case"]
        if args.case and index not in args.case:
            continue
        pcm = audio(row)
        trace = json.loads((folder / f"{index:03}.json").read_text())
        _, decodes = verify(trace, pcm)
        # Independent batched VAD path, compared with the online stateful pass.
        signal = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768
        flags = get_vad_model()(signal.copy()).reshape(-1) >= 0.5
        changes = np.flatnonzero(np.diff(flags, prepend=False)) + 1
        actual = [(int(f), "voice" if flags[f - 1] else "quiet") for f in changes]
        stored = [
            (e["frame"], e["event"])
            for e in trace["events"]
            if e["event"] in ("voice", "quiet")
        ]
        if actual != stored:
            raise ValueError(f"VAD differs in call {index}")
        for d in decodes:
            text = model.transcribe(pcm[: d["request"] * 1024])
            if text != d["text"]:
                raise ValueError(
                    f"Transcript differs in call {index} at frame {d['request']}"
                )
            total += 1
        print(
            index,
            len(changes),
            "speech transitions,",
            len(decodes),
            "transcripts reproduced",
            flush=True,
        )
    print(args.model, total, "verified prefix transcriptions")


if __name__ == "__main__":
    main()
