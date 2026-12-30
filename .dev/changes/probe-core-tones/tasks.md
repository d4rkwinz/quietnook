# Tasks: probe-core-tones

## Progress: [8/8]

Every Gradle run: pure JVM `probe/core` only, one at a time, `--no-daemon --max-workers=2`, at most 1 GB of heap, and only behind a guard that stops the command when an emulator (qemu) or another Gradle build is running.

## 1. Tone tables

- [x] 1.1 Write `.dev/changes/probe-core-tones/measure.md`: a short program that renders five buses (alternating rooms, all slots at 100, bed on) for 60 s of audio in 480-frame blocks after a 10 s warm-up, reads the thread CPU time with `ThreadMXBean`, and prints it as a percentage of one core; how to run it against the compiled `probe/core` classes; the machine. Run it on `main` (5841e04) and record the figure. · Check: `measure.md` holds the program, the run command and the first figure, with no machine path.
- [x] 1.2 Add `directSine(frequencyHz, sampleRate, frame)` to `TestSignals.kt`: the formula of change 1, `(StrictMath.sin(2π · frac(frame · f / sr))).toFloat()`. Write `SineTableTest.kt` with the evidence header and the tests `sineEqualsDirectFormulaOverTwoHundredTableLengths`, `sineStaysOnExactPhaseOverLongRunsAndAfterReset` and `toneThatDoesNotFitTheTableIsRefused`; see the second and third fail on `main`. Then change `Sine.kt`: `TABLE_FRAMES = 4_800`, the fit `require`, the table filled in `init`, an `Int` index wrapping at 4 800, `render` reading the table only. Run the program of 1.1 again and record the second figure in `measure.md`. · Test: `probe/core/src/test/kotlin/quietnook/probe/core/SineTableTest.kt`

## 2. Tighter checks

- [x] 2.1 Move the two JVM flag assertions of `RenderAllocationTest` into `assertAllocationJvmFlags()` in `TestSignals.kt` and call it from `steadyStateRenderAllocatesNothing` and `fullPoolUsesSpareBusAndLatestRoomWins`. In `poolFullSequence`, record `busesStarted` and `activeBusCount` right after the fifth request in `Int` fields (no allocation), and assert in the test, with the message "the fifth request starts its bus at once", that five buses play and four requests have started. See it fail with the spare bus disabled. · Test: `probe/core/src/test/kotlin/quietnook/probe/core/RoomSwitchTest.kt`
- [x] 2.2 Add `waitingRoomStartAndCutAllocateNothing` to `RenderAllocationTest`: the sequence of `switchAfterAWaitingRoomStartedCutsAtOnce` once as warm-up, then again inside the measured span, asserting `cutFades` and `busesStarted` at the request and after the waiting room starts. Add the reviewer's N1 burst to `script` (blocks 60 and 64 of every 100). See both fail with one object made at `Mixer.kt:80` and at `Mixer.kt:199`. · Test: `probe/core/src/test/kotlin/quietnook/probe/core/RenderAllocationTest.kt`
- [x] 2.3 Add `cutNeverLengthensAFade` to `RoomSwitchTest` (reviewer N3). See it fail with `Mixer.kt:178` reverted to the plain mute ramp. · Test: `probe/core/src/test/kotlin/quietnook/probe/core/RoomSwitchTest.kt`
- [x] 2.4 Add `ceilingAboveFullScaleAndInvertedLevelRangeAreRefused` to `ProbeProfileTest` (red), then `require(peakCeilingDbfs <= 0.0)` and `require(levelFloorDb < levelTopDb)` in `ProbeProfile.kt`, each with a message. · Test: `probe/core/src/test/kotlin/quietnook/probe/core/ProbeProfileTest.kt`

## 3. Text and handoff

- [x] 3.1 In change 1's folder: spec line 74 says one bus is active once the retirement interval has passed, counted from the start of the last incoming bus (a request that waited starts later than its switch call); tasks line 95 says the bytes "most likely" come from HotSpot's C2 path, by the reviewer's reading. · Check: criterion `change1-text-fixed`.
- [x] 3.2 Run every command criterion of `criteria.json`, `node .github/scripts/check-links.cjs`, `node "<dev-workflow plugin dir>/scripts/dev-spec.js" validate` and the naming check; open the PR with both CPU figures in its body. · Check: all exit 0; CI `probe-core` and `naming` green on the head.

---

## Notes

- 29 tests before this change; 35 after (3 in the new `SineTableTest`, and one new test each in `RenderAllocationTest`, `RoomSwitchTest` and `ProbeProfileTest`).
- No CPU limit in any test. The figures are engineering evidence only, like every offline result here: they do not count for QN-01, QN-02 or any M0 threshold.
- The acceptance criteria are in [criteria.json](criteria.json).

## Notes from the coding part (dev)

- Red first: on the old `Sine` and `ProbeProfile`, `sineStaysOnExactPhaseOverLongRunsAndAfterReset` (870 Hz differs at frame 172 800 002), `toneThatDoesNotFitTheTableIsRefused` and `ceilingAboveFullScaleAndInvertedLevelRangeAreRefused` failed; the other new tests cover behaviour that already existed and passed. `sineEqualsDirectFormulaOverTwoHundredTableLengths` also passes on the old formula, as the scratch run predicted.
- Mutants, each compiled on its own and run against the new tests with the Gradle test flags; all failed a test:
  - an object made at the cut for a request while all five buses play (`Mixer.kt:80`): `waitingRoomStartAndCutAllocateNothing` (48 bytes) and `steadyStateRenderAllocatesNothing` (1 920 bytes);
  - that cut removed: `waitingRoomStartAndCutAllocateNothing` and `switchAfterAWaitingRoomStartedCutsAtOnce`;
  - an object made where a waiting room starts (`Mixer.kt:199`): `waitingRoomStartAndCutAllocateNothing` (96 bytes) and `steadyStateRenderAllocatesNothing` (1 920 bytes);
  - the cut back to the plain mute ramp (`Mixer.kt:178`): `cutNeverLengthensAFade`;
  - no spare bus (`Mixer.kt:76`): `fullPoolUsesSpareBusAndLatestRoomWins`, "the fifth request starts its bus at once";
  - each new `require` of `ProbeProfile` removed, the ceiling check made strict (`< 0.0`) and the level check made loose (`<=`): `ceilingAboveFullScaleAndInvertedLevelRangeAreRefused`;
  - the fit `require` of `Sine` removed: `toneThatDoesNotFitTheTableIsRefused`;
  - `reset()` keeping the index: `sineStaysOnExactPhaseOverLongRunsAndAfterReset`;
  - the index not kept between calls: `sineEqualsDirectFormulaOverTwoHundredTableLengths` and `sineIsPhaseContinuousAcrossBlocks`;
  - the table wrapping one frame early: both bit-exactness tests.
- `SineTableTest` took 6.5 s in a direct C1-only JVM, start included, at a load average near 90.
- Review of PR #4 at 982d3a2 (non-blocking findings): the refusal tests gained `Sine(1_001.0, 48 000)`, `Sine(1_000.0, 44_100)`, a ceiling of 0.1 dBFS and of the smallest positive double, and a profile with floor −10 dB above top −30 dB. These kill five more mutants: a fit check that tolerates any miss below half a cycle, one that always divides by 48 000, one that only asks for a multiple of 10 Hz, a level check against 0 instead of the top, and a ceiling allowed up to +0.4 or +0.05 dBFS (and 1e-12). The text fixes are in `analysis.md`, `blueprint.md`, `proposal.md` (the answers to Q1 to Q3) and `measure.md`.
- CPU figures: [measure.md](measure.md), with what they leave out.
