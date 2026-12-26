"""Measure both fixed guards in one pass. Local CPU only, no external tools."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
from random import Random
import sys
from time import perf_counter_ns, sleep

os.environ.update(HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1",
                  CUDA_VISIBLE_DEVICES="", OPENBLAS_NUM_THREADS="1",
                  OMP_NUM_THREADS="1", MKL_NUM_THREADS="1")

from design import HERE, SEED, catalog, pcm

sys.path.insert(0, str(HERE.parent))
from agent import Agent, LocalASR

TICK = 32_000


class Pair(Agent):
    """Keep the original agent's 35-frame tool. Add a second, isolated mock tool."""

    def __init__(self, engine, record):
        super().__init__(engine, record)
        self.candidate = None

    def emit(self, kind, **data):
        super().emit(kind, **data)
        if kind == "voice":
            self.candidate = None
        if kind == "decoded" and "candidate" not in self.sent:
            # Only an answer based on the current silence can become a draft.
            if data["request"] == self.last + 16:
                self.candidate = (data["request"], data["action"])

    def collect(self):
        # The parent processes this frame's voice change before collecting results.
        super().collect()
        if self.candidate and self.frame - self.last >= 51:
            self.commit("candidate", *self.candidate)
            self.candidate = None


def initialize():
    global model
    model = LocalASR("tiny.en")
    model.transcribe(bytes(32000))


def run(row):
    raw = pcm(row)
    events, ticks = [], []

    def now():
        return (perf_counter_ns() - start) // 1000

    def record(kind, **info):
        events.append(dict(us=now(), event=kind, **info))

    agent = Pair(model, record)
    start = perf_counter_ns()
    for offset in range(0, len(raw), 1024):
        deadline = (1 + offset // 1024) * TICK
        while (remaining := deadline - now()) > 0:
            sleep(remaining / 1_000_000)
        ticks.append(now() - deadline)
        agent.accept(raw[offset:offset+1024])
    drain = now()
    agent.finish()
    duration = now()
    return row["case"], dict(audio=sha256(raw).hexdigest(), ticks=ticks,
                             events=events, drain=drain, duration=duration)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    output = parser.parse_args().output
    output.mkdir(exist_ok=False)
    jobs = catalog()
    Random(SEED).shuffle(jobs)
    with ProcessPoolExecutor(max_workers=3, initializer=initialize) as pool:
        for number, trace in pool.map(run, jobs):
            text = json.dumps(trace, separators=(",", ":"))
            with (output / f"{number:03}.json").open("x") as f:
                f.write(text + "\n")
            print(f"{number:03} saved", flush=True)


if __name__ == "__main__":
    main()
