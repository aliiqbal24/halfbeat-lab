# Fresh calls for a fixed candidate

26 December 2026. This local protocol, script inventory, labels and existing agent/intent source were frozen before generating these clips or running recognition. The accompanying checksum file makes later drift detectable. It is not a public registration or a trusted timestamp.

## Question and decision

On the earlier 144 synthetic calls, waiting 51 quiet frames appeared to clear a 1,700 ms budget with no wrong decisions in a retrospective calculation. Here we measure **tiny.en at exactly 51 frames** against the original 35 frames on new calls. We will not change a model, script, label, threshold or budget after seeing a result.

The candidate clears this check only if all 128 first decisions are correct, every case has exactly one terminal action per policy and the 95th percentile wait across 32 finished requests is at most **1,700 ms**. The earlier 1,200 ms example limit is secondary. These are illustrative engineering requirements, not validated service levels. An unresolved, missing or extra action, an unintended refusal, or a wrong booking fails the absolute check. Compare both policies against both limits. No pass here authorizes deployment.

## Frozen fixtures

[design.py](design.py) defines the literal phrases, memberships, timings and labels before any audio was made. All are new synthetic English scripts. The voice IDs and speed factors are af_sarah 1.04, am_eric 0.94, bf_lily 1.09 and bm_daniel 0.98. No recordings from people, background noise, calls to providers, customer tools or live dispatch.

Each voice reads the same 32 recipes. Reuse each spoken segment exactly within that voice.

- Eight standalone requests with no continuation. These are the only latency controls.
- Four openings with a specified correction or cancellation after each of 310, 1,280, 1,850 and 3,200 ms of inserted silence. Compare within each gap and opening. These 64 trials include three weekday corrections per cancellation.
- Eight purposeful challenges per voice. Include explicit negation, a split cancellation, an implicit refusal, a cancellation after 4,250 ms, multiple changes and unchanged continuations. “Hold” means the caller no longer wants any booking. Every intended weekday reflects the last affirmative request, even when an excluded day is mentioned last.

Use Kokoro ONNX v1.0, US or British English by preset, FFmpeg to 16 kHz signed mono PCM, trim each edge to the first and last sample of absolute amplitude above 200, no normalization. Add 256 ms of leading silence and 2,000 ms trailing, round up to whole 32 ms frames. Inserted silence is not the measured detector gap. The agent gets only PCM. The same eight openings, 32 recipes and four voices recur. This is a stress test, not 128 independent people or a field-rate estimate.

## Run once

One CPU run, three parallel local workers. Each preloads one pinned tiny.en decoder and warms it with one second of silence. Shuffle the job list once with Python 3.12 Random(20261226). Each worker uses the existing Silero detector and an asynchronous, greedy two-thread int8 English Whisper decoder. Use agent.py and intent.py unchanged from the original recorded study. Do not pool prior call state. Stream 512 signed samples at a time at 32 ms intervals against a monotonic clock. Submit each cumulative prefix after 16 quiet frames. The two mock tools consume the same results, not separately timed ASR runs.

Both guards drop outdated results and withdraw drafts when speech resumes. Apply voice changes before collecting an answer on the same frame. Release at the first available result with at least 35 or 51 quiet frames since the last speech-positive frame for that prefix. Keep only the first action for each policy. No later action can repair it. Continue to the end, drain pending work and log delivery lag, result times and actual tool timestamps. Preserve all failures without dropping calls. A technical interruption may be resumed on missing cases only, with written disclosure. No selective retries or listening-based editing.

## Measurements

- Count correct actions, wrong bookings, unwanted holds and unresolved cases separately. A wrong booking is an actual weekday other than the target, including any weekday after a cancellation. Report paired changes in both directions and cases where both fail. Report counts by group and matched gap. Apply the frozen classifier to each final decoded prefix separately as a diagnostic. This is not an independent assessment of word accuracy.
- Also apply the same classifier to the full written script to distinguish limitations of the rule itself from language or audio effects. A wrong script result demonstrates a rule limitation. A discrepancy between text sources cannot by itself diagnose recognition versus endpointing.
- For finished controls only, time from the nominal end of the final detector-positive audio frame to the actual mock decision, including any processing after the final delivery. Missing decisions imply infinite wait and fail the check. Use ordinary median and nearest-rank p95 (31st sorted value of 32). Give median paired change in wait. Summarize maximum frame delay, total decoder drain after the last delivery and any active cases affected by end-of-stream work.
- No significance tests, no additional candidate search and no tuning after results. This design deliberately includes pauses longer than either fixed threshold and difficult semantics. A caller can change a request after a legitimate dispatch. The evaluation convention requires the final intended action, which a product may instead support through confirmation or amendable bookings.
