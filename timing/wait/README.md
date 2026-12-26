# Halfbeat · A fresh test of the longer wait

[Listen to the calls](https://aliiqbal24.github.io/halfbeat-lab/fresh.html) · [Frozen plan](PROTOCOL.md) · [Scripts and labels](design.py) · [Earlier calculation](https://aliiqbal24.github.io/halfbeat-lab/release.html)

**Decision — hold the release.** In the earlier calculation, a 51-frame guard looked promising on 144 existing calls under a relaxed limit. We fixed that candidate, created a different set of examples and measured both tools against exactly the same recognition results. The longer wait fixed 17 calls and broke none. It still made 48 wrong bookings and refused four valid requests.

## Three cases explain the result

1. [010 · A pause we can catch](receipts/010.json). The caller changes Monday to Saturday after 1,280 ms of added silence. The original guard books Monday at 3.265 s. The candidate catches the correction and books Saturday at 6.881 s.
2. [011 · A longer pause](receipts/011.json). Same two clips, now separated by 1,850 ms. Both tools book Monday, although the final transcript implies Saturday.
3. [025 · A language error](receipts/025.json). The correction says “Make it Saturday, not Monday.” Both tools receive that transcript and book Monday. The frozen rule takes the last weekday, even when it was excluded.

## What was measured

One real-time CPU run on 26 December 2026. Four new synthetic English voices each read 32 recipes. Each of 128 calls was processed once by Whisper tiny.en. Both guards consumed the same speech boundaries, transcripts and completion times. Each mock tool logged one actual decision. We made no live bookings, used no customer recordings and adjusted no threshold, model, text or label after seeing results.

| Metric | 35 frames · 1,120 ms quiet | 51 frames · 1,632 ms quiet |
| --- | ---: | ---: |
| Correct first actions | 59 / 128 | 76 / 128 |
| Wrong bookings | 65 | 48 |
| Unwanted holds | 4 | 4 |
| Unresolved | 0 | 0 |
| Median wait on 32 finished controls | 1,120.239 ms | 1,632.214 ms |
| 95th percentile on those controls | 1,120.518 ms | 1,633.119 ms |

The candidate added a median **512.003 ms** per finished call, calculated on the 32 paired differences. The wait starts at the audio boundary of the last frame classified as speech. We used the 31st sorted observation for the 95th percentile. The candidate cleared the preselected 1,700 ms latency requirement but missed the 1,200 ms secondary limit. Both failed the requirement of 128 correct actions. Changing a threshold is only one possible intervention.

| Group | Correct at 35 | Correct at 51 |
| --- | ---: | ---: |
| No continuation | 32 / 32 | 32 / 32 |
| 310 ms before edit | 16 / 16 | 16 / 16 |
| 1,280 ms before edit | 0 / 16 | 16 / 16 |
| 1,850 ms before edit | 0 / 16 | 0 / 16 |
| 3,200 ms before edit | 0 / 16 | 0 / 16 |
| Language and timing challenges | 11 / 32 | 12 / 32 |

The four gap groups reuse the same recordings. The pauses are inserted durations, which can differ from the detector's quiet interval. The extra gain in the challenge group came from [091](receipts/091.json), a split cancellation.

The two tools got the same 59 calls right and the same 52 wrong. Of those 52 failures, 40 had the correct action when the final transcript alone was scored. For the other 12, the rule failed even on the full written script. The final transcript and written script produced the same **actions** on every call. This is not a word accuracy claim.

The longest frame delivery lag was 4.493 ms. We included time spent draining queued work after the final frame. Across all calls the finish step took 13.337 ms in total, at most 2.190 ms on a single call. No new recognition result arrived during that drain. No call was dropped or repeated.

**Limits.** This is one deliberately adversarial synthetic study with repeated phrases and a narrow weekday rule. Some callers change their mind after a reasonable booking. The strict test scores the first irreversible action against the final request. A service might instead allow changes or ask for confirmation. Neither alternative was tested. The findings say nothing about failure frequency in a real fleet or the value of a particular wait for other systems.

## Verify without a model

Use Python 3.11 or later from the source root. Everything below runs offline.

```sh
python3 timing/wait/audit.py
python3 timing/wait/viewer.py
python3 -m unittest discover -s timing/wait
python3 timing/wait/audit.py --json > fresh-results.json
python3 timing/wait/audit.py --gate
```

The last command intentionally exits **1** because the candidate failed. Invalid evidence exits 2. The verifier checks the protocol and source checksums, all 92 voice clips and 128 saved receipts, reconstructs every input and recomputes tool choices and timing from the recorded events. The inference itself is not run by this check. Checksums detect local drift. They are neither a public timestamp nor independent proof of when the study was designed. The manifest for the frozen inputs is [FROZEN.sha256](FROZEN.sha256).

Use the included **fresh-offline.html** in the reproduction kit to hear the calls without a server. In a source checkout, open a lightweight copy via `python3 -m http.server 8000 --bind 127.0.0.1` and visit [the local viewer](http://127.0.0.1:8000/fresh.html). Alternatively build the same self-contained audio page with `python3 timing/wait/viewer.py --offline fresh-offline.html` using a new output filename.

## Optional independent run

The original run used Linux on an AMD Ryzen 9 9900X with three local workers and two decoder threads each. Use a fresh Python 3.12 environment with [pinned dependencies](../requirements.txt). The optional setup below needs network access if dependencies or models are absent. Actual inference uses the local cache and CPU only.

```sh
python -m pip install -r timing/requirements.txt
hf download Systran/faster-whisper-tiny.en --revision 0d3d19a32d3338f10357c0889762bd8d64bbdeba
python timing/wait/run.py separate-run
python timing/wait/audit.py --folder separate-run
```

Use a new destination for every run. Scheduling and recognition can vary by machine. [run.py](run.py) extends the original [agent](../agent.py) with a second isolated mock tool. The [weekday rule](../intent.py) is unchanged. Each audio frame is 32 ms. A prefix enters the shared decoder after 16 quiet frames. The agent discards old answers when speech resumes and cancels any pending draft before collecting results on that frame.

The released WAVs are the reference. Optional synthesis uses [Kokoro ONNX](https://github.com/thewh1teagle/kokoro-onnx) 0.6.1 with ONNX Runtime 1.31.1, Kokoro v1.0, and FFmpeg 9.0.2. In a separate environment, set MODEL_HOME to the directory with kokoro-v1.0.onnx and voices-v1.0.bin, then run `python timing/wait/synthesize.py separate-clips`. Regeneration can change samples. Model weights and voice packs are not included. Bundled Manrope, Fraunces and IBM Plex Mono fonts include their SIL OFL notices.
