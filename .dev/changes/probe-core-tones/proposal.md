# Proposal: Cheap core tones and tighter core checks

**Status**: approved

## Summary

A follow-up to change `probe-signal-core` (PR #3). `Sine` fills one 4 800-sample table at construction and only reads it while rendering. The change also adds the tests and refusals that the PR #3 review and test reports asked for, and fixes two sentences in change 1's folder. A listener hears no new behaviour.

## Motivation

Each tone sample calls `StrictMath.sin` (`probe/core/src/main/kotlin/quietnook/probe/core/signal/Sine.kt:25-31`), and a playing bus renders five tones per frame. The lead measured 5.39 % of one Apple M2 core with five buses, against a proposed limit of 5 %, and attributes most of it to the tones. All ten probe tones are whole multiples of 10 Hz, so each one repeats exactly within 4 800 frames at 48 kHz (`ProbeProfile.kt:25-26`). A table built from today's formula gives the same samples for the first 960 000 frames (scratch run, see [analysis.md](analysis.md)).

The PR #3 reports left these gaps, none of them blocking:
- The allocation tests never start a waiting room or reach the cut at `Mixer.kt:80` inside a measured span (reviewer N1).
- No test covers a cut with less than 20 ms left (`Mixer.kt:178`, N3).
- `ProbeProfile` accepts a ceiling above 0 dBFS (N4) and a level floor above the level top.
- The pool-full test does not check its JVM flags or that the fifth request starts its bus at once (tester findings 1 and 2).
- Two sentences in change 1 claim more than the code or the review shows: spec line 74 and tasks line 95 (N5).

## Requirements

### Problem Statement
The core spends most of its render CPU on trigonometry for signals that repeat exactly every 4 800 frames. Five paths or limits have no test.

### Target Users
The M0 builder, who needs headroom on the render thread for change 2. The tester and reviewer, who need these paths covered by tests.

### User Stories
1. As the builder, I want each tone to cost one table read so that five buses stay below the proposed CPU limit with room to spare.
2. As the tester, I want a test that proves the table gives exactly the old samples and stays exact over long runs and resets, so that the cheaper tone cannot change the sound unnoticed.
3. As the reviewer, I want the waiting-room start, the short cut, the spare-bus start and the profile limits each covered by a test, so that the mutants that survived PR #3 fail.

### Success Criteria
- [ ] For each of the ten profile tones, 960 000 frames equal the direct formula bit for bit. After 60 minutes, the output equals the direct formula at the frame reduced modulo 4 800, bit for bit. A reset restarts the table.
- [ ] A tone that does not complete a whole number of cycles in 4 800 frames is refused at construction, for a `Sine` and for a `Mixer`.
- [ ] Render calls no `sin` or `cos`. Thread CPU with five buses is measured before and after with the same program, and both figures go in `measure.md` and the PR body. No test sets a CPU limit.
- [ ] A waiting room that starts, and the cut at `Mixer.kt:80`, sit inside a measured span that allocates nothing, with both JVM flags asserted.
- [ ] A fade cut with 480 frames left ends after 480 frames.
- [ ] The pool-full test asserts both JVM flags. It also asserts that five buses play right after the fifth request.
- [ ] `ProbeProfile` refuses `peakCeilingDbfs` above 0 and a `levelFloorDb` that is not below `levelTopDb`.

### Constraints
- No new behaviour for a listener. Within the first 960 000 frames, every accepted tone keeps its samples bit for bit.
- Nothing allocated on the render path. The tables are built at construction (`ARCHITECTURE.md:16`, change 1).
- Generators keep using `StrictMath`, so every JVM builds the same table (`Generator.kt:6`).
- Each Gradle run is pure JVM `probe/core`, one at a time, with `--no-daemon --max-workers=2` and at most 1 GB of heap. It runs only behind a guard that stops it while an emulator (qemu) or another Gradle build is running. No Android SDK, APK, emulator or phone.
- Offline results, the CPU figures included, are engineering evidence only. They do not count for QN-01, QN-02 or any M0 threshold.
- Public repository: no machine paths, emails or session IDs.

### Open Questions
All three were answered by the lead on 2026-12-30, before approval:
- Q1: yes, as proposed: long runs against the formula at the frame reduced modulo 4 800, the first 960 000 frames against the unreduced formula.
- Q2: one table per `Sine`. The PR claims no figure for a phone, because 25 tables may not fit a phone core's cache.
- Q3: `measure.md` in the change folder.

The questions as they were asked:
- Q1. Which reference does "the direct formula, long runs included" mean? Today's formula takes the phase from `frame * f / sr` with a `Long` frame (`Sine.kt:27-28`). It loses fractional bits as the frame grows. The table equals it for at least the first 20 s; the first difference is at about 90 s (1 460 Hz). Against the table, 4 of 10 tones differ in some samples after 10 minutes, and all 10 differ after 24 hours (scratch run in [analysis.md](analysis.md)). No periodic table can equal it bit for bit there. This proposal compares long runs with the formula at the frame reduced modulo 4 800, the exact-phase signal. It compares the first 960 000 frames with the unreduced formula.
  - If the unreduced formula is required over long runs: the table cannot meet it. Only the exact-phase reading or a shorter "long run" (at most 960 000 frames) is possible, and criterion `tone-table-exact` changes.
- Q2. Should each `Sine` own its table, or should tables be shared per tone? This proposal gives each `Sine` its own table: 50 per mixer, about 940 KiB, built once. Sharing would need 10 tables, about 190 KiB.
  - If shared: `Bus` builds its `RoomSet`s itself (`Bus.kt:11-12`), so the tables must come in from `Mixer`. Tests build `Bus(profile)` directly (`RoomSwitchTest.kt:28`), so `Bus` keeps a default.
- Q3. Where should the CPU program live? This proposal puts its source and run command in `measure.md` in the change folder: not compiled by Gradle and not under `probe/`.
  - If it must be under `probe/`: it needs a Gradle task or source set in `probe/core/build.gradle.kts`, which this change does not otherwise touch.

## Scope

### In Scope

- `Sine.kt`: a 4 800-sample table, the fit refusal and an `Int` index that wraps at 4 800
- `SineTableTest.kt` (new) and `directSine` in `TestSignals.kt`
- `ProbeProfile.kt`: two refusals, tested in `ProbeProfileTest.kt`
- `RenderAllocationTest.kt`: `waitingRoomStartAndCutAllocateNothing`, the reviewer's N1 burst in `script`, and the shared flag helper
- `RoomSwitchTest.kt`: `cutNeverLengthensAFade`; the pool-full test asserts the flags and the fifth start
- `measure.md`: the CPU program and both figures
- Change 1's folder: spec line 74 (count from the start of the incoming bus) and tasks line 95 ("most likely")

### Out of Scope

- `blueprint.md:71` and `plan.md` of change 1: the audio-service branch edits them
- Archiving change 1 or this change; README; AGENTS.md; CI files; `probe/engine`
- Chirps scheduled near `Long.MAX_VALUE`
- Any CPU limit in a test; a profiler run on a phone

## Affected Areas

| Area | Impact |
|------|--------|
| `probe/core/.../signal/Sine.kt` | Table at construction; refuses a tone that does not fit |
| `probe/core/.../ProbeProfile.kt` | Two more `require` checks |
| `probe/core/src/test/...` | One new test file; four test files extended |
| `.dev/changes/probe-signal-core/` | Two sentences corrected |
| `.dev/changes/probe-core-tones/` | This change, with `measure.md` |

## Dependencies

- Change `probe-signal-core`, merged in PR #3 (`main` 5841e04)
- JDK 17 on the builder's machine and on the CI runner

## Risks

| Risk | Mitigation |
|------|------------|
| Unsettled request cause: the tones are most of the render CPU [Speculative] | Task 1.1 measures before and task 1.2 after, with the same program. If the drop is small, the PR says so with both figures. No test sets a limit |
| After a long render the table no longer equals today's output: equal for at least the first 20 s; the first difference is at about 90 s (1 460 Hz) | The difference is the old formula's rounding drift; the table is the exact-phase signal (Q1) |
| The 60-minute test is slow on a C1-only test JVM | About 1.7 G table reads. If it takes more than about 10 s, the PR states the time and the lead decides |
| A tone added later that is not a multiple of 10 Hz is refused | Intended. The refusal message names the rule |

## Decision Rationale (WHY)

### Why a fixed 4 800-sample table per Sine?

**Context:** A tone repeats exactly when it completes a whole number of cycles in the table. All ten probe tones do in 4 800 frames, and the lead's oracle checked that length.
**Decision:** Each `Sine` fills its own 4 800-sample table at construction from today's formula, then reads it with a wrapping `Int` index.
**Alternatives:** A table of each tone's exact period (240 to 4 800 frames): smaller, but each tone gets a different length and the oracle did not check it. A shared table per tone frequency: less memory, but the tables must pass through `Bus` (Q2). A recursive oscillator: cheap, but it drifts and is not bit-identical.
**Trade-offs:** About 940 KiB and 240 000 `StrictMath.sin` calls once per mixer. Tones must be whole multiples of 10 Hz at 48 kHz.
