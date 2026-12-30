# Tasks: probe-signal-core

## Progress: [11/11]

## 1. Toolchain

- [x] 1.1 Create these files. If the build fails on this pairing, stop and report to the lead; do not change versions.
  - `probe/settings.gradle.kts`, which includes `:core`.
  - `probe/gradle.properties` with `org.gradle.jvmargs=-Xmx1g` and `org.gradle.workers.max=2`, so every build, the contract commands included, stays within 1 GB of heap and 2 workers.
  - `probe/.gitignore` with `build/`, `.gradle/` and `.kotlin/`.
  - `probe/gradle/libs.versions.toml` with Kotlin 2.2.10.
  - The Gradle 9.4.1 wrapper: `probe/gradlew`, `probe/gradlew.bat` and `probe/gradle/wrapper/*`, with `distributionSha256Sum=2ab2958f2a1e51120c326cad6f385153bb11ee93b3c216c5fccebfdfbb7ec6cb`. `gradle-wrapper.jar` must have SHA-256 `55243ef57851f12b070ad14f7f5bb8302daceeebc5bce5ece5fa6edb23e1145c`, the published 9.4.1 wrapper checksum.
  - `probe/core/build.gradle.kts` with `jvmToolchain(17)`, JUnit Platform, `kotlin("test")`, Kotlin `allWarningsAsErrors` for compiler warnings only, `tasks.test { jvmArgs("-XX:-DoEscapeAnalysis") }` and dependency locking with `LockMode.STRICT`. It has no `ignoreFailures`, `failOnNoDiscoveredTests`, `failOnNoMatchingFilter`, `excludeTestsMatching` or `enabled = false`.
  - `probe/core/gradle.lockfile`.
  - `.gitattributes` rules for `gradlew`, `gradlew.bat` and `*.jar`.

  Find out whether Gradle 9 needs an explicit `junit-platform-launcher` in `testRuntimeOnly`.

  · Check:
  - `cd probe && ./gradlew :core:test` runs on JDK 17.
  - Criteria `wrapper-pinned`, `toolchain-pinned` and `lock-refuses-drift` pass.
  - The build output contains the lock state error text that `lock-refuses-drift` expects: `Resolved 'org.jetbrains.kotlin:kotlin-stdlib:2.2.10' which is not part of the dependency lock state`, from Gradle 9.4.1 `DependencyLockingGraphVisitor.java:157`. If the wording differs, stop and report to the lead.
  - The Gradle XML results name each test as `name="<test>"` or `name="<test>()"`, which is the form `core-tests-pass` reads. If the form differs, stop and report to the lead.

## 2. Generators and profile

- [x] 2.1 Add `ProbeProfile.kt`, with every declared value of the blueprint table including `bedEnabled`, and `signal/Generator.kt`, `Sine.kt`, `PinkNoise.kt` and `SyncChirp.kt`. · Test:
  - `probe/core/src/test/kotlin/quietnook/probe/core/ProbeProfileTest.kt`: `declaredValuesMatchBlueprint`, which checks every value of the blueprint table.
  - `probe/core/src/test/kotlin/quietnook/probe/core/SignalGeneratorsTest.kt`: `sineIsPhaseContinuousAcrossBlocks`, `pinkNoiseIsRepeatableForASeed`, `pinkNoiseFallsThreeDecibelsPerOctave`, `everyGeneratorStaysWithinFullScale`, `syncChirpMatchesReferenceFromItsFrame` and `chirpInThePastIsRejected`. `chirpInThePastIsRejected` also asserts that a chirp overlapping a scheduled chirp throws.

## 3. Mixer

- [x] 3.1 Add `mix/Slot.kt`, `mix/Bus.kt` and `mix/RoomSet.kt`: the porch and café tone sets, with slot index 0 (the first slot, product slot 1) holding the bed and the tone at half the slot maximum each. Add the level curve and the envelope smoothing, with a test hook that exposes the gain envelope. · Test: `probe/core/src/test/kotlin/quietnook/probe/core/SlotBusTest.kt`
  - `levelZeroIsExactSilence`, `levelCurveIsMonotonic`, `invalidLevelOrSlotIsRejected` and `slotOneBedAndToneStayWithinSlotMaximum`.
  - `gainEnvelopeStepStaysWithinSmoothingSlope` checks that the gain reaches the target within 2 400 samples plus one block, and that no step exceeds the slope by more than 1e-6 of the slot maximum gain.
  - `sweepingOneSlotChangesOnlyItsOwnBand` sweeps each of the five slots of both stand-ins.
- [x] 3.2 Add to `mix/Mixer.kt`:
  - the porch stand-in at full envelope from frame 0;
  - the room switch, with linear envelopes whose sum is at most 1, retired gain exactly 0.0 and fade-in end exactly 1.0;
  - retirement, and the pool of 4 buses plus one spare, whose reused bus resets its generators at its start frame;
  - latest request wins;
  - the read-only counters `activeBusCount`, `busesStarted` and `cutFades`.

  · Test: `probe/core/src/test/kotlin/quietnook/probe/core/RoomSwitchTest.kt`
  - `switchRetiresOutgoingWithinIntervalBedOff` checks the rise and the fall between two consecutive 1 s windows, then −90 dBFS and one active bus.
  - `retirementWithBedMatchesNeverExistedReference` and `rapidSwitchesLeaveOneActiveBusAfterInterval`.
  - `fullPoolUsesSpareBusAndLatestRoomWins` checks the allocated-bytes counter, that `cutFades` rises by 1, and that the last room requested is the one heard.
  - `sameRoomSelectionChangesNothing`.
- [x] 3.3 Add the master mute gate after the chirp mix. · Test: `probe/core/src/test/kotlin/quietnook/probe/core/MuteGateTest.kt`
  - `muteReachesExactDigitalSilenceIncludingChirp`.
  - `mutedLevelChangesAreSilentAndUnmuteRestoresMix` checks that `busesStarted` is unchanged and that levels are within 0.1 dB of the same commands rendered without mute.
- [x] 3.4 Check the declared ceiling of −1 dBFS (0.8913) in the worst case and through the pool-full sequence. · Test: `probe/core/src/test/kotlin/quietnook/probe/core/PeakCeilingTest.kt` (`worstCaseStaysAtOrBelowCeiling`)

## 4. Analysis and allocation

- [x] 4.1 Add `analysis/Levels.kt` (peak dBFS, windowed RMS, digital silence by `== 0.0f`) and `analysis/Goertzel.kt` (rectangular window, amplitude-calibrated). · Test: `probe/core/src/test/kotlin/quietnook/probe/core/AnalysisTest.kt`
  - `peakRmsAndGoertzelMatchKnownSignals`: a full-scale sine reads 0 dBFS peak, −3.01 dBFS RMS and a 0 dBFS Goertzel level.
  - `digitalSilenceRejectsOneNonZeroSample`.
- [x] 4.2 Make the single-threaded render path allocation-free (preallocated buffers, no boxing, no per-block lambdas). · Test: `probe/core/src/test/kotlin/quietnook/probe/core/RenderAllocationTest.kt` (`steadyStateRenderAllocatesNothing`). The test first asserts that the runtime's input arguments contain `-XX:-DoEscapeAnalysis`.

## 5. CI and docs

- [x] 5.1 Add `.github/workflows/probe-core.yml` in the blueprint layout ("CI workflow layout"). · Check: criterion `ci-workflow-shape` exits 0, and the job succeeds on the PR head.
  - Job `probe-core` runs on `pull_request` with `paths` `probe/**` and `.github/workflows/probe-core.yml`, and with `permissions: contents: read`.
  - Steps, each one `- uses:` or `- run:` line, in this order: `actions/checkout@v4` with `persist-credentials: false`; `gradle/actions/wrapper-validation@e8fca55a592a1b6a1217db26eec54c8faaf5aceb` (v6.5.0); `actions/setup-java@v4` with `distribution: temurin` and `java-version: '17'`; `run: cd probe && ./gradlew :core:test`.
  - No `if:`, no `continue-on-error:` and no write permission.
- [x] 5.2 Add `cd probe && ./gradlew :core:test` to Build Commands in `.dev/project.md` and as a gate in `.orpus/protocol/process-contract.md` (owner-review by its own text). In both files, the label probe-only is on the same line as the command; the product stack stays undecided. Correct the sentences that say no code or test command exists (`.dev/project.md` Overview and Build Commands; the "no application code yet" sentence of the process contract) to say that the only code is the M0 probe and that the product stack stays undecided. In the first 20 lines of each test file, put a header comment saying the results are engineering evidence only and do not count for QN-01, QN-02 or an M0 threshold, and put a line in the PR body saying the same. · Check: criteria `probe-command-documented`, `test-headers-state-evidence-boundary` and `evidence-boundary-stated`; neither file chooses a stack.
- [x] 5.3 Before handoff, run criteria `no-media-files` and `no-personal-data`, and the gates `node .github/scripts/check-links.cjs` and `node "<dev-workflow plugin dir>/scripts/dev-spec.js" validate` from the repository root. · Check: all four exit 0.

---

## Notes

- 24 named tests, in 8 files. Criterion `core-tests-pass` requires at least 24 testcases, none skipped, failed or errored, and finds each of the 24 names in its class's result file. The review round added five more (29 in total): `profilesBeyondTheLevelBudgetAreRefused`, `muteRampIsLinearAndUnmuteMidRampStaysWithinMix`, `switchAfterAWaitingRoomStartedCutsAtOnce`, `reusedBusSoundsLikeANewOne` and `blockSizeDoesNotChangeOutput`.
- Offline render tests are engineering evidence for the core only. They never count for QN-01, QN-02 or any M0 threshold ([plan.md](plan.md), section 5).
- The gap finder moved to the trial kit (plan change 6), where it is tested on noise-filled gaps.
- The acceptance criteria are in [criteria.json](criteria.json).

## Notes for the coding part (tester, after rev 2)

- Build the porch-never-existed reference (`retirementWithBedMatchesNeverExistedReference`) and the café-only reference (`rapidSwitchesLeaveOneActiveBusAfterInterval`) from a `Bus` started at the café start frame with its generators reset. Do not build them from a plain `Mixer`, which starts in porch.
- In `probe/core/build.gradle.kts`, no comment may contain `ignoreFailures`, `excludeTestsMatching` or `enabled = false`, because `toolchain-pinned` reads comments too. The `jvmArgs(...)` call with `-XX:-DoEscapeAnalysis` stays on one line.
- In `probe/core`, `probe/gradle/libs.versions.toml` and `probe/settings.gradle.kts`, no comment may contain `import android.`, `androidx.`, `com.android.` or `plugins.android`, because `no-android-dependency` reads comments too.
- In `.github/workflows/probe-core.yml`:
  - no trailing comment on the `java-version` line;
  - no `push` trigger;
  - `paths` sits under `pull_request`;
  - Gradle flags between `./gradlew` and `:core:test` carry no value, so `--max-workers=2` is refused. The limits stay in `probe/gradle.properties`.
- Every `.kt` file under `probe/core/src/test`, helpers included, carries the evidence header in its first 20 lines.

## Notes from the coding part (dev)

- 5.1: criterion `ci-workflow-shape` passes, and the `probe-core` job passed on the first PR head (9dc6f02). The job now has `timeout-minutes: 15`.
- Gradle 9.4.1 needs no explicit `junit-platform-launcher`: the Kotlin plugin adds 1.10.1 to `testRuntimeOnly`, and it is in the lockfile.
- Allocation checks and the JIT: with the default tiers, the allocation tests failed intermittently on unchanged code (1 216 bytes in a fresh JVM; 816 bytes in one stored run; about 5 % of fresh-JVM runs with the earlier JIT warm-up). By the reviewer's reading of the HotSpot source, the bytes most likely come from HotSpot's C2 path: when it queues a C2 compile, the calling thread resolves the string constants of the class. That reading was not shown to account for every byte. The test JVM now runs C1 only (`-XX:TieredStopAtLevel=1`) beside `-XX:-DoEscapeAnalysis`, both asserted by `steadyStateRenderAllocatesNothing`; the JIT warm-up is gone. C1 has no escape analysis, so every allocation in the code is still counted. Measured after the change: 0 bytes in 60 of 60 fresh JVMs of the steady-state test and 20 of 20 of the pool-full test; one `FloatArray(1)` per render call still fails both.
- The change is not archived before the PR. Criterion `no-personal-data` excludes its own pattern file by the path `.dev/changes/probe-signal-core/criteria.json`; after an archive that file would sit under `.dev/archive/` and the criterion would match its own patterns.
