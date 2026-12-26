# Replay a dispatch before release

The [browser](https://aliiqbal24.github.io/halfbeat-lab/) plays a fixed study. This directory contains an offline harness for a team's own trusted staging code. Use a disposable environment without credentials, live booking tools or customer data.

## Check a proposed change

[Compare 90 settings](https://aliiqbal24.github.io/halfbeat-lab/release.html) against an example wait budget, or [run the two release checks](RELEASE.md) locally. The replay holds the recorded recognition schedule fixed. Use the callback below for a fresh test.

## Start with a known failure

```sh
python bridge.py check example --case 1
```

The [example](example/001.json) is a separate run of the [sample adapter](sample.py). Its local model issued a Tuesday booking at 2.688 s and a Thursday booking at 5.088 s. The first action was wrong. The verifier exits with code 1. CPU load changes the timing, so the example timestamps differ from the main study.

## Connect your own code

Place a trusted Python module alongside bridge.py. Supply an `open_call(tool)` function which returns a fresh object with two methods.

- `accept(pcm)` receives one 1,024-byte frame every 32 ms. The format is signed 16-bit little-endian mono at 16 kHz. Queue slow processing and return promptly.
- `finish()` drains any pending processing and waits for callback threads before returning. The harness appends two seconds of trailing audio and rounds up to a whole frame.
- Substitute `tool("Thursday")` for an irreversible booking, passing the actual weekday in English with initial capital. The callback takes only an action. The harness records the current frame and elapsed time on its monotonic clock. Keep drafts inside the agent. A final refusal can call `tool("hold")`. An unresolved case can call `tool("review")`.

```sh
python bridge.py capture my-run --adapter my_agent:open_call --case 1 3 5 9 11
python bridge.py check my-run --case 1 3 5 9 11
```

Use a new output directory for each run. Omit `--case` on both commands for the full 144. The harness checks filenames, audio hashes, monotonic arrivals and whether each action time is possible given the frames delivered. It grades the earliest actual booking. A hold cannot hide a later dispatch. Missing calls, reviews, unexpected holds, wrong bookings and multiple final actions fail the check. Inspect delivery jitter separately. Slow blocking adapters may miss the frame schedule.

The adapter receives no expected labels or filenames. It runs as trusted local code in the same process and must honestly replace every real action with the mock callback. This is a debugging tool. It does not sandbox untrusted code or attest that a trace was never changed.

## Reproduce the CPU study

A standard-library audit checks both studies and regenerates the browser bundle from [small.en](proof/) and [tiny.en](faster/) transcripts and event logs.

```sh
python -m unittest -v test_timing
python audit.py --tiny --bundle
```

To rerun inference, use a fresh Python 3.12 environment with the dependencies below. The model loader uses only the local cache. The two optional model downloads are needed once if the cache is empty.

```sh
python -m pip install -r requirements.txt
hf download Systran/faster-whisper-small.en --revision d1d751a5f8271d482d14ca55d9e2deeebbae577f
hf download Systran/faster-whisper-tiny.en --revision 0d3d19a32d3338f10357c0889762bd8d64bbdeba
python crosscheck.py --model small.en --case 1 3 11 21 82
python crosscheck.py --model tiny.en --case 1 3 11 21 82
python replay.py --model small.en --workers 4 --out new-small
python replay.py --model tiny.en --workers 4 --out new-tiny
python -c "from audit import audit, HOME; print(audit(HOME/'new-small')['stats'])"
python -c "from audit import audit, HOME; print(audit(HOME/'new-tiny')['stats'])"
```

The reference agent pins the two model revisions explicitly. The recorded runs used AMD Ryzen 9 9900X Linux, four concurrent workers with two inference threads each, CPU int8, greedy English decoding, no previous-text conditioning, no external service and no GPU. Run the models sequentially to match the procedure. The verifier recomputes the policy from the new event times. Machine speed and load may change the outcome. To compare the stored prefix transcripts and voice changes without repeating the real-time schedule, omit `--case` from both crosscheck commands.

## How the test works

- Four synthetic voices read three original requests. Each recording has six endings with and without deterministic uniform background noise. The six include a finished request, unchanged continuation, cancellation, correction, late correction and double correction. There are 12 distinct opening recordings and 144 matched calls. The script declares intended actions separately.
- The agent receives 512 samples per frame. Silero retains recurrent state and the previous 64 samples. A voice probability of at least 0.5 counts as activity. After 16 quiet frames the agent sends only the cumulative audio it has received to a single asynchronous Whisper worker. It continues listening while recognition runs. Each new endpoint decodes a longer prefix. This is repeated prefix inference using a batch recognizer.
- Immediate dispatch takes the first decoded action. The guard discards an interrupted result, revokes a draft on resumed speech and releases only after at least 35 quiet frames. The advertised 500 and 1,100 ms targets round to 512 and 1,120 ms on this clock. Both policies share the same recognition pass. The mock tools record their first dispatch, cancellation or review.
- `events[].us` gives microseconds from stream start, and `frame` counts frames already delivered. Each `ticks` value is the delay in microseconds after the corresponding frame deadline. A `request` points to the last audio frame sent for recognition. A `decoded` timestamp records when a result was collected, including queuing, inference and sampling. An endpoint ending in speech is never guessed from fixture metadata.
- The final transcript control applies the same intent rule to the last available transcription. The classifier takes the last English weekday unless it recognizes cancellation language. It is deliberately narrow. Noise is a reproducible signal perturbation, far simpler than a real phone line. No recording was obtained from a caller.
- The checked-in WAVs are the reference audio. Optional [regeneration](say.py) uses the original scripts, FFmpeg and Kokoro v1.0 ONNX with its voices file in MODEL_HOME. Use a separate environment with kokoro-onnx 0.6.1. Regeneration can change samples and invalidate stored hashes, so work in a copy.
