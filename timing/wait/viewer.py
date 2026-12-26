"""Embed verified results. Optionally include all audio inside a local HTML copy."""
import argparse
import base64
import json
from pathlib import Path
from audit import HERE, need, study

PAGE = HERE.parent.parent / "fresh.html"


def embed(html, tag, data):
    marker = f'<script id="{tag}" type="application/json">'
    need(html.count(marker) == 1, "template data block")
    before, body = html.split(marker)
    _, end, tail = body.partition("</script>")
    need(end, "missing end tag")
    block = json.dumps(data, separators=(",", ":"), allow_nan=False).replace("<", r"\u003c")
    return before + marker + block + end + tail


def update(html, inline=False):
    value = study()
    clips, traces = {}, {}
    if inline:
        clips = {path.name: base64.b64encode(path.read_bytes()).decode("ascii")
                 for path in sorted((HERE / "clips").glob("*.wav"))}
        traces = {int(path.stem): path.read_text()
                  for path in sorted((HERE / "receipts").glob("*.json"))}
    return embed(embed(embed(html, "study", value), "clips", clips), "traces", traces)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--update", action="store_true", help="replace the study payload in the lightweight viewer")
    group.add_argument("--offline", type=Path, help="write an additional offline copy with all the clips")
    args = parser.parse_args()
    old = PAGE.read_text()
    html = update(old, bool(args.offline))
    if args.offline:
        with args.offline.open("x") as f:
            f.write(html)
    elif args.update:
        PAGE.write_text(html)
    else:
        need(old == html, "stale study payload")
        print("Embedded results match all 128 saved calls.")
