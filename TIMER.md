# Halfbeat · Original timer study

[Hear the same ride booked two ways](https://aliiqbal24.github.io/halfbeat-lab/reference.html) · [Watch the film](https://aliiqbal24.github.io/halfbeat-lab/demo.mp4) · [English transcript](captions.vtt) · [Experiment data](vad.json) · [Run the tests](src/test.cjs)

A caller asks for a ride on Tuesday, pauses, then corrects herself to Thursday. A booking agent can transcribe every word correctly and still send the car on Tuesday.

Halfbeat is a local regression suite for one question. **When does a voice agent act before the speaker has finished?** Start with **Hear the call**, then **Hear agent input**. Use **Wait longer** and inspect the decision again. Pick a tile in the matrix to investigate another turn.

## What the prototype found

Six English requests × three synthetic voices × (three endings × four gaps + one control) gives 234 scripted turns. Each of the 18 openings is reused across 13 variants. A correction changes the day, a cancellation withdraws permission, and a neutral continuation leaves the booking alone. No real calls, identities or booking tools are involved.

| Silence threshold | Wrong bookings | Correct actions | Additional timer delay on a finished request |
| --- | ---: | ---: | ---: |
| 500 ms | 108 | 126 | — |
| 1,100 ms | 36 | 198 | 600 ms |
| 1,750 ms | 0 | 234 | 1,250 ms |

These counts come from the **simulated rule with Silero-measured pauses**. We ran Whisper tiny.en and small.en locally. Their transcripts differ but both models give the same counts with this intentionally simple weekday parser at these settings. No case at these three thresholds triggered manual review or an unwanted hold. A hold requested by the caller is a correct action.

The 72 fewer wrong bookings at 1,100 ms reflect the chosen gaps, language and balanced test design. They cannot estimate real incidence, accessibility outcomes or product accuracy. This earlier timer comparison excludes recognition, network and tool latency. Waiting longer is costly. Service designers can also test reversible drafts and ask for confirmation before dispatch.

## First study · Import reported actions

Use a sandbox without external tools or live bookings. Node 22 or later is sufficient. The harness emits 234 complete WAVs with neutral filenames. Your adapter should stream each one at its native pace, **append silence** for the tested timeout and capture the first irreversible booking. If no action fires, report a deliberate hold or an unresolved case. Do not let the tested system see the fixture labels.

```sh
node --test src/test.cjs
node src/replay.cjs emit calls
node src/replay.cjs reference tiny.en 500 > baseline.json
node src/replay.cjs score baseline.json > results.json
python3 -m http.server --bind 127.0.0.1 8080
```

Open http://127.0.0.1:8080. To score another system, replace baseline.json with an array of 234 objects. Each object contains a path from calls/manifest.json and an action such as `{"path":"clip-001.wav","action":"Thursday"}`. Actions are full English weekday names, `hold`, or `review`. Missing, duplicate and unexpected actions fail validation. The scorer reports the actual wrong commitments separately from deferrals and unnecessary holds. Review the exceptions before setting a release threshold.

## Reproduce the first study

The static app reads [precomputed evidence](recordings.js). It recomputes the policy and all 234 grades in JavaScript as the slider moves. It never requests microphone access. Serving the folder locally keeps the demo on your device.

1. The source clips are synthetic Kokoro v1.0 audio. [generate.py](src/generate.py) shows the original scripts, voices and amplitude trimming. The checked-in clips are the reference inputs. To synthesize a new set, supply the ONNX model and voices in MODEL_HOME and install FFmpeg. New generations can differ.
2. [detect.py](src/detect.py) runs the Silero VAD bundled with faster-whisper on 16 kHz PCM, saving speech spans in samples. It examines the gap spanning the known midpoint of the injected pause. This isolates that one boundary. Internal pauses, overlapping voices and multiple corrections are outside the experiment. For example, the first 900 ms gap produces 960 ms of detected silence.
3. [bench.py](src/bench.py) decodes each opening and full call independently on CPU with greedy English decoding, no previous context and fixed edge padding. [Tiny](tiny.en.json) and [small](small.en.json) outputs are kept verbatim apart from surrounding whitespace. No model or API key ships in the demo.
4. If the measured silence meets or exceeds the chosen timeout, the policy reads the opening transcript. Otherwise it reads the full transcript. These are two recorded inputs, not a streaming ASR service. The [decision rule](engine.js) uses cancellation language first, then the last named weekday, otherwise review. Only the evaluator sees the expected label. The timeline's action marker is a policy illustration.
5. Rebuild in a fresh checkout with Python 3.11 and the pinned dependencies below. Model downloads are required only to recompute the inference passes. With only the standard library, you can rebuild the browser data from existing receipts.

```sh
python -m pip install -r requirements.txt
python src/detect.py
python src/bench.py tiny.en
python src/bench.py small.en
python src/bundle.py
node --test src/test.cjs
```

## Scope and next study

Start with an appointment team's staging environment. Compare its baseline against a candidate release on the same recordings. Ask a service operator to inspect the disagreements, then validate on consented, representative calls with separate language, background-noise and speaking-rate slices. Check both tail latency and incorrect commitments. Synthetic speech alone cannot establish fairness. A practical next step is a paid private integration for teams that need regression reports in their deployment pipeline.

Speech generation uses [Kokoro ONNX](https://github.com/thewh1teagle/kokoro-onnx). Recognition and speech activity use [faster-whisper](https://github.com/SYSTRAN/faster-whisper). Manrope, Fraunces and IBM Plex Mono are bundled with their SIL OFL licenses. [Endpointing background](https://developers.deepgram.com/docs/endpointing/) explains the silence timer concept. The reference booking rule belongs to this project and does not benchmark a commercial provider.
