# Proposal: Play the probe core through a media service in a native activity

**Status**: draft

## Summary

Add `probe/engine`, an Android library (AAR) that plays the change 1 signal core on an `AudioTrack` render thread inside a Media3 `MediaSessionService`, with a lock-free command hand-off, basic instruments, an event log and a private export, and `probe/app`, a bare Compose Activity (APK) that drives it. CI builds both and keeps them as one artifact per PR head, so the tester and the Owner's phone use the same file. `trial.md` gives the adb procedure for the early device check. This is change 2 of the M0 plan ([plan](../probe-signal-core/plan.md), section 2).

## Motivation

The riskiest M0 unknown is whether audio keeps playing on a real, locked phone (critique B1 of the plan). Change 1 renders the probe sound on the JVM only. This change gets that sound onto the Owner's one phone as early as possible, for a 60-minute locked and unplugged trial on speaker that shows whether the process survives, whether there are underruns and how far the clock drifts. The plan's stop rule uses that result before the Expo shell is built (`plan.md:39`). Focus, route, recovery and session policy stay with change 4: the trial is valid without them when it runs in airplane mode with Do Not Disturb on and the phone untouched, and it reads a focus or route event during the run as a disturbed run.

## Requirements

### Problem Statement
The probe core cannot yet play on an Android device, so the early device check cannot run.

### Target Users
The Owner, who runs the early check on their phone; the M0 builder; the independent tester and reviewer.

### User Stories
1. As the Owner, I want an APK from CI and a written adb procedure so that I can run a 60-minute locked, unplugged trial on my phone and restore it afterwards.
2. As the builder, I want the core played by a render thread in a foreground media service, with instruments and an exportable log, so that survival, underruns and clock drift can be read after the trial.
3. As the tester, I want JVM tests, CI checks and emulator commands that fail when the work is missing, and an APK I do not rebuild, so that I can check the change on a clean checkout.
4. As the Owner, I want the manifest to ask for nothing beyond what the trial needs, with no network permission and no personal data in the export, so that the probe on my personal phone reads and sends nothing.

### Success Criteria
- [ ] The engine and app build on Gradle 9.4.1, AGP 9.2.1, Kotlin 2.2.10 and JDK 17 with compileSdk 37, targetSdk 36, minSdk 24, Media3 1.11.2, Compose BOM 2026.09.00 and activity-compose 1.13.1; every dependency is locked strictly and verified by SHA-256; lock drift and a tampered checksum each fail the build.
- [ ] The render thread writes 480-frame blocks of 48 000 Hz mono float to a streaming `AudioTrack` with a buffer of at least 9 600 frames, takes no lock and allocates nothing in steady state, and counts and completes short writes.
- [ ] Commands pass from the main thread to the render thread through a 256-record lock-free ring: one million commands from a producer thread arrive once and in order at a consumer thread; a full ring refuses without blocking; a second producer thread is refused; invalid commands never enter the ring.
- [ ] Playback starts only with an Activity visible, then the service stays in the foreground with type media playback and keeps rendering with the screen off; Play in the background is refused and logged without a crash.
- [ ] The APK's merged manifest requests exactly the three permissions of the blueprint, no network permission, exports exactly the launcher Activity and three `DUMP`-protected components, keeps the session service unexported, removes Media3's `ACCESS_NETWORK_STATE` and `BluetoothValidationActivity`, turns backup off, and uses the application ID `quietnook.internal.probe.nativeshell`.
- [ ] Instruments record underruns (1 s), short writes, `AudioTrack` timestamps (5 s), render CPU, worst block, levels and bus counts (1 s), service, screen, power and command events, the previous exit reason (API 30+) and device samples (60 s), as offsets from run start with no time of day; a full event ring drops and counts.
- [ ] The export is allowlisted JSON lines that refuse any other kind or field and hold no personal data pattern, readable only through a `DUMP`-protected provider, also after a force-stop.
- [ ] CI job `probe-android` builds from the PR head, runs the engine tests, checks the APK manifest and keeps the APK, AAR, core JAR and `SHA256SUMS` as `probe-android-<head sha>`; the APK is debug-signed on the runner, never with a stored secret.
- [ ] On the probe AVD the CI APK plays, survives 60 s with the screen off, stops and exports; Play in the background is refused.
- [ ] `trial.md` gives every step of the early check, what is recorded, and the rules for pass, fail and can't check yet; its results are not merge criteria.
- [ ] The engine test headers, `trial.md` and the PR body state the evidence boundary.

### Constraints
- Toolchain and SDK levels from the plan (rules 2 to 4, section 3); no version changes without a new rev.
- `probe/core` is not edited and stays free of Android (change 1's scope).
- No network permission or network code; no route names or addresses read; no time of day stored (`plan.md:131-138`).
- No image, audio, video or font file; no launcher icon file.
- Public repository: no machine path, email, session ID, secret or keystore; `local.properties` ignored.
- Release, store publication and distribution need separate Owner decisions (D8): the APK is a CI artifact for the tester and the Owner's own phone only, signed with a throwaway debug key.
- JVM, CI and emulator results and the early check are engineering evidence only, outside the Expo and native comparison (`plan.md:7`, `plan.md:21`).
- Criteria commands write no tracked file and avoid shell forms the reviewer hook misreads.

### Open Questions
Each has the default this proposal uses. None blocks writing the code; Q8 and Q10 block the phone run, not the merge.

- Q1 Trial preset levels. Default: porch stand-in, bed on, levels [64, 38, 33, 12, 47], the illustrative R vector (`DATA_MODEL.md:3`, `:12`).
  - If other levels: change `ProbeAudioConfig` and criterion `audio-values-declared` in a new rev.
- Q2 Wake lock. Default: no `WAKE_LOCK`; while an `AudioTrack` plays the system keeps the device awake for it, and the trial shows whether that holds on this phone.
  - If underruns appear only when locked: a later change adds a partial wake lock with the trial as its reason, and the manifest criterion changes in that change's rev.
- Q3 Session service export. Default: `exported="false"` with only the `androidx.media3.session.MediaSessionService` action, which keeps out other apps' controllers and playback resumption.
  - If Media3 needs it exported (the emulator smoke fails to play or shows no media notification): a new rev sets `exported="true"` with the same single action.
- Q4 `BluetoothValidationActivity` from Media3 session 1.11.2. Default: removed with `tools:node="remove"`; the probe serves no Bluetooth media URIs.
  - If the lead prefers to keep library components: keep it (it is protected by a privileged permission) and add it to the expected exported set.
- Q5 How the app consumes the engine. Default: project dependency in this change; the AAR, its SHA-256 and the core JAR are still kept by CI. Consumption by coordinate from a local Maven directory (plan rule 1) arrives with the Expo shell in change 5, when there are two consumers.
- Q6 Audio focus. Default: not requested in this change; focus belongs to change 4. The trial runs in airplane mode with Do Not Disturb on, and any call or other sound during the run makes it "can't check yet".
- Q7 Application ID. Default: `quietnook.internal.probe.nativeshell` (plan L15 settles two temporary internal IDs; the string is this proposal's).
- Q8 Owner: plan O7 (phone model and Android version) and O4 (consent to use the personal phone, Do Not Disturb, airplane mode, uninstall and restore). Needed before the phone run.
- Q9 `AudioTrack` buffer. Default: at least 9 600 frames (200 ms), performance mode not set; a probe value, not a product value.
- Q10 Owner: trial media volume. Default: about half the maximum media volume index, chosen by the Owner and recorded; exposure limits are frozen only in change 3 (M0-T24).
- Q11 Change 1's criterion `no-android-dependency` reads `probe/settings.gradle.kts` and `probe/gradle/libs.versions.toml`, which this change extends with Android entries. Default: that check belongs to change 1's contract; this contract checks instead that `probe/core` is unchanged and free of Android. The lead confirms.
- Q12 CI action majors. Default: `actions/checkout@v4`, `actions/setup-java@v4` and `actions/upload-artifact@v4`, as the repository and change 1 use, although v7, v6 and v7 exist.
- Q13 Android SDK on CI. Default: the runner's own `sdkmanager` installs platform 37.0 and build tools 37.0.0; no third-party action.
  - If the runner lacks it: a new rev adds `android-actions/setup-android` pinned by commit.
- Q14 Plain Views instead of Compose. Default: Compose with BOM 2026.09.00 (plan L5; the remount driver swaps Compose content). Views would drop about 40 artifacts from the build and the verification file.

### Settled decisions
None yet.

## Scope

### In Scope

- `probe/engine` (AAR): `ProbeAudioConfig`, command ring and validator, render loop and thread, `AudioTrack` sink, event ring, logger thread, device sampler, exit reasons, export schema and writer, `SimpleBasePlayer`, `MediaSessionService`, controller, visibility, adb receiver, export provider, manifest
- `probe/app` (APK): Compose Activity and screen, English and Vietnamese strings, data extraction rules, manifest removals
- Root build, settings, catalog, properties, `.gitignore`, lockfiles, verification metadata
- 16 engine JVM tests in 6 files
- CI job `probe-android` and its artifact
- `trial.md`: emulator smoke setup and the early device check procedure
- Probe-only Android build command in `.dev/project.md` and the process contract

### Out of Scope

- Separate change: threshold freeze and trial protocol (Owner review) — plan change 3
- Separate change: session policy with clock, pause, checkpoint, focus, route, retry and recovery adapters — plan change 4
- Separate change: Expo shell and consumption of the AAR by coordinate — plan change 5
- Separate change: adb trial kit scripts, capture analysis and gap finder — plan change 6
- Running the early device check itself (no PR; noted in the change 3 PR), and the throwaway Expo build that proves an Expo module consumes the AAR
- Sync chirps, recorder capture, wired and Bluetooth routes, remount and recreation drivers, UI stall and command latency instruments
- Any signing key, store listing, release or distribution beyond the CI artifact
- Edits to `probe/core` or to change 1's plan

## Affected Areas

| Area | Impact |
|------|--------|
| `probe/engine/` (new) | Android library: render, commands, instruments, export, session |
| `probe/app/` (new) | Android application: bare Compose Activity |
| `probe/build.gradle.kts`, `probe/gradle/verification-metadata.xml` (new) | Shared plugins; artifact checksums |
| `probe/settings.gradle.kts`, `probe/settings-gradle.lockfile`, `probe/gradle/libs.versions.toml`, `probe/gradle.properties`, `probe/.gitignore` | Android repositories, modules, versions, AndroidX, `local.properties` ignored |
| `.github/workflows/probe-android.yml` (new) | CI job `probe-android` and artifact |
| `.dev/project.md`, `.orpus/protocol/process-contract.md` | Probe-only Android build gate (the process contract is owner-review by its own text) |
| `.dev/changes/probe-audio-service/` | This proposal, `trial.md`, `criteria.json` |

## Dependencies

- Change 1 (`probe-signal-core`) merged to main, including its `Mixer`; this branch starts from change 1 and merges main after it lands
- D8 (`docs/context.md:14`); the plan's Owner approval of M0
- JDK 17 and the Android SDK (platform 37.0, build tools 37.0.0) for builders and the tester; the probe AVD image for the emulator criteria
- For the phone run only: Owner answers Q8 and Q10

## Risks

| Risk | Mitigation |
|------|------------|
| Change 1's `Mixer` API moves while it is coded | Use only the API in change 1's blueprint, behind `MixTarget` |
| AGP 9.2.1, built-in Kotlin, the Compose compiler and change 1's Kotlin JVM plugin do not configure together, or the app resolves a Kotlin standard library above 2.2.x | Root build declares all plugins once; task 1.1 stops and reports to the lead |
| The unexported service breaks Media3 (Q3) | The emulator smoke plays through the same path |
| Locked playback underruns or the vendor kills the service | That is the trial's question; the plan's stop rule applies |
| A personal phone's logs or settings are exposed or left changed | Only the probe's own log lines are collected; every changed setting is recorded and restored; files stay outside the repository |
| CI runner lacks the SDK tools | Task 5.1 stops and reports (Q13) |
| Criteria commands rejected by the reviewer hook | Commands avoid the forms the hook misread in change 1, write only to temp folders, and were run on the absent work in bash and zsh |

## Decision Rationale (WHY)

### Why a project-dependency AAR, a Media3 session service and a DUMP-protected adb surface?

**Context:** The early device check needs the core playing in a foreground service on one phone, controlled and read over adb, without a recorder and before the Expo shell exists.
**Decision:** An Android library that owns the render thread, instruments and export, played by a `SimpleBasePlayer` in a Media3 `MediaSessionService`, driven by a bare Compose Activity in the same Gradle build, with a `DUMP`-protected receiver and provider for adb.
**Alternatives:** A plain `Service` with a hand-made media notification (Media3 is what both shells will use and is pinned by the plan); ExoPlayer with a custom renderer (more code and dependencies for generated audio); plain Views (Q14); consuming the AAR by coordinate now (Q5); exporting through `dumpsys` (fails when the service is stopped, critique N13).
**Trade-offs:** The Compose and AndroidX dependency set is large for a bare screen; the service runs without audio focus until change 4; the first phone run waits for the Owner's answers.
