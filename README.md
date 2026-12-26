# Halfbeat

[Watch the film](https://aliiqbal24.github.io/halfbeat-lab/story.mp4) · [Transcript](story.txt) · [Replay both decisions](https://aliiqbal24.github.io/halfbeat-lab/) · [Inspect a timed receipt](timing/proof/001.json) · [Test an agent](timing/README.md) · [Original timer study](TIMER.md)

A caller requests a car for Tuesday. A pause. “Sorry, I need Thursday.” A voice agent can get the final request right while an earlier booking has already gone through.

**Halfbeat records the instant a scheduling agent calls a mock dispatch tool.** It preserves the first booking even if a later correction makes the transcript look perfect. Teams can test changes in staging before anyone calls a real customer or sends a car.

## Try three calls

1. **001.** Play the call and then hear the first input alone. Open the evidence. The caller resumed speaking during recognition. One sandbox accepted the stale result and booked Tuesday. The other waited for the updated request.
2. **009.** Choose “Show a late miss.” A 1.5-second pause defeats both policies. Even the guarded agent committed before the correction.
3. **021.** Use “Compare call 021” under Results. Switch between small.en and tiny.en. Both models ultimately hear Monday. The faster model committed Saturday before the speaker could correct it.

## Would you release the faster model?

[Try the release test](https://aliiqbal24.github.io/halfbeat-lab/release.html). Aim for zero wrong actions across the 144 synthetic calls and a wait of at most 1.2 seconds for 95% of the 24 finished requests. Neither recorded system passes. Vary the minimum silence from 16 to 60 frames. The replay finds **no setting that clears both limits** for either model. Relaxing the example wait budget to 1.7 seconds admits two candidates on tiny.en.

Try it from the repository root with Python 3.11 or later. Run each command separately.

```sh
python3 timing/release.py                            # exits 1, hold
python3 timing/release.py --frames 51 --budget 1700  # exits 0, passes in replay
```

The replay reuses recorded speech boundaries and recognition timing. The wait limits are examples. Inspect [the calculation, its assumptions and the timing bounds](timing/RELEASE.md) before trying your own limits. Test any proposed release on fresh calls.

### What happened on 128 new calls?

[Try the new cases](https://aliiqbal24.github.io/halfbeat-lab/fresh.html) · [Watch the follow-up · 54 seconds](fresh.mp4) · [Transcript](fresh.txt) · [Verify the result](timing/wait/README.md)

**Hold the release.** We froze the candidate and the new test design before generating new audio. We ran both policies on the same live stream of speech recognition results. A 512 ms longer guard fixed 17 decisions and broke none in this set. It still made 48 wrong bookings and four unnecessary holds. The 95th percentile wait on 32 finished requests rose from 1,121 ms to 1,633 ms.

Hear [010](https://aliiqbal24.github.io/halfbeat-lab/fresh.html#call-010) and [011](https://aliiqbal24.github.io/halfbeat-lab/fresh.html#call-011) together. Adding 570 ms of silence flips the new guard from Saturday to Monday. In [025](https://aliiqbal24.github.io/halfbeat-lab/fresh.html#call-025), the rule books Monday even with the exact written request for Saturday. Spending more time on the same rule cannot repair that mistake.

Run `python3 timing/wait/audit.py` for the evidence or add `--gate` for a failing release check. Run `python3 -m unittest discover -s timing/wait` separately. The 128 fresh calls are targeted stress cases. Keep their results separate from the first 144 calls. The follow-up film reconstructs three synthetic calls with their logged timestamps, Kokoro narration and illustrative sound effects.

## What changed when the models disagreed?

[Explore the 21 disagreements](https://aliiqbal24.github.io/halfbeat-lab/crossing.html) and the three late corrections both systems missed. On each disagreement the opening transcripts matched. The quicker system committed before speech resumed. The slower system received its first result after detecting renewed speech. Call 033 turns on event order within one 32 ms frame.

An independent replay swaps the recorded arrival frames while holding speech boundaries, requested audio and interpreted actions fixed. That reverses all 21 disagreements. The replay uses saved results. It does not re-run speech recognition or establish how often this would happen on live calls.

Run with Python 3.11+ from the repository root. No dependencies or downloads are needed.

```sh
python3 timing/crossing.py
python3 -m unittest discover -s timing -p test_crossing.py
```

## What ran

We streamed 144 synthetic English calls through two local recognizers, each with the same two sandbox policies. Input, speech boundaries, prefix transcripts, mock tool calls and frame timings are open for inspection. The web page plays the recordings and displays captured events. No microphone, account or model is required for the demo.

| Recorded CPU run | Wrong first bookings | Wrong with guard | Wrong inferred from final text | Median added wait on finished calls |
| --- | ---: | ---: | ---: | ---: |
| Whisper small.en | 96/144 | 3/144 | 0/144 | <1 ms |
| Whisper tiny.en | 96/144 | 24/144 | 0/144 | 448 ms |

Each policy made a decision on every call. No unnecessary holds occurred. The final-text column uses the same weekday and cancellation rule on the last decoded prefix. That comparison missed all 96 initial errors in each run.

Across the 24 finished controls, the median time from the end of the last speech-positive frame to the guarded action was **1,744.4 ms with small.en** and **1,120.2 ms with tiny.en**. This includes recognition. The extra wait column measures only the difference between the policies.

The slower decoder often finished after the guard deadline. That left extra time for speech to resume. The faster decoder exposed the cost of waiting and still missed all 24 late corrections. Neither setting guarantees that a person is finished.

These are adversarially constructed examples with repeated phrases. They demonstrate a failure mode and the cost of a mitigation. They cannot estimate customer incidence or establish accessibility, fairness or commercial performance. The mock tools never book real rides. A deployment study would need consented recordings, independent labels and a channel for users to confirm ambiguous requests.

## Run locally

Use Python 3.11+ from this directory. The static demo and audit need only the standard library.

```sh
python -m http.server 8000 --bind 127.0.0.1
```

Open [the local demo](http://127.0.0.1:8000/). In a second terminal, verify the bundled studies or run a release check against the supplied intentionally bad trace.

```sh
cd timing
python -m unittest -v test_timing
python audit.py --tiny
python bridge.py check example --case 1
```

The last command exits with code 1 because the sample made a wrong first booking. [Adapter and reproduction guide](timing/README.md) · [Audio scripts](timing/calls.py) · [Agent](timing/agent.py) · [Verifier](timing/audit.py).

## Scope of the two studies

The [earlier 234-case timer lab](https://aliiqbal24.github.io/halfbeat-lab/reference.html) uses a simulated endpoint rule at a known inserted gap. Its results and pitch are kept separately. The 144-call study uses new scripts and voices, a stateful online detector and timed mock actions. The two suites have different designs and denominators.

Speech synthesis uses [Kokoro ONNX](https://github.com/thewh1teagle/kokoro-onnx). Recognition and speech detection use [faster-whisper](https://github.com/SYSTRAN/faster-whisper) with Silero. The bundled Manrope, Fraunces and IBM Plex Mono fonts include their SIL OFL notices.
