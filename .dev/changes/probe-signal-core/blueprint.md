# Architecture Blueprint: probe-signal-core

## Design Summary
A JVM-only Kotlin module `probe/core` renders the probe's generated test sound block by block, on one caller thread, from preallocated state, and offers offline level analysis. The Android service change (plan change 2) wraps it for both M0 candidates ([plan.md](plan.md)).

## File Blueprint

### Files to CREATE
| File | Purpose | Phase |
|------|---------|-------|
| `probe/settings.gradle.kts` | Root `probe`, includes `:core` | 1 |
| `probe/gradle/libs.versions.toml` | Kotlin 2.2.10, kotlin-test | 1 |
| `probe/gradle/wrapper/gradle-wrapper.properties`, `gradle-wrapper.jar`, `probe/gradlew`, `probe/gradlew.bat` | Gradle 9.4.1, `distributionSha256Sum` pinned; the jar equals the published 9.4.1 wrapper checksum `55243ef57851f12b070ad14f7f5bb8302daceeebc5bce5ece5fa6edb23e1145c` | 1 |
| `probe/gradle.properties` | `org.gradle.jvmargs=-Xmx1g`, `org.gradle.workers.max=2`, no machine paths | 1 |
| `probe/.gitignore` | `build/`, `.gradle/`, `.kotlin/`, so build output never shows as untracked | 1 |
| `probe/core/build.gradle.kts` | `jvmToolchain(17)`, JUnit Platform, `allWarningsAsErrors` (Kotlin compiler only), `jvmArgs("-XX:-DoEscapeAnalysis", "-XX:TieredStopAtLevel=1")` for tests (escape analysis off, C1 only), `LockMode.STRICT`; no `ignoreFailures`, test exclusion or disabled test task | 1 |
| `probe/core/gradle.lockfile` | Locked dependencies | 1 |
| `probe/core/src/main/kotlin/quietnook/probe/core/ProbeProfile.kt` | Every declared value, `bedEnabled` | 2 |
| `.../core/signal/Generator.kt`, `Sine.kt`, `PinkNoise.kt`, `SyncChirp.kt` | Generators bounded to [-1, 1] | 2 |
| `.../core/mix/Slot.kt`, `Bus.kt`, `RoomSet.kt`, `Mixer.kt` | Five-slot bus, rooms, switch, pool, mute, ceiling | 3 |
| `.../core/analysis/Levels.kt`, `Goertzel.kt` | Peak, RMS, band level, digital silence | 4 |
| `probe/core/src/test/kotlin/quietnook/probe/core/*Test.kt` | 29 tests in 8 files, plus the helper file `TestSignals.kt`; the 24 named in tasks.md are the contract's | 2–4 |
| `.github/workflows/probe-core.yml` | CI job `probe-core` | 5 |

### Files to MODIFY
| File | Modifications | Phase |
|------|---------------|-------|
| `.gitattributes` | `/probe/gradlew text eol=lf`, `/probe/gradlew.bat text eol=crlf`, `*.jar binary` | 1 |
| `.dev/project.md` | Probe-only row in Build Commands; "no code" sentences corrected, stack still undecided | 5 |
| `.orpus/protocol/process-contract.md` | Probe-only test gate; "no application code yet" sentence corrected, stack still undecided (owner-review by its own text) | 5 |

## Data Model and Interface Changes
None outside the module. Public Kotlin API of `quietnook.probe.core`, used by plan change 2:
- `Mixer(profile: ProbeProfile)`; `setLevel(slot: Int, level: Int)`; `switchRoom(room: RoomId)`; `setMuted(muted: Boolean)`; `scheduleChirp(atFrame: Long)`; `render(out: FloatArray, frames: Int)`; read-only `activeBusCount`, `busesStarted`, `framesRendered`, `cutFades`.
- A new `Mixer` plays the porch stand-in at full envelope (gain 1.0) from frame 0; its first bus counts in `busesStarted`.
- `busesStarted` counts every bus start, the first one included. Mute and unmute start no bus, so `busesStarted` shows that the same buses play after unmute.
- All calls come from one thread. Change 1 defines no cross-thread hand-off; plan change 2 adds a lock-free hand-off and its two-thread test.
- `RoomId` = `PORCH_STANDIN`, `CAFE_STANDIN` (stand-ins, not the product rooms).
- `Slot`, `Bus` and `RoomSet` are `internal`: the tests reach them inside the module; plan change 2 uses `Mixer` only.
- `ProbeProfile` refuses values outside the level budget: five slots at the slot maximum plus the chirp must stay at or below the peak ceiling. The mixer has no limiter; this budget is what keeps the peak under the ceiling.
- `analysis`: `peakDbfs`, `rmsWindows`, `goertzelDb(samples, frequencyHz, sampleRate)`, `isDigitalSilence`.
- Output is mono 32-bit float at `ProbeProfile.sampleRate`; channel layout belongs to plan change 2.

## Declared probe values (`ProbeProfile`)

Probe values, not product values (D7). Lead-settled; the Owner may revise the retirement interval at the threshold freeze (plan change 3) without blocking this change; such a revision arrives as a new contract rev. Slots are indexed 0 to 4 in the API; slot index 0 is the first slot, product slot 1.

| Value | Setting |
|---|---|
| Sample rate, block | 48 000 Hz mono float, 480 frames |
| Level curve | 0 is silence; 1–100 linear in dB from −60 dB to 0 dB of the slot maximum |
| Slot maximum | −17 dBFS; slot index 0 (the first slot, product slot 1) holds the bed and the tone at half the slot maximum each |
| Smoothing | 50 ms linear envelope (2 400 samples) |
| Retirement interval | 2 000 ms (96 000 frames), linear, envelope sum at most 1 |
| Mute ramp | 20 ms (960 frames) |
| Bus pool | 4 buses plus 1 spare; latest request wins while none is free |
| Porch stand-in tones | 870, 1 270, 1 520, 1 700, 1 900 Hz |
| Café stand-in tones | 550, 810, 1 050, 1 400, 1 460 Hz |
| Bed | Seeded pink noise in slot index 0 (the first slot, product slot 1) of each room, `bedEnabled` true by default |
| Sync chirp | 100 ms (4 800 frames), 2.5–6 kHz, −20 dBFS, mixed before the mute gate |
| Peak ceiling | −1 dBFS, 0.8913 (worst case by design: 5 × −17 dBFS + −20 dBFS ≈ −1.9 dBFS) |

Test `ProbeProfileTest.declaredValuesMatchBlueprint` checks every value of this table.

## Errors and Edge Cases
- Level outside 0–100 or slot outside 0–4: `IllegalArgumentException` at the call, never inside `render`; the mix is unchanged.
- Switch while every pooled bus is fading: the oldest fade is cut with a 20 ms ramp, the incoming room starts on the spare bus, further requests before a bus frees are replaced by the latest one; counted in `cutFades`. When all five buses play and none is being cut (a waiting room has just started on a freed bus), the next request cuts the oldest fade at once and starts when that bus frees, within the 20 ms ramp plus one block. A cut never lengthens a fade that has less than 20 ms left. The room of the last request is the room heard.
- Switch to the active room: no new bus, no fade.
- Overlapping fades: linear envelopes, sum kept at or below 1 every sample, so the ceiling holds. A retiring bus ends at a gain of exactly 0.0 and an incoming bus at exactly 1.0, so the sample-identical comparisons hold.
- A bus taken from the pool resets its generators, seeded noise included, at its start frame, so a reused bus sounds like a new one.
- Chirp scheduled before the rendered frames or overlapping a chirp already scheduled: `IllegalArgumentException`; both cases are asserted in `chirpInThePastIsRejected`. At most eight chirps wait at once (scheduled and not yet finished); a ninth is refused with `IllegalStateException`, also asserted there. Every `Mixer` call, chirp scheduling included, happens on the render thread; other threads send commands through the ring. Plan change 2 must validate each chirp command before the render thread passes it to the `Mixer`, so the throw never reaches the audio thread, and schedule each chirp shortly before it plays (a 60-minute run has 13). The mute gate applies to the chirp; trials put chirps before and after a muted run, never inside it.
- Pink noise beyond full scale: clamped at the generator; tested.
- Silence is numeric: a sample is silent when `sample == 0.0f`, so `-0.0f` counts as silence, in the mute tests and in `isDigitalSilence`.
- Tone isolation and the −90 dBFS check run with `bedEnabled` false; with the bed on, retirement is compared to a reference render.

## Testing
JUnit Platform through `kotlin-test`, run by `cd probe && ./gradlew :core:test` on JDK 17, test JVM with `-XX:-DoEscapeAnalysis` and `-XX:TieredStopAtLevel=1`; `steadyStateRenderAllocatesNothing` first asserts that the runtime's input arguments contain both flags. Escape analysis off keeps every allocation the code makes; C1 only keeps out the allocations HotSpot makes on the calling thread when it switches a class to C2 code, which made the allocation tests fail intermittently on unchanged code. The 24 tests are named in tasks.md, and criterion `core-tests-pass` checks each name.

Level conventions, shared by every test: a full-scale sine reads 0 dBFS peak and −3.01 dBFS RMS, and its Goertzel level at its own frequency is 0 dBFS (amplitude-calibrated). Goertzel windows are rectangular, a whole multiple of 4 800 samples and at least 48 000 (1 s). Every tone is a multiple of 10 Hz, so such a window has no leakage between tones.

Every check renders offline. Results are engineering evidence for the core only and never count for QN-01, QN-02 or an M0 threshold. The early device check (plan section 2) measures allocations again on the phone.

## CI workflow layout
`.github/workflows/probe-core.yml` keeps the layout that criterion `ci-workflow-shape` reads. It triggers on `pull_request` with `paths` `probe/**` and `.github/workflows/probe-core.yml`, and sets `permissions: contents: read` with no write permission. The job key is `probe-core:` at two spaces. Each step is one `- uses:` or `- run:` line, with no `if:` and no `continue-on-error:`. The steps are, in order:
1. `actions/checkout@v4` with `persist-credentials: false`
2. `gradle/actions/wrapper-validation@e8fca55a592a1b6a1217db26eec54c8faaf5aceb`
3. `actions/setup-java@v4` with `distribution: temurin` and `java-version: '17'`
4. `run: cd probe && ./gradlew :core:test`, with only Gradle flags allowed between `./gradlew` and `:core:test`

## Implementation Phases

### Phase 1: Toolchain
**Tasks**:
- [ ] 1.1 Gradle root, pinned wrapper and wrapper jar, Kotlin 2.2.10, JDK 17 toolchain in `probe/core/build.gradle.kts`, strict locking, `probe/.gitignore`, `.gitattributes`

**Completion Criteria**: criteria `wrapper-pinned`, `toolchain-pinned`, `lock-refuses-drift` pass. If the pairing does not build, stop and report to the lead.

### Phase 2: Generators and profile
**Tasks**:
- [ ] 2.1 `ProbeProfile`, generators · Test: `ProbeProfileTest.kt`, `SignalGeneratorsTest.kt`

**Completion Criteria**: profile and generator tests pass.

### Phase 3: Mixer
**Tasks**:
- [ ] 3.1 Slot, bus, level curve, smoothing · Test: `SlotBusTest.kt`
- [ ] 3.2 Room switch, retirement, pool, `busesStarted` · Test: `RoomSwitchTest.kt`
- [ ] 3.3 Mute gate · Test: `MuteGateTest.kt`
- [ ] 3.4 Peak ceiling · Test: `PeakCeilingTest.kt`

**Completion Criteria**: mixer tests pass.

### Phase 4: Analysis and allocation
**Tasks**:
- [ ] 4.1 Level analysis · Test: `AnalysisTest.kt`
- [ ] 4.2 Allocation-free render · Test: `RenderAllocationTest.kt`

**Completion Criteria**: all 24 named tests pass, none skipped, failed or errored.

### Phase 5: CI and docs
**Tasks**:
- [ ] 5.1 `.github/workflows/probe-core.yml` in the layout above
- [ ] 5.2 Probe-only command in `.dev/project.md` and the process contract, evidence-boundary statements
- [ ] 5.3 Media and personal-data checks, link check, spec validation

**Completion Criteria**: job `probe-core` succeeds on the PR head.

## Risks and Mitigations
| Risk | Mitigation |
|------|------------|
| Kotlin's own table lists KGP 2.2.10 up to Gradle 8.14, while AGP 9.2 documents it on Gradle 9.4.1 | Expect possible Gradle deprecation warnings; `allWarningsAsErrors` covers Kotlin compiler warnings only. On a build failure, stop and report to the lead |
| The tester runs the PR's `gradle-wrapper.jar` | Criterion `wrapper-pinned` checks the jar against the published checksum and runs before any criterion that runs `gradlew` |
| The plugin classpath is not locked | `lockAllConfigurations()` locks the module's own configurations, not the build script classpath that holds the Kotlin Gradle plugin, so `probe/core/gradle.lockfile` does not pin the plugin's own dependencies here. The plugin version is pinned in the catalog; plan change 2 adds Gradle dependency verification metadata, which also covers the plugin classpath |
| A failing test hidden by build settings | `toolchain-pinned` refuses `ignoreFailures`, test exclusions and a disabled test task; `core-tests-pass` reads the XML results for failures, errors, skips and each test name |
| Desktop JVM removes allocations that Android keeps | Escape analysis off in tests, asserted by the allocation test; allocations measured again on the phone in the early device check |
| Offline results read as device evidence | Header comment in each test file, checked by a criterion, and a line in the PR body |
| Probe values read as product values | One `ProbeProfile`, named as probe values; product mixes stay under D7 |

## Open Questions
- None. See proposal.md, Settled decisions.
