# Codebase Analysis: probe-core-tones

Generated: 2026-12-30
Scope: follow-up to change `probe-signal-core` (merged in PR #3). Make the core tones cheap with one sine table per tone, and tighten the checks the PR #3 review and test reports named (N1, N3, N4, N5, the tester's findings 1 and 2, and the level-range refusal).

## Code Facts
- [Direct] Each tone sample calls `StrictMath.sin` on a phase taken from `frame * frequencyHz / sampleRate`, with a `Long` frame counter — `probe/core/src/main/kotlin/quietnook/probe/core/signal/Sine.kt:25-31`
- [Direct] Every bus holds two `RoomSet`s of five `Sine`s each, so a mixer of 4 + 1 buses holds 50 tone generators, built at construction — `probe/core/src/main/kotlin/quietnook/probe/core/mix/RoomSet.kt:12`, `probe/core/src/main/kotlin/quietnook/probe/core/mix/Bus.kt:11-12`, `probe/core/src/main/kotlin/quietnook/probe/core/mix/Mixer.kt:14`
- [Direct] Each slot renders its tone every block, so a playing bus calls `StrictMath.sin` five times per frame — `probe/core/src/main/kotlin/quietnook/probe/core/mix/Slot.kt:57-58`, `probe/core/src/main/kotlin/quietnook/probe/core/mix/Bus.kt:37`
- [Speculative] Request: five `StrictMath.sin` tones take most of the render CPU, 5.39 % of one Apple M2 core with five buses against a proposed limit of 5 % — the task brief. Unsettled until task 1.1 measures it; the other reading is that the slot and envelope loops cost as much as the tones
- [Direct] All ten probe tones are whole multiples of 10 Hz, so each completes a whole number of cycles in 4 800 frames at 48 kHz (870 Hz: 87 cycles; 1 270 Hz: 127) — `probe/core/src/main/kotlin/quietnook/probe/core/ProbeProfile.kt:25-26`
- [Direct] A 4 800-sample table built with the current formula equals the current formula bit for bit over the first 960 000 frames (200 table lengths) for all ten tones — ran: a scratch Java program outside the repository comparing `Float.floatToRawIntBits` of both, JDK 17
- [Direct] The current formula does not stay periodic over long runs: against the same table, 4 of 10 tones (1 050, 1 270, 1 460 and 1 900 Hz) differ in 280 to 600 samples of the second after 10 min, 9 of 10 differ in 800 to 3 200 samples of the second after 60 min, and all 10 differ near frame 2^31 and after 24 h. The phase `frame * f / sr` loses fractional bits as the frame grows — same run
- [Direct] The reviewer found the last second of 60 min within 5.4e-8 of an exact integer-phase reference — `reviewer-pr3` report on 9dc6f02, "What I checked" (outside this repository)
- [Direct] `Sine` is also constructed by tests at 1 000, 1 060 and 1 270 Hz, all whole multiples of 10 Hz — searched: grep `Sine(` in `probe/core/src`
- [Direct] A request that arrives while all five buses play waits, and cuts the oldest fade at once when no cut is in progress — `probe/core/src/main/kotlin/quietnook/probe/core/mix/Mixer.kt:78-81`; the waiting room starts in `retireFinished` — `Mixer.kt:196-200`
- [Direct] A cut keeps the shorter of the mute ramp and the fade's remaining time — `probe/core/src/main/kotlin/quietnook/probe/core/mix/Mixer.kt:178`
- [Direct] The steady-state allocation script switches every 50 blocks and never has a room waiting when all five buses play, so the start of a waiting room and the cut at `Mixer.kt:80` are not inside a measured span — `probe/core/src/test/kotlin/quietnook/probe/core/RenderAllocationTest.kt:41-53`; the pool-full sequence ends on the room already starting — `probe/core/src/test/kotlin/quietnook/probe/core/RoomSwitchTest.kt:164-169` (reviewer N1)
- [Direct] Reverting `Mixer.kt:178` to the plain mute ramp passes all 29 tests (reviewer N3)
- [Direct] `ProbeProfile` refuses `levelTopDb > 0` and budgets five slots plus the chirp against the ceiling, but has no limit on `peakCeilingDbfs` itself and no check that `levelFloorDb` is below `levelTopDb` — `probe/core/src/main/kotlin/quietnook/probe/core/ProbeProfile.kt:36-48` (reviewer N4)
- [Direct] Only `RenderAllocationTest` asserts the test JVM flags; the pool-full test measures allocation without asserting them — `probe/core/src/test/kotlin/quietnook/probe/core/RenderAllocationTest.kt:18-20`, `RoomSwitchTest.kt:97-115` (tester finding 2)
- [Direct] The pool-full test does not assert that the fifth request starts its bus at once; only `switchAfterAWaitingRoomStartedCutsAtOnce` catches a missing spare bus — `RoomSwitchTest.kt:116-121` (tester finding 1)
- [Direct] The spec says exactly one bus is active "after the interval that follows the final switch"; a request that waits starts its bus later than its switch call — `.dev/changes/probe-signal-core/specs/probe-signal/spec.md:74`, `Mixer.kt:78-81`
- [Direct] The JIT note says the reviewer traced the bytes to HotSpot's C2 path; the reviewer says that was not shown for every byte — `.dev/changes/probe-signal-core/tasks.md:95` (reviewer N5)
- [Direct] The test JVM runs with `-XX:-DoEscapeAnalysis -XX:TieredStopAtLevel=1`, both asserted by the steady-state test — `probe/core/build.gradle.kts`, `RenderAllocationTest.kt:18-20`
- [Direct] `.dev/specs/` is empty: change 1 is not archived, so its spec lives only in its change folder — ran: `ls .dev/specs`

## Execution Flow
1. **Entry**: `mix/Mixer.kt:render`: per block, mixes the active buses, adds chirps, applies the mute gate, retires finished buses and starts a waiting room.
2. **Step**: `mix/Bus.kt:render`: per 480-frame piece, each of five slots adds its tone.
3. **Step**: `mix/Slot.kt:renderAdd`: renders the tone (and in slot index 0 the bed) into a scratch buffer and adds it with the smoothed gain.
4. **Step**: `signal/Sine.kt:render`: one `StrictMath.sin` per sample; after this change, one table read per sample.

## Affected Files
| File | Why |
|------|-----|
| `probe/core/src/main/kotlin/quietnook/probe/core/signal/Sine.kt` | Table built at construction; refusal of a tone that does not fit |
| `probe/core/src/main/kotlin/quietnook/probe/core/ProbeProfile.kt` | Two new refusals |
| `probe/core/src/test/kotlin/quietnook/probe/core/SineTableTest.kt` (new) | Bit-exactness, long run, reset, refusal |
| `probe/core/src/test/kotlin/quietnook/probe/core/RenderAllocationTest.kt` | Waiting room start and the cut at `Mixer.kt:80` |
| `probe/core/src/test/kotlin/quietnook/probe/core/RoomSwitchTest.kt` | Cut with less than 20 ms left; pool-full flags and fifth start |
| `probe/core/src/test/kotlin/quietnook/probe/core/ProbeProfileTest.kt` | The two refusals |
| `probe/core/src/test/kotlin/quietnook/probe/core/TestSignals.kt` | Shared JVM flag assertion and the direct-formula reference |
| `.dev/changes/probe-signal-core/specs/probe-signal/spec.md` | Line 74 |
| `.dev/changes/probe-signal-core/tasks.md` | Line 95 |

## Conventions to Follow
- Every test file starts with the evidence header naming QN-01, QN-02 and M0 — `probe/core/src/test/kotlin/quietnook/probe/core/RenderAllocationTest.kt:1-3`
- Nothing allocated on the render path; buffers made at construction — `probe/core/src/main/kotlin/quietnook/probe/core/mix/Bus.kt:6-9`
- Generators use `StrictMath` so every JVM gives the same samples — `probe/core/src/main/kotlin/quietnook/probe/core/signal/Generator.kt:6`
- Refusals are `require` with a message in `init` — `ProbeProfile.kt:36-48`
- Kotlin warnings are errors — `.dev/project.md`, Code Style

## Tests Covering the Flow
- `SignalGeneratorsTest.kt`: sine phase continuity across blocks, full scale
- `RoomSwitchTest.kt`: switch, retirement, pool full, waiting room, block size
- `RenderAllocationTest.kt`: 10 s of steady-state render allocate nothing
- `ProbeProfileTest.kt`: declared values and the level budget refusals
