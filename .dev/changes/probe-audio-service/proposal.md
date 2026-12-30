# Proposal: Play the probe core through a media service in a native activity

**Status**: approved

Revised 2026-12-30 after the critique of 062fe0e and the lead's decisions on it, and again after the tester's review of the draft criteria (see "Settled decisions").

## Summary

Add `probe/engine`, an Android library (AAR) that plays the change 1 signal core on an `AudioTrack` render thread inside a Media3 `MediaSessionService`, with a lock-free command hand-off, instruments, an event log and a private export, and `probe/app`, a bare platform Activity with plain Views (APK) that offers Play, Stop and one fixed preset. CI builds and checks both and prints their SHA-256; it uploads nothing, because the Owner allows no APK on GitHub in any form. The tester builds the APK once per head, and the emulator checks, the rehearsal and the phone use that one file. `trial.md` gives the adb procedure for the early device check, with a reader script and a rehearsal on the emulator. This is change 2 of the M0 plan ([plan](../probe-signal-core/plan.md), section 2). The five sliders, the room switch and mute move to a new change 2b before change 5.

## Motivation

The riskiest M0 unknown is whether audio keeps playing on a real, locked phone (critique B1 of the plan). Change 1 renders the probe sound on the JVM only. This change gets that sound onto the Owner's one phone as early as possible, for a 60-minute locked and unplugged trial on the built-in speaker. The trial shows whether the process stays alive and in the foreground, whether it keeps rendering in real time without underruns in the app's buffer, whether Android 17 silences it, and how far the phone's clocks drift. Without a recorder it shows that audio was submitted and presented without interruption, and the Owner confirms hearing it before and after the window; it does not show that the sound was heard throughout. The plan's stop rule uses the result before the Expo shell is built (`plan.md:39`). Focus, route handling, recovery and session policy stay with change 4. The trial needs none of them when the phone is in airplane mode with Wi-Fi, Bluetooth and Do Not Disturb set, untouched, and the probe records the output device type every second: a route other than the built-in speaker makes the run "can't check yet".

## Requirements

### Problem Statement
The probe core cannot yet play on an Android device, so the early device check cannot run.

### Target Users
The Owner, who runs the early check on their phone; the M0 builder; the independent tester and reviewer.

### User Stories
1. As the Owner, I want an APK tied to the reviewed head, its hash, and a written adb procedure so that I can run a 60-minute locked, unplugged trial on my phone and restore it afterwards.
2. As the builder, I want the core played by a render thread in a foreground media service, with instruments and an exportable log, so that survival, continuity, underruns and clock drift can be read after the trial.
3. As the tester, I want JVM tests, CI checks, emulator commands and a rehearsal of the phone procedure that fail when the work is missing, so that I can check the change on a clean checkout before any phone run.
4. As the Owner, I want the manifest to ask for nothing beyond what the trial needs, with no network permission and no personal data in the export, so that the probe on my personal phone reads and sends nothing.

### Success Criteria
- [ ] The engine and app build on Gradle 9.4.1, AGP 9.2.1, Kotlin 2.2.10 and JDK 17 with compileSdk 37, targetSdk 36, minSdk 24 and Media3 1.11.2, with no Compose; every dependency is locked strictly and verified by SHA-256, both `aapt2` jars included, with `verify-metadata` on and verification never turned off; lock drift and a tampered checksum each fail the build; R8 stays on within the 1 GB Gradle heap.
- [ ] The render thread writes 480-frame blocks of 48 000 Hz mono float to a streaming `AudioTrack` with a buffer of `max(getMinBufferSize, 38 400)` bytes, takes no lock and allocates nothing in steady state (measured in a test JVM with `-XX:-DoEscapeAnalysis` and `-XX:TieredStopAtLevel=1`), completes short writes and ends on a write error.
- [ ] Only the render thread creates, writes and releases its track; Stop never blocks the main thread; Play is refused until the previous loop ended; Stop then Play keeps one live loop.
- [ ] Commands pass from the main thread to the render thread through a 256-record lock-free ring: one million commands from a producer thread arrive exactly once and in order at a consumer thread, also with a slowed producer or consumer; a full ring refuses without blocking; a second producer or consumer thread is refused; invalid commands never enter the ring.
- [ ] Playback starts only with an Activity visible; then the service is in the foreground with type media playback, keeps rendering with the screen off and on battery, and leaves the foreground at once after Stop; Play in the background is refused and logged without a crash.
- [ ] The APK's merged manifest requests exactly the three permissions of the blueprint, no network permission, exports exactly the launcher Activity and three `DUMP`-protected components, keeps the session service unexported, removes Media3's `ACCESS_NETWORK_STATE` and `BluetoothValidationActivity`, turns backup off, and uses the application ID `quietnook.internal.probe.nativeshell`.
- [ ] Instruments come from three single-writer sources (render ring, main-thread queue, logger samples) and record per second the underrun count, foreground state, service type, keyguard, media volume and output device type, plus timestamps every 10 s, render statistics, short writes and errors, lifecycle events, the previous exit reason (API 30+) and device samples (60 s), as offsets from run start with no time of day.
- [ ] The export is allowlisted JSON lines that refuse any other kind or field and hold no personal data pattern, readable only through a `DUMP`-protected provider for valid run IDs, also after a force-stop, with at most 3 s of records lost.
- [ ] CI job `probe-android` builds from the PR head with commit-pinned actions, runs the core and engine tests, checks the APK manifest and prints the SHA-256 of the APK and AAR; it has no publishing step of any kind, no write permission and reads no secret.
- [ ] The tester builds the APK once per head from a clean checkout; every other APK check, the rehearsal and the phone refuse any file that is not that build of the head being evaluated. The lead keeps that file in a lasting folder from the day the evaluation passes; a lost file needs a new evaluation.
- [ ] On the probe AVD the APK built for the head plays, stops and plays again, keeps rendering with power off and the screen off, keeps its log through a force-stop, serves nothing for invalid run IDs, and refuses Play in the background.
- [ ] `trial.md` gives every step of the early check with fallbacks, the reader script's interface and rules that need positive evidence for every pass; the reader takes every judged value from a collected file, never passes on zero samples, and ends with one RUN line and exit code; its unit cases (at least 25) pass without a device and fail on a broken copy of the reader; the procedure is rehearsed on the AVD with the listening answers recorded as typed test inputs; its results are not merge criteria.
- [ ] The engine test headers, `trial.md` and the PR body state the evidence boundary.

### Constraints
- Toolchain and SDK levels from the plan (rules 2 to 4, section 3); no version changes without a new rev.
- `probe/core` is not edited and stays free of Android (change 1's scope).
- No network permission or network code; no device product names or addresses read; no time of day stored (`plan.md:131-138`).
- No image, audio, video or font file; no launcher icon file.
- Public repository: no machine path, email, session ID, secret or keystore; `local.properties` ignored.
- Release, store publication and distribution need separate Owner decisions (D8). No APK, AAR or JAR goes to GitHub in any form (Owner decision, 2026-12-30); the APK is signed with the building machine's debug key and stays on the tester's machine and the Owner's phone.
- JVM, CI and emulator results and the early check are engineering evidence only, outside the Expo and native comparison (`plan.md:7`, `plan.md:21`).
- Criteria commands write no tracked file and avoid shell forms the reviewer hook misreads.

### Open Questions
Each has the default this proposal uses. None blocks writing the code. Q8, Q10 and the consent in Q8 block the phone run, not the merge.

- Q1 Trial preset levels. Default: porch stand-in, bed on, levels [64, 38, 33, 12, 47], the illustrative R vector (`DATA_MODEL.md:3`, `:12`).
  - If other levels: change `ProbeAudioConfig` and test `declaredAudioValuesMatchBlueprint` in a new rev.
- Q2 Wake lock. Default: no `WAKE_LOCK`; while an `AudioTrack` plays the system keeps the device awake for it, and the trial's Continuity and Underruns rows show whether that holds on this phone.
  - If they fail only when locked: a later change adds a partial wake lock with the trial as its reason, and the manifest criterion changes in that change's rev.
- Q3 Session service export. Default: `exported="false"` with only the `androidx.media3.session.MediaSessionService` action. Media3 resolves its own session token with a query limited to the app's package; system controls use the platform token.
  - If the emulator criteria fail to play or show no media notification: a new rev sets `exported="true"` with the same single action.
- Q4 `BluetoothValidationActivity` from Media3 session 1.11.2. Default: removed with `tools:node="remove"`; the probe serves no Bluetooth media URIs.
- Q5 How the app consumes the engine. Default: project dependency in this change; CI still builds the AAR and prints its SHA-256. Consumption by coordinate from a local Maven directory (plan rule 1) arrives with the Expo shell in change 5, when there are two consumers.
- Q6 Audio focus. Default: not requested in this change; focus belongs to change 4. The trial runs in airplane mode with Wi-Fi and Bluetooth off and Do Not Disturb on priority, and requires the built-in speaker route for the whole window. Without a recorder, the trial shows that audio was submitted and presented without interruption, not that it was heard throughout; the Owner's listening before and after the window is the only check that it was audible.
- Q7 Application ID. Default: `quietnook.internal.probe.nativeshell` (plan L15 settles two temporary internal IDs; the string is this proposal's).
- Q8 Owner: plan O7 (phone model and Android version) and O4 (consent to use the personal phone, Do Not Disturb, airplane mode, Wi-Fi and Bluetooth off, uninstall and restore). Also: may the phone's model name appear in the public PR, or only in a private note? Default: until the Owner answers, the PR names only the Android version and SDK level. Needed before the phone run.
- Q9 `AudioTrack` buffer. Default: `max(getMinBufferSize, 9 600 × 4)` bytes (at least 200 ms), performance mode not set; the real size in frames is logged. A probe value, not a product value.
- Q10 Owner: the probe plays aloud on the built-in speaker for over an hour. Default volume: about half the maximum media index, chosen by the Owner and recorded; exposure limits are frozen only in change 3 (M0-T24). The Owner confirms the volume and the duration before the run.
Q11, Q12, Q13, Q14 and Q15 (the public APK) are settled below.

### Settled decisions
Owner decision, 2026-12-30, relayed by the lead to this branch.

| ID | Decision | Supersedes |
|---|---|---|
| Q15 (B7) | No APK on GitHub in any form, neither workflow artifact nor release, because the repository is public. The AAR and core JAR are not uploaded either. CI builds, checks and prints the SHA-256 only. The tester builds the APK locally once per head that needs the emulator or the phone; that one build serves every APK criterion, and the phone uses the same file, compared by SHA-256 before install. Final. | The 062fe0e artifact `probe-android-<head sha>` kept 30 days, and the critic's 7-day upload design |

Lead decisions on the critique of 062fe0e, 2026-12-30 (dispatch to this branch). They change the 062fe0e draft as listed.

| ID | Decision | Supersedes |
|---|---|---|
| N1 | Smaller scope: Play, Stop, one fixed preset, instruments, log, export, manifest and the trial. The five sliders, room switch and mute, on screen and over adb, move to new change 2b between the early check and change 5. The command ring and its two-thread test stay. | 062fe0e scope with sliders, room switch, mute and their adb actions |
| Q14 | Plain Views in this change; Compose arrives with change 2b and the native shell (plan L5). | Compose with BOM 2026.09.00 |
| Q12 | Current action majors pinned to a commit: checkout v7.0.1, setup-java v6.3.0; wrapper validation stays at its pinned commit. | `@v4` tags |
| Q13 | Answered: the Ubuntu 24.04 runner image has platform `android-37.0` and build tools 37.0.0. No SDK install step. | Install with the runner's `sdkmanager` |
| N11 | R8 stays on. If the 1 GB heap is too little, stop and report. | — |
| N12 | About 20 criteria; no spec item without proof. After the tester's review the contract has 24, the new ones each closing a gap the review found (`process-gates`, `trial-reader-cases`). | 27 criteria |
| Trial | Every pass needs positive evidence; an absent record is never a pass. | Pass on absence of bad records |

Lead decisions on the tester's review of the draft criteria, 2026-12-30 (dispatch to this branch).

| ID | Decision | Supersedes |
|---|---|---|
| Q11 | Confirmed: change 1's criterion `no-android-dependency` belongs to change 1's contract. This contract checks instead that `probe/core` is unchanged and free of Android (`core-stays-jvm-and-untouched`). | Open question Q11 |
| F2 | Evaluation scratch goes under `.orpus/reports/mutants/<head12>` (the six breaks), `.orpus/reports/mutants/lock-<head12>` (lock and verification drift), `.orpus/reports/<criterion id>-<head12>` (manifest and emulator criteria) and `.orpus/reports/rehearsal-<head12>` (rehearsal), each deleted at the end and never committed. The APK folder `qn-probe-<head sha>` is the one write outside `.orpus/reports/`. | Temp folders from `mktemp` |
| F3 | Six named-test breaks: the four of 2e1eec6, an allocation in the block path and Play starting a second loop while the first is stopping. | Four breaks |
| F4, F5 | No result may rest on a hand-typed value that the reader can take from a collected file or the export. Zero samples in the window is never Pass. The reader prints one final RUN line with an exit code. New criterion `trial-reader-cases`. | Typed SDK, volume, crash count and line counts; no run result line |
| F6 | The rehearsal's listening answers are typed test inputs and are recorded as such, never as listening. | The tester listens on the Mac |
| APK custody | Right after the evaluation passes, the lead copies the APK and its `.sha256` to a lasting folder outside the repository and checks the hash there and before install. A lost file needs a new evaluation of the APK criteria for a new build of the same head. | APK only in the temp folder |
| Test JVM | The engine's test JVM runs with `-XX:-DoEscapeAnalysis` and `-XX:TieredStopAtLevel=1`, as change 1's does, because C2 compilation gave false allocation counts; the allocation test asserts both. | `-XX:-DoEscapeAnalysis` alone |

## Scope

### In Scope

- `probe/engine` (AAR): `ProbeAudioConfig`, command ring and validator, render event ring, main event queue, render loop, render session and thread, `AudioTrack` sink, periodic sampler, logger thread, Android probes, exit reasons, export schema, writer and run IDs, `SimpleBasePlayer`, `MediaSessionService`, controller, visibility, adb receiver for PLAY and STOP, export provider, manifest
- `probe/app` (APK): platform Activity with plain Views (Play, Stop, status text), English and Vietnamese strings, data extraction rules, manifest removals
- Root build, settings, catalog, properties, `.gitignore`, lockfiles, verification metadata
- 34 engine JVM tests in 8 files
- CI job `probe-android` and `probe/scripts/check_apk_manifest.py`
- `trial.md`, `trial_read.py` and `trial_read_test.py`: emulator smoke setup, the early device check procedure, the reader, its unit cases and the AVD rehearsal
- Probe-only Android build command in `.dev/project.md` and the process contract
- The plan's section 2 update for change 2b (task 6.4, after change 1 merges)

### Out of Scope

- New change 2b `feat/probe-mix-controls`: Compose probe screen, five level sliders, stand-in switch and mute, on screen and over adb
- Separate change: threshold freeze and trial protocol (Owner review) — plan change 3
- Separate change: session policy with clock, pause, checkpoint, focus, route, retry and recovery adapters — plan change 4
- Separate change: Expo shell and consumption of the AAR by coordinate — plan change 5
- Separate change: adb trial kit scripts, capture analysis and gap finder — plan change 6
- Running the early device check itself (no PR; noted in the change 3 PR), and the throwaway Expo build that proves an Expo module consumes the AAR
- Sync chirps, recorder capture, wired and Bluetooth routes, remount and recreation drivers, UI stall and command latency instruments
- Any artifact upload or GitHub release, signing key, store listing or distribution (Owner decision Q15 and D8)
- Edits to `probe/core`

## Affected Areas

| Area | Impact |
|------|--------|
| `probe/engine/` (new) | Android library: render, commands, instruments, export, session |
| `probe/app/` (new) | Android application: bare Activity with plain Views |
| `probe/build.gradle.kts`, `probe/gradle/verification-metadata.xml` (new) | Shared plugins; artifact checksums |
| `probe/settings.gradle.kts`, `probe/settings-gradle.lockfile`, `probe/gradle/libs.versions.toml`, `probe/gradle.properties`, `probe/.gitignore` | Android repositories, modules, versions, AndroidX, `local.properties` ignored |
| `probe/scripts/check_apk_manifest.py` (new) | Manifest check that CI runs |
| `.github/workflows/probe-android.yml` (new) | CI job `probe-android`, no publishing step |
| `.dev/project.md`, `.orpus/protocol/process-contract.md` | Probe-only Android build gate (the process contract is owner-review by its own text) |
| `.dev/changes/probe-signal-core/plan.md`, `.dev/changes/probe-signal-core/blueprint.md` | Plan section 2: change 2 row and new row 2b; blueprint: one-line correction that every `Mixer` call, chirps included, happens on the render thread (task 6.4, after change 1 merges) |
| `.dev/changes/probe-audio-service/` | This proposal, `trial.md`, `trial_read.py`, `trial_read_test.py`, `criteria.json` |

## Dependencies

- Change 1 (`probe-signal-core`) merged to main, including its `Mixer`; this branch starts from change 1 and merges main after it lands
- D8 (`docs/context.md:14`); the plan's Owner approval of M0
- JDK 17 and the Android SDK (platform 37.0, build tools 37.0.0) for builders and the tester; an arm64 Mac for the two-thread tests; the probe AVD image for the emulator criteria
- For the phone run only: Owner answers Q8 and Q10

## Risks

| Risk | Mitigation |
|------|------------|
| Change 1's `Mixer` API moves while it is coded | Use only the API in change 1's blueprint, behind `MixTarget` |
| AGP 9.2.1 with built-in Kotlin and change 1's Kotlin JVM plugin do not configure together, R8 exceeds the 1 GB heap, or the app resolves a Kotlin standard library above 2.2.x | Root build declares all plugins once; task 1.1 stops and reports to the lead |
| The unexported service breaks Media3 (Q3) | The emulator criteria play, stop and play through the same path |
| Android 17 silences the app without an exception | Continuity, Heard and the Hardening row fail the run |
| A phone that wakes its screen on unplug voids every run | Unplug first, wait 5 s and check that the screen is on, then the power button (the last screen-off counts); a 2-minute unplug check before the day |
| Locked playback underruns or the vendor kills the service | That is the trial's question; the plan's stop rule applies |
| A personal phone's logs or settings are exposed or left changed | Only the probe's own log lines are kept; the two `dumpsys audio` files are read by the reader for the dump time, the players, the banned uids, the playback activity log and the hardening log, no reason quotes their text (only a line number and the kind of problem), and they are deleted after the reading; every changed setting is recorded and restored, Do Not Disturb to its recorded mode; files stay outside the repository |
| The wrong APK reaches the phone | Built locally from a clean head; SHA-256 recorded at build and compared before every install |
| macOS cleans the temp folder before the phone is available | The lead copies the APK to a lasting folder right after the evaluation passes; a lost file needs a new evaluation, never a silent rebuild |
| The reader passes a run on thin or mistyped evidence | Coverage counts in the window, the export's run ID checked against sample A, every judged value read from a file, and unit cases for killed, restarted, stalled, silent, disturbed and logger-dead runs |
| Criteria commands rejected by the reviewer hook | No `)` directly followed by `*` inside `$( )`; scratch files only under `.orpus/reports/` (the tester's report path), removed at the end, apart from the one APK folder; each command run on a good fixture and on mutants under sh, bash and zsh |

## Decision Rationale (WHY)

### Why a project-dependency AAR, a Media3 session service and a DUMP-protected adb surface?

**Context:** The early device check needs the core playing in a foreground service on one phone, controlled and read over adb, without a recorder and before the Expo shell exists.
**Decision:** An Android library that owns the render thread, instruments and export, played by a `SimpleBasePlayer` in a Media3 `MediaSessionService`, driven by a bare platform Activity in the same Gradle build, with a `DUMP`-protected receiver and provider for adb.
**Alternatives:** A plain `Service` with a hand-made media notification (Media3 is what both shells will use and is pinned by the plan); ExoPlayer with a custom renderer (more code and dependencies for generated audio); Compose now (lead: later, with change 2b); consuming the AAR by coordinate now (Q5); exporting through `dumpsys` (fails when the service is stopped).
**Trade-offs:** The Views screen is thrown away by change 2b; the service runs without audio focus until change 4; the tester builds the APK locally, so it is not the same file as CI's; the first phone run waits for the Owner's answers.
