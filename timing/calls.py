"""The reference script and evaluation labels stay on the harness side."""

from pathlib import Path

HOME = Path(__file__).resolve().parent
VOICES = (
    ("af_bella", 1.0),
    ("am_adam", 1.12),
    ("bf_isabella", 0.93),
    ("bm_george", 1.02),
)
SCRIPTS = (
    (
        "Tuesday",
        "Thursday",
        "Friday",
        "Send a car on Tuesday.",
        "Sorry, I need Thursday.",
        "Wait, cancel the ride.",
        "The usual entrance.",
        "Actually, Friday works best.",
    ),
    (
        "Saturday",
        "Monday",
        "Wednesday",
        "Can I get a ride for Saturday?",
        "No, make that Monday.",
        "Never mind, please cancel.",
        "Thanks so much.",
        "Sorry, change it to Wednesday.",
    ),
    (
        "Friday",
        "Sunday",
        "Tuesday",
        "Please pick me up on Friday.",
        "I meant Sunday.",
        "Do not book a car.",
        "I will be outside.",
        "One more change. Tuesday, please.",
    ),
)

import struct
import wave

# Each value is an extra gap in milliseconds followed by an utterance index.
EXTENSIONS = {
    "change": [(875, 1)],
    "cancel": [(760, 2)],
    "finished": [],
    "same": [(860, 3)],
    "late": [(1500, 1)],
    "twice": [(775, 1), (825, 4)],
}


def catalog():
    rows = []
    for j, (name, speed) in enumerate(VOICES):
        for i, (start, end, last, *texts) in enumerate(SCRIPTS):
            for kind, extra in EXTENSIONS.items():
                for noisy in (False, True):
                    key = f"{i}{j}"
                    chunks = [(256, 0)] + extra
                    want = {
                        "change": end,
                        "cancel": "hold",
                        "finished": start,
                        "same": start,
                        "late": end,
                        "twice": last,
                    }[kind]
                    rows.append(
                        {
                            "case": len(rows) + 1,
                            "voice": name,
                            "speed": speed,
                            "scenario": i,
                            "kind": kind,
                            "noise": noisy,
                            "target": want,
                            "parts": [
                                {
                                    "file": f"{key}-{part}",
                                    "gap": ms,
                                    "said": texts[part],
                                }
                                for ms, part in chunks
                            ],
                        }
                    )
    return rows


def audio(row):
    """16 kHz, signed little-endian mono. The harness alone sees components."""
    out = bytearray()
    for part in row["parts"]:
        out.extend(bytes(part["gap"] * 32))
        with wave.open(str(HOME / "voice" / (part["file"] + ".wav")), "rb") as f:
            if (f.getframerate(), f.getnchannels(), f.getsampwidth()) != (16000, 1, 2):
                raise ValueError("Expected 16 kHz PCM16 mono")
            out.extend(f.readframes(f.getnframes()))
    out.extend(bytes(2000 * 32))
    out.extend(bytes(-len(out) % 1024))
    if row["noise"]:
        # Reproducible uniform noise (+/- 768 PCM counts). Same samples in the browser.
        x = 1
        for pos, (v,) in enumerate(struct.iter_unpack("<h", out)):
            x = (1664525 * x + 1013904223) & 0xFFFFFFFF
            delta = ((x >> 16) * 1536 >> 16) - 768
            struct.pack_into("<h", out, pos * 2, max(-32768, min(32767, v + delta)))
    return bytes(out)
