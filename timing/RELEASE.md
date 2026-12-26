# Would you ship it?

[Try the release test](https://aliiqbal24.github.io/halfbeat-lab/release.html) · [Hear the calls](https://aliiqbal24.github.io/halfbeat-lab/) · [Run a staging agent](README.md)

Suppose a dispatcher requires **zero wrong bookings across these 144 synthetic calls** and **95% of finished requests handled within 1.2 seconds**. Neither recorded system clears both limits. Changing the minimum silence alone fails across all 90 model and wait combinations we checked.

Both limits are examples. A team would choose its own limits before testing fresh calls.

## Try two decisions

From the repository root, with Python 3.11 or later, run these commands separately. They use the standard library and the bundled audio and logs.

```sh
python3 timing/release.py
```

**Exit 1.** At the recorded 35 quiet frames, tiny.en met the wait limit but booked the wrong day on all 24 late changes. Small.en missed three and exceeded the wait limit. The report marks the selected setting with an arrow.

```sh
python3 timing/release.py --frames 51 --budget 1700
```

**Exit 0 in replay.** If the team allowed 1.7 seconds, tiny.en could clear these examples by waiting at least 51 quiet frames. The two changes matter independently. Keeping 1.2 seconds blocks this candidate. Keeping 35 frames fails even with 1.7 seconds. The looser limit is a sensitivity check. It offers no evidence that a caller would tolerate the wait.

## What the check found

| Recognizer | Quiet frames | Minimum silence | Wrong of 144 | 95th percentile wait on 24 finished calls |
| --- | ---: | ---: | ---: | ---: |
| tiny.en | 35 measured | 1,120 ms | 24 | 1,120.365 ms |
| tiny.en | 32 replayed | 1,024 ms | 24 | 1,024.071–1,056.091 ms |
| tiny.en | 51 replayed | 1,632 ms | 0 | 1,632.071–1,664.071 ms |
| small.en | 35 measured | 1,120 ms | 3 | 2,944.333 ms |
| small.en | 51 replayed | 1,632 ms | 0 | 2,944.313–2,944.410 ms |

At 32 quiet frames, tiny.en would give exactly the same 144 answers as at 35. It would act **three frames earlier on all 24 finished controls**, about 96 ms sooner. That helps speed without fixing the late changes. The first setting with zero mistakes is 51 frames for both models. Only tiny.en at 51 or 52 frames fits the looser example. At 53 frames its estimated delay spans the limit, so the check withholds a pass.

A practical next test is to ask for confirmation on ambiguous requests and measure the extra turn, missed corrections and unnecessary confirmations on new examples. The current data cannot tell us how common these pauses are in traffic or how often a caller would confirm.

## Reproduce the calculation

```sh
python3 timing/release.py --model small.en --frames 35 --budget 1200
python3 timing/release.py --report > settings.json
python3 -m unittest discover -s timing
```

- The first command intentionally exits 1. The second exports all settings in microseconds, with wrong case numbers and minimum and maximum shifts in decision frames on finished calls, relative to 35 frames. The tests check the viewer against that calculation. Use `--refresh-page` only to update the embedded data after a reviewed change.
- Each recognizer has 45 settings, from 16 to 60 quiet frames at 32 ms each. Every setting keeps the same requests, speech boundaries, recognized actions and result times. **Even 16 frames rejects stale results.** Immediate dispatch in the main study accepts the first result regardless of renewed speech.
- [The verifier](crossing.py) reconstructs the audio hashes, schedules and labels. [The release check](release.py) walks the saved frames in order. Speech resuming in a frame invalidates an old draft before a result in that frame can commit. At 35 frames this reproduces all 288 recorded actions, request IDs and commit frames.
- The wait clock starts at the audio boundary of the final speech-positive frame. It includes recognition. At 35 frames we use the observed action time. For other settings, the lower bound is the later of result availability and delivery of the eligible frame. The upper bound is the next frame delivery, or the recorded end of processing for the final frame. This preserves decoder work after audio delivery ends. The interval assumes the same processing schedule and measures timing uncertainty within a frame. It is not a confidence interval.
- Sort the waits for the 24 finished controls and take the 23rd value. For replayed settings, apply that rule to each end of the interval. The selected setting passes only if all actions are correct and the unrounded upper bound meets the limit. Exit 1 covers a miss or uncertainty. Invalid receipts or arguments produce exit 2.
- The check reads a fixed study with 12 distinct opening recordings and deliberately difficult corrections. It does not run a new recognizer, deploy an agent or predict field performance. Use the [callback harness](README.md) for a separate local integration test. Keep live booking tools disconnected.

## Did the best replay setting work again?

[Listen to the new calls](https://aliiqbal24.github.io/halfbeat-lab/fresh.html) · [Audit the recorded test](wait/README.md)

We selected tiny.en at 51 frames, kept the 1.7 s example limit and fixed the next test before generating its audio. On 128 fresh synthetic requests it missed 52 first decisions. The earlier passing exit code refers only to the replay. Use `python3 timing/wait/audit.py --gate` for the new recording. It exits 1.
