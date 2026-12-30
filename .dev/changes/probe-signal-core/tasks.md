# Tasks: probe-signal-core

## Progress: [0/11]

## 1. Toolchain

- [ ] 1.1 Create `probe/settings.gradle.kts` (includes `:core`), `probe/gradle.properties` (`org.gradle.jvmargs=-Xmx1g`, `org.gradle.workers.max=2`, so every build, the contract commands included, stays within 1 GB of heap and 2 workers), `probe/gradle/libs.versions.toml` (Kotlin 2.2.10), the Gradle 9.4.1 wrapper (`probe/gradlew`, `probe/gradlew.bat`, `probe/gradle/wrapper/*`, `distributionSha256Sum=2ab2958f2a1e51120c326cad6f385153bb11ee93b3c216c5fccebfdfbb7ec6cb`), `probe/core/build.gradle.kts` (`jvmToolchain(17)`, JUnit Platform, `kotlin("test")`, Kotlin `allWarningsAsErrors` for compiler warnings only, `tasks.test { jvmArgs("-XX:-DoEscapeAnalysis") }`, dependency locking with `LockMode.STRICT`), `probe/core/gradle.lockfile`, and `.gitattributes` rules for `gradlew`, `gradlew.bat` and `*.jar`. If the build fails on this pairing, stop and report to the lead; do not change versions. · Check: `cd probe && ./gradlew :core:test` runs on JDK 17; criteria `wrapper-pinned`, `toolchain-pinned`, `lock-refuses-drift`; confirm that the build output contains Gradle's lock state error text that `lock-refuses-drift` expects (`Resolved 'org.jetbrains.kotlin:kotlin-stdlib:2.2.10' which is not part of the dependency lock state`, from Gradle 9.4.1 `DependencyLockingGraphVisitor.java:157`); if the wording differs, stop and report to the lead

## 2. Generators and profile

- [ ] 2.1 Add `ProbeProfile.kt` (every declared value, including `bedEnabled`) and `signal/Generator.kt`, `Sine.kt`, `PinkNoise.kt`, `SyncChirp.kt` · Test: `probe/core/src/test/kotlin/quietnook/probe/core/SignalGeneratorsTest.kt` (`sineIsPhaseContinuousAcrossBlocks`, `pinkNoiseIsRepeatableForASeed`, `pinkNoiseFallsThreeDecibelsPerOctave`, `everyGeneratorStaysWithinFullScale`, `syncChirpMatchesReferenceFromItsFrame`, `chirpInThePastIsRejected`)

## 3. Mixer

- [ ] 3.1 Add `mix/Slot.kt`, `mix/Bus.kt`, `mix/RoomSet.kt` (porch and café tone sets, slot 1 bed and tone at half the slot maximum each), level curve and envelope smoothing, with a test hook that exposes the gain envelope · Test: `probe/core/src/test/kotlin/quietnook/probe/core/SlotBusTest.kt` (`levelZeroIsExactSilence`, `levelCurveIsMonotonic`, `gainEnvelopeStepStaysWithinSmoothingSlope`, `sweepingOneSlotChangesOnlyItsOwnBand`, `invalidLevelOrSlotIsRejected`, `slotOneBedAndToneStayWithinSlotMaximum`)
- [ ] 3.2 Add room switch, linear envelopes with sum at most 1, retirement, the pool of 4 buses plus one spare, and latest-request-wins to `mix/Mixer.kt` · Test: `probe/core/src/test/kotlin/quietnook/probe/core/RoomSwitchTest.kt` (`switchRetiresOutgoingWithinIntervalBedOff`, `retirementWithBedMatchesNeverExistedReference`, `rapidSwitchesLeaveOneActiveBusAfterInterval`, `fullPoolUsesSpareBusAndLatestRoomWins`, `sameRoomSelectionChangesNothing`)
- [ ] 3.3 Add the master mute gate after the chirp mix · Test: `probe/core/src/test/kotlin/quietnook/probe/core/MuteGateTest.kt` (`muteReachesExactDigitalSilenceIncludingChirp`, `mutedLevelChangesAreSilentAndUnmuteRestoresMix`)
- [ ] 3.4 Check the declared ceiling in the worst case · Test: `probe/core/src/test/kotlin/quietnook/probe/core/PeakCeilingTest.kt` (`worstCaseStaysAtOrBelowCeiling`)

## 4. Analysis and allocation

- [ ] 4.1 Add `analysis/Levels.kt` (peak dBFS, windowed RMS, digital silence) and `analysis/Goertzel.kt` · Test: `probe/core/src/test/kotlin/quietnook/probe/core/AnalysisTest.kt` (`peakRmsAndGoertzelMatchKnownSignals`, `digitalSilenceRejectsOneNonZeroSample`)
- [ ] 4.2 Make the single-threaded render path allocation-free (preallocated buffers, no boxing, no per-block lambdas) · Test: `probe/core/src/test/kotlin/quietnook/probe/core/RenderAllocationTest.kt` (`steadyStateRenderAllocatesNothing`)

## 5. CI and docs

- [ ] 5.1 Add `.github/workflows/probe-core.yml`: job `probe-core` on `pull_request` touching `probe/**` or the workflow, `permissions: contents: read`, `actions/checkout@v4` with `persist-credentials: false`, `gradle/actions/wrapper-validation@e8fca55a592a1b6a1217db26eec54c8faaf5aceb` (v6.5.0), `actions/setup-java@v4` Temurin 17, `cd probe && ./gradlew :core:test` · Check: the job succeeds on the PR head
- [ ] 5.2 Add `cd probe && ./gradlew :core:test` to Build Commands in `.dev/project.md` and as a gate in `.orpus/protocol/process-contract.md` (owner-review by its own text), labelled probe-only in both (the product stack stays undecided). Correct the sentences that say no code or test command exists (`.dev/project.md` Overview and Build Commands; the "no application code yet" sentence of the process contract) to say that the only code is the M0 probe and that the product stack stays undecided. Put a header comment in each test file and a line in the PR body saying the results are engineering evidence only · Check: criterion `evidence-boundary-stated`; both files name the command as probe-only and choose no stack
- [ ] 5.3 Before handoff, run criteria `no-media-files` and `no-personal-data`, and the gates `node .github/scripts/check-links.cjs` and `node "<dev-workflow plugin dir>/scripts/dev-spec.js" validate` from the repository root · Check: all four exit 0

---

## Notes

- 23 tests in total; criterion `core-tests-pass` requires at least 23 and none skipped.
- Offline render tests are engineering evidence for the core only. They never count for QN-01, QN-02 or any M0 threshold ([plan.md](plan.md), section 5).
- The gap finder moved to the trial kit (plan change 6), where it is tested on noise-filled gaps.
- Draft acceptance criteria are in [criteria.json](criteria.json).
