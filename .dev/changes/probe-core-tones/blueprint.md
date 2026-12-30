# Architecture Blueprint: probe-core-tones

## Design Summary
`Sine` fills one 4 800-sample table at construction from the formula it uses today and then only reads it, so a tone costs a table read instead of a `StrictMath.sin` call. The rest of the change adds tests for paths the PR #3 reports found untested, two profile refusals, and two text fixes in change 1's folder. A listener hears the same samples.

## File Blueprint

### Files to CREATE
| File | Purpose | Phase |
|------|---------|-------|
| `probe/core/src/test/kotlin/quietnook/probe/core/SineTableTest.kt` | Table equals the direct formula; long run and reset; refusal | 1 |
| `.dev/changes/probe-core-tones/measure.md` | The CPU program and the before and after figures | 1 |

### Files to MODIFY
| File | Modifications | Phase |
|------|---------------|-------|
| `probe/core/src/main/kotlin/quietnook/probe/core/signal/Sine.kt` | `TABLE_FRAMES = 4_800`; `require` that the tone completes a whole number of cycles in the table; `FloatArray(TABLE_FRAMES)` filled in `init` with `(amplitude * StrictMath.sin(2π · frac(k · f / sr))).toFloat()` for k in 0 until 4 800; an `Int` index that wraps at 4 800 replaces the `Long` frame; `reset()` sets it to 0; `render` reads the table only | 1 |
| `probe/core/src/main/kotlin/quietnook/probe/core/ProbeProfile.kt` | `require(peakCeilingDbfs <= 0.0)` and `require(levelFloorDb < levelTopDb)` | 2 |
| `probe/core/src/test/kotlin/quietnook/probe/core/TestSignals.kt` | `directSine(f, sr, frame)`, the formula of change 1; `assertAllocationJvmFlags()`, the two flag assertions moved from `RenderAllocationTest` | 1, 2 |
| `probe/core/src/test/kotlin/quietnook/probe/core/RenderAllocationTest.kt` | New test `waitingRoomStartAndCutAllocateNothing`; the reviewer's burst added to `script`; the flag assertions call the shared helper | 2 |
| `probe/core/src/test/kotlin/quietnook/probe/core/RoomSwitchTest.kt` | New test `cutNeverLengthensAFade`; `fullPoolUsesSpareBusAndLatestRoomWins` calls `assertAllocationJvmFlags()` and asserts that the fifth request starts its bus at once (5 active buses, `busesStarted` up by 4 right after it) | 2 |
| `probe/core/src/test/kotlin/quietnook/probe/core/ProbeProfileTest.kt` | New test `ceilingAboveFullScaleAndInvertedLevelRangeAreRefused` | 2 |
| `.dev/changes/probe-signal-core/specs/probe-signal/spec.md` | Line 74: one bus is active once the retirement interval has passed, counted from the start of the last incoming bus | 3 |
| `.dev/changes/probe-signal-core/tasks.md` | Line 95: "most likely" | 3 |

## Data Model and Interface Changes
One for a caller of `Mixer`: with the default tones, a profile at 44 100, 96 000 or 192 000 Hz was accepted on `main` and now throws at construction, because not every tone completes a whole number of cycles in 4 800 frames at that rate. The declared rate is 48 000 Hz, so the audio-service change opens its output at 48 kHz, not at the native rate of the device. `Sine` keeps its constructor and `Generator` interface; it now throws `IllegalArgumentException` for a frequency that does not complete a whole number of cycles in 4 800 frames. `ProbeProfile` throws for the two new cases. No change to the samples of any accepted tone within the first 960 000 frames; after that the output stays exactly periodic where the old formula drifted by rounding.

## Errors and Edge Cases
- A tone that does not fit (for example 875 Hz or 1 005 Hz at 48 kHz): `Sine` throws at construction, so `Mixer(profile)` with such a profile throws before any render.
- The index wraps at 4 800 and never overflows, however long the render.
- `reset()` mid-table: the next sample is table index 0, the same as a new generator.
- A block that crosses the end of the table: the read wraps inside the loop; block sizes do not change the output (`sineIsPhaseContinuousAcrossBlocks`, `blockSizeDoesNotChangeOutput`).
- Construction cost: 50 tables of 4 800 samples per mixer, 240 000 `StrictMath.sin` calls and about 940 KiB, once.

## Testing
- `SineTableTest.sineEqualsDirectFormulaOverTwoHundredTableLengths`: for each of the ten profile tones, 960 000 frames rendered in blocks of mixed sizes equal `directSine` at the same frame bit for bit (`Float.floatToRawIntBits`).
- `SineTableTest.sineStaysOnExactPhaseOverLongRunsAndAfterReset`: for each of the ten tones, after 60 min of render, the next 48 000 samples equal `directSine` at the frame reduced modulo 4 800 bit for bit; after `reset()` the first 4 800 samples equal the table start again. The old formula fails this (see analysis).
- `SineTableTest.toneThatDoesNotFitTheTableIsRefused`: `Sine(1_005.0, 48_000)` and `Mixer` of a profile with an 875 Hz porch tone throw `IllegalArgumentException`; `Sine(1_000.0, 48_000)` does not.
- `RenderAllocationTest.waitingRoomStartAndCutAllocateNothing`: after a warm-up of the same sequence, with the JVM flags asserted, the measured span has five buses playing and no cut, a request that waits and cuts at once (`cutFades` up by 1, `busesStarted` unchanged), and the waiting room starting inside the span (`busesStarted` up by 1); the allocated-bytes counter rises by no more than its read cost.
- `RoomSwitchTest.cutNeverLengthensAFade`: the reviewer's N3 sequence; the first fade has 480 frames left when it is cut and ends after 480 frames.
- `RoomSwitchTest.fullPoolUsesSpareBusAndLatestRoomWins`: as before, plus the JVM flag helper and the fifth-start assertions.
- `ProbeProfileTest.ceilingAboveFullScaleAndInvertedLevelRangeAreRefused`: `peakCeilingDbfs = 0.5` and `levelFloorDb = 0.5` (above the default top of 0 dB) throw; `peakCeilingDbfs = 0.0` does not.
- CPU: not a test. The program in `measure.md` runs on `main` and on the head, and both figures go into `measure.md` and the PR body.
- Every test of change 1 still passes unchanged; each Gradle run goes behind the machine guard (no qemu, no other Gradle build), with `--no-daemon --max-workers=2` and at most 1 GB of heap.

## Implementation Phases

### Phase 1: Tone tables
**Tasks**:
- [ ] 1.1 Write `measure.md` with the CPU program and run it on `main`; record the figure.
- [ ] 1.2 `SineTableTest.kt` and `directSine` in `TestSignals.kt` first (red), then the table in `Sine.kt` (green); run the program again and record the second figure.

**Completion Criteria**: the three `SineTableTest` tests and all change 1 tests pass; `measure.md` holds both figures.

### Phase 2: Tighter checks
**Tasks**:
- [ ] 2.1 `assertAllocationJvmFlags()` in `TestSignals.kt`; the pool-full test calls it and asserts the fifth start.
- [ ] 2.2 `waitingRoomStartAndCutAllocateNothing` and the burst in `script`.
- [ ] 2.3 `cutNeverLengthensAFade`.
- [ ] 2.4 Profile refusals, test first.

**Completion Criteria**: each new test fails on the mutant it targets (reverted `Mixer.kt:178`, an object made at `Mixer.kt:80` or `:199`, no spare bus, missing `require`), then passes.

### Phase 3: Text
**Tasks**:
- [ ] 3.1 Spec line 74 and tasks line 95 of change 1.

**Completion Criteria**: criterion `change1-text-fixed` passes; the spec validator passes.

## Risks and Mitigations
| Risk | Mitigation |
|------|------------|
| The long run makes the suite slow under C1 only | 60 min × 10 tones is about 1.7 G table reads; if the test takes more than about 10 s, render the tones in one pass of 4 096-frame blocks and say the time in the PR |
| Table output differs from today's output after a long render: equal for at least the first 20 s; the first difference is at about 90 s (1 460 Hz) | The difference is the old formula's rounding drift (analysis); the table is the exact-phase signal. Open Question 1 |
| The 5.39 % figure was taken with another program | Both figures come from the same program in `measure.md`, run on the same machine |

## Open Questions
- See `proposal.md`.
