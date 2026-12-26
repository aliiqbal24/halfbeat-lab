"""Reference agent. Only accepts one observed PCM frame at a time."""

from concurrent.futures import ThreadPoolExecutor

import numpy as np
from faster_whisper import WhisperModel
from faster_whisper.vad import get_vad_model
from huggingface_hub import snapshot_download

from intent import intent

REVISIONS = {
    "small.en": "d1d751a5f8271d482d14ca55d9e2deeebbae577f",
    "tiny.en": "0d3d19a32d3338f10357c0889762bd8d64bbdeba",
}

FRAME_MS = 32
EARLY = 500
GUARD = 1100


class LocalASR:
    def __init__(self, model="small.en"):
        local = snapshot_download(
            f"Systran/faster-whisper-{model}",
            revision=REVISIONS[model],
            local_files_only=True,
        )
        self.model = WhisperModel(
            local,
            device="cpu",
            compute_type="int8",
            cpu_threads=2,
            local_files_only=True,
        )
        self.vad = get_vad_model().session

    def transcribe(self, pcm):
        a = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768
        rows, _ = self.model.transcribe(
            a,
            language="en",
            temperature=0,
            beam_size=1,
            condition_on_previous_text=False,
            vad_filter=False,
        )
        return " ".join(r.text.strip() for r in rows).strip()


class Agent:
    """One asynchronous decoder, two isolated sandbox tools, no target labels."""

    def __init__(self, engine, record):
        self.engine, self.record = engine, record
        self.h = np.zeros((1, 1, 128), "f")
        self.c = np.zeros_like(self.h)
        self.left = np.zeros(64, "f")
        self.work = ThreadPoolExecutor(max_workers=1)
        self.queue = []
        self.frame = 0
        self.bytes = bytearray()
        self.last = None
        self.draft = None
        self.ready = False
        self.in_speech = False
        self.sent = set()

    def emit(self, kind, **data):
        self.record(kind, frame=self.frame, **data)

    def commit(self, mode, request, action):
        # Sandbox side effect. A later endpoint cannot change this first decision.
        if mode not in self.sent:
            self.sent.add(mode)
            self.emit("commit", mode=mode, request=request, action=action)

    def collect(self):
        while self.queue and self.queue[0][1].done():
            request, future, edge = self.queue.pop(0)
            text = future.result()
            choice = intent(text)
            self.emit("decoded", request=request, text=text, action=choice)
            self.commit("immediate", request, choice)
            if edge == self.last and "guard" not in self.sent:
                self.draft = (request, choice)
                self.emit("draft", request=request, action=choice)
            elif "guard" not in self.sent:
                self.emit("stale", request=request)
        if self.draft and (self.frame - self.last) * FRAME_MS >= GUARD:
            self.commit("guard", *self.draft)
            self.draft = None

    def accept(self, pcm):
        if len(pcm) != 1024:
            raise ValueError("Expected one 32 ms frame")
        self.frame += 1
        self.bytes.extend(pcm)
        samples = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768
        window = np.concatenate([self.left, samples])
        self.left = samples[-64:]
        out, self.h, self.c = self.engine.vad.run(
            None, {"input": window[None, :], "h": self.h, "c": self.c}
        )
        voiced = out.item() >= 0.5
        if voiced:
            if self.draft:
                self.emit("revoke", request=self.draft[0])
                self.draft = None
            self.ready = True
            self.last = self.frame
        if voiced != self.in_speech:
            self.emit("voice" if voiced else "quiet")
            self.in_speech = voiced
        if self.ready and (self.frame - self.last) * FRAME_MS >= EARLY:
            self.ready = False
            self.emit("decode", request=self.frame, edge=self.last)
            self.queue.append(
                (
                    self.frame,
                    self.work.submit(self.engine.transcribe, bytes(self.bytes)),
                    self.last,
                )
            )
        self.collect()

    def finish(self):
        self.work.shutdown(wait=True)
        self.collect()
