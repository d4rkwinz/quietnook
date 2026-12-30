# Architecture Blueprint: probe-signal-core

## Design Summary
A JVM-only Kotlin module `probe/core` renders the probe's generated test sound block by block, on one caller thread, from preallocated state, and offers offline level analysis. The Android service change (plan change 2) wraps it for both M0 candidates ([plan.md](plan.md)).

## File Blueprint

### Files to CREATE
| File | Purpose | Phase |
|------|---------|-------|
| `probe/settings.gradle.kts` | Root `probe`, includes `:core` | 1 |
| `probe/gradle/libs.versions.toml` | Kotlin 2.2.10, kotlin-test | 1 |
| `probe/gradle/wrapper/gradle-wrapper.properties`, `gradle-wrapper.jar`, `probe/gradlew`, `probe/gradlew.bat` | Gradle 9.4.1, `distributionSha256Sum` pinned | 1 |
| `probe/gradle.properties` | `org.gradle.jvmargs=-Xmx1g`, `org.gradle.workers.max=2`, no machine paths | 1 |
| `probe/core/build.gradle.kts` | `jvmToolchain(17)`, JUnit Platform, `allWarningsAsErrors` (Kotlin compiler only), `-XX:-DoEscapeAnalysis` for tests, `LockMode.STRICT` | 1 |
| `probe/core/gradle.lockfile` | Locked dependencies | 1 |
| `probe/core/src/main/kotlin/quietnook/probe/core/ProbeProfile.kt` | Every declared value, `bedEnabled` | 2 |
| `.../core/signal/Generator.kt`, `Sine.kt`, `PinkNoise.kt`, `SyncChirp.kt` | Generators bounded to [-1, 1] | 2 |
| `.../core/mix/Slot.kt`, `Bus.kt`, `RoomSet.kt`, `Mixer.kt` | Five-slot bus, rooms, switch, pool, mute, ceiling | 3 |
| `.../core/analysis/Levels.kt`, `Goertzel.kt` | Peak, RMS, band level, digital silence | 4 |
| `probe/core/src/test/kotlin/quietnook/probe/core/*Test.kt` | 23 tests listed in tasks.md | 2–4 |
| `.github/workflows/probe-core.yml` | CI job `probe-core` | 5 |

### Files to MODIFY
| File | Modifications | Phase |
|------|---------------|-------|
| `.gitattributes` | `/probe/gradlew text eol=lf`, `/probe/gradlew.bat text eol=crlf`, `*.jar binary` | 1 |
| `.dev/project.md` | Probe-only row in Build Commands; "no code" sentences corrected, stack still undecided | 5 |
| `.orpus/protocol/process-contract.md` | Probe-only test gate; "no application code yet" sentence corrected, stack still undecided (owner-review by its own text) | 5 |

## Data Model and Interface Changes
None outside the module. Public Kotlin API of `quietnook.probe.core`, used by plan change 2:
- `Mixer(profile: ProbeProfile)`; `setLevel(slot: Int, level: Int)`; `switchRoom(room: RoomId)`; `setMuted(muted: Boolean)`; `scheduleChirp(atFrame: Long)`; `render(out: FloatArray, frames: Int)`; read-only `activeBusCount`, `framesRendered`, `cutFades`.
- All calls come from one thread. Change 1 defines no cross-thread hand-off; plan change 2 adds a lock-free hand-off and its two-thread test.
- `RoomId` = `PORCH_STANDIN`, `CAFE_STANDIN` (stand-ins, not the product rooms).
- `analysis`: `peakDbfs`, `rmsWindows`, `goertzelDb(samples, frequencyHz, sampleRate)`, `isDigitalSilence`.
- Output is mono 32-bit float at `ProbeProfile.sampleRate`; channel layout belongs to plan change 2.

## Declared probe values (`ProbeProfile`)

Probe values, not product values (D7). Lead-settled; the Owner may revise the retirement interval at the threshold freeze (plan change 3) without blocking this change.

| Value | Setting |
|---|---|
| Sample rate, block | 48 000 Hz mono float, 480 frames |
| Level curve | 0 is silence; 1–100 linear in dB from −60 dB to 0 dB of the slot maximum |
| Slot maximum | −17 dBFS; slot 1 bed and tone at half the slot maximum each |
| Smoothing | 50 ms linear envelope |
| Retirement interval | 2 000 ms, linear, envelope sum at most 1 |
| Mute ramp | 20 ms |
| Bus pool | 4 buses plus 1 spare; latest request wins while none is free |
| Porch stand-in tones | 870, 1 270, 1 520, 1 700, 1 900 Hz |
| Café stand-in tones | 550, 810, 1 050, 1 400, 1 460 Hz |
| Bed | Seeded pink noise in slot 1 of each room, `bedEnabled` true by default |
| Sync chirp | 100 ms, 2.5–6 kHz, −20 dBFS, mixed before the mute gate |
| Peak ceiling | −1 dBFS (worst case by design: 5 × −17 dBFS + −20 dBFS ≈ −1.9 dBFS) |

## Errors and Edge Cases
- Level outside 0–100 or slot outside 0–4: `IllegalArgumentException` at the call, never inside `render`.
- Switch while every pooled bus is fading: the oldest fade is cut with a 20 ms ramp, the incoming room starts on the spare bus, further requests before a bus frees are replaced by the latest one; counted in `cutFades`.
- Switch to the active room: no new bus, no fade.
- Overlapping fades: linear envelopes, sum kept at or below 1 every sample, so the ceiling holds.
- Chirp scheduled before the rendered frames or overlapping a chirp: `IllegalArgumentException`. The mute gate applies to the chirp; trials put chirps before and after a muted run, never inside it.
- Pink noise beyond full scale: clamped at the generator; tested.
- Tone isolation and the −90 dBFS check run with `bedEnabled` false; with the bed on, retirement is compared to a reference render.

## Testing
JUnit Platform through `kotlin-test`, run by `cd probe && ./gradlew :core:test` on JDK 17, test JVM with `-XX:-DoEscapeAnalysis`. Goertzel windows are at least 1 s. Every check renders offline. Results are engineering evidence for the core only and never count for QN-01, QN-02 or an M0 threshold. The early device check (plan section 2) measures allocations again on the phone.

## Implementation Phases

### Phase 1: Toolchain
**Tasks**:
- [ ] 1.1 Gradle root, pinned wrapper, Kotlin 2.2.10, JDK 17 toolchain in `probe/core/build.gradle.kts`, strict locking, `.gitattributes`

**Completion Criteria**: criteria `wrapper-pinned`, `toolchain-pinned`, `lock-refuses-drift` pass. If the pairing does not build, stop and report to the lead.

### Phase 2: Generators and profile
**Tasks**:
- [ ] 2.1 `ProbeProfile`, generators · Test: `SignalGeneratorsTest.kt`

**Completion Criteria**: generator tests pass.

### Phase 3: Mixer
**Tasks**:
- [ ] 3.1 Slot, bus, level curve, smoothing · Test: `SlotBusTest.kt`
- [ ] 3.2 Room switch, retirement, pool · Test: `RoomSwitchTest.kt`
- [ ] 3.3 Mute gate · Test: `MuteGateTest.kt`
- [ ] 3.4 Peak ceiling · Test: `PeakCeilingTest.kt`

**Completion Criteria**: mixer tests pass.

### Phase 4: Analysis and allocation
**Tasks**:
- [ ] 4.1 Level analysis · Test: `AnalysisTest.kt`
- [ ] 4.2 Allocation-free render · Test: `RenderAllocationTest.kt`

**Completion Criteria**: 23 tests pass, none skipped.

### Phase 5: CI and docs
**Tasks**:
- [ ] 5.1 `.github/workflows/probe-core.yml`
- [ ] 5.2 Probe-only command in `.dev/project.md` and the process contract, evidence-boundary statements
- [ ] 5.3 Media and personal-data checks, link check, spec validation

**Completion Criteria**: job `probe-core` succeeds on the PR head.

## Risks and Mitigations
| Risk | Mitigation |
|------|------------|
| Kotlin's own table lists KGP 2.2.10 up to Gradle 8.14, while AGP 9.2 documents it on Gradle 9.4.1 | Expect possible Gradle deprecation warnings; `allWarningsAsErrors` covers Kotlin compiler warnings only. On a build failure, stop and report to the lead |
| Desktop JVM removes allocations that Android keeps | Escape analysis off in tests; allocations measured again on the phone in the early device check |
| Offline results read as device evidence | Header comment in each test file and a line in the PR body |
| Probe values read as product values | One `ProbeProfile`, named as probe values; product mixes stay under D7 |

## Open Questions
- None. See proposal.md, Settled decisions.
