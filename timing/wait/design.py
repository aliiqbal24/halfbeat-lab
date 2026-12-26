"""Fixed before synthesizing any of this check's calls. The agent receives PCM only."""

from pathlib import Path
import wave

HERE = Path(__file__).resolve().parent
VOICES = (("af_sarah", 1.04), ("am_eric", 0.94), ("bf_lily", 1.09), ("bm_daniel", 0.98))
BASE = (
    ("Monday", "A taxi for Monday morning, please."),
    ("Wednesday", "Could someone collect me on Wednesday?"),
    ("Sunday", "I'll need a lift this Sunday."),
    ("Thursday", "Thursday would be best for the pickup."),
    ("Tuesday", "Please arrange my trip for Tuesday."),
    ("Saturday", "Put me down for Saturday afternoon."),
    ("Friday", "For the return ride, let's go with Friday."),
    ("Monday", "I'd like to travel next Monday."),
)
CHANGES = (
    ("Saturday", "Actually, switch that to Saturday."),
    ("Friday", "Sorry, Friday suits me better."),
    ("hold", "On second thought, cancel that pickup."),
    ("Tuesday", "Tuesday instead, please."),
)
GAPS = (310, 1280, 1850, 3200)
# Opening index, intended action, semantic tag, [(extra gap in ms, segment), ...].
EXTRA = (
    (0, "Saturday", "excluded day", ((930, "Make it Saturday, not Monday."),)),
    (4, "Wednesday", "negative then correction",
     ((830, "Don't book Tuesday."), (540, "Book it for Wednesday instead."))),
    (5, "hold", "split cancellation", ((990, "Actually, don't"), (1170, "send anyone."))),
    (6, "hold", "implicit cancellation", ((1490, "I've found another ride. Leave it off the schedule."),)),
    (7, "hold", "very late cancellation", ((4250, "Never mind, I won't need the ride."),)),
    (5, "Thursday", "second correction", ((610, "Move it to Wednesday."), (2060, "Sorry, Thursday is final."))),
    (2, "Sunday", "same day", ((2410, "The front entrance is fine."),)),
    (1, "Wednesday", "declined alternative", ((440, "No, not Friday. Wednesday is right."),)),
)
SEED = 20261226


def recipes():
    tests = [(i, "finished", "finished", d, ()) for i, (d, _) in enumerate(BASE)]
    for i, (d, change) in enumerate(CHANGES):
        for gap in GAPS:
            tests.append((i, "matched", "cancellation" if d == "hold" else "correction",
                          d, ((gap, change),)))
    for i, d, tag, segments in EXTRA:
        tests.append((i, "challenge", tag, d, segments))
    return tests


def phrases():
    text = [s for _, s in BASE]
    for _, _, _, _, segments in recipes():
        for _, words in segments:
            if words not in text:
                text.append(words)
    return text


def catalog():
    lines = phrases()
    rows = []
    for j, (name, rate) in enumerate(VOICES):
        for i, group, tag, target, tail in recipes():
            parts = [(256, BASE[i][1]), *tail]
            rows.append(dict(
                case=len(rows)+1, voice=name, speed=rate, group=group, tag=tag,
                start=i, target=target,
                parts=[dict(gap=gap, words=words, clip=f"{j}-{lines.index(words):02d}.wav")
                       for gap, words in parts]))
    return rows


def pcm(row, base=HERE / "clips"):
    out = bytearray()
    for p in row["parts"]:
        out.extend(bytes(32 * p["gap"]))
        with wave.open(str(base / p["clip"]), "rb") as wav:
            if wav.getparams()[:3] != (1, 2, 16000):
                raise ValueError("Expected mono, 16-bit, 16 kHz")
            fragment = wav.readframes(wav.getnframes())
            if not fragment or len(fragment) != 2 * wav.getnframes():
                raise ValueError("Incomplete fragment")
            out.extend(fragment)
    out.extend(bytes(64000))
    out.extend(bytes(-len(out) % 1024))
    return bytes(out)
