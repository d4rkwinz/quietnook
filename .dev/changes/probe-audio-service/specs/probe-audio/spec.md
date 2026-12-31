# Delta for Probe Audio

## ADDED Requirements

### Requirement: Pinned Android toolchain
The system SHALL build the Android modules `probe/engine` (library, AAR) and `probe/app` (application, APK) in the existing `probe/` Gradle root with Gradle 9.4.1, AGP 9.2.1 and its built-in Kotlin 2.2.10, a JDK 17 toolchain, compileSdk 37, build tools 37.0.0, targetSdk 36, minSdk 24 and Media3 1.11.2, with no Compose and no other AndroidX library in the app. Every module SHALL lock its dependencies in strict mode, and the build SHALL verify every downloaded artifact against `probe/gradle/verification-metadata.xml` by SHA-256, including the macOS and Linux `aapt2` jars, with `<verify-metadata>true</verify-metadata>` as Gradle writes it; neither `probe/gradle.properties` nor the workflow SHALL turn verification off. The release build SHALL be minified with R8, not debuggable, and signed only with the debug signing config. `probe/core` stays a JVM module with no Android dependency, and this change does not edit it.

#### Scenario: A clean checkout builds the APK and the AAR for its head
- WHEN a contributor with JDK 17 and the Android SDK runs `cd probe && ./gradlew :engine:assembleRelease :app:assembleRelease -Pprobe.sourceRevision=<head sha>` on a clean checkout
- THEN the build resolves only locked and verified artifacts, writes the release AAR and APK, leaves every tracked file unchanged, and the APK's version name is `m0-` plus the first 12 characters of the head SHA

#### Scenario: Lock drift is refused
- WHEN the media3-session entry is missing from the engine's `gradle.lockfile`
- THEN the build fails with Gradle's lock state error

#### Scenario: A tampered artifact is refused
- WHEN the SHA-256 of the media3-session AAR in `verification-metadata.xml` does not match the downloaded file
- THEN the build fails with Gradle's dependency verification error

### Requirement: Render thread
The system SHALL render the change 1 `Mixer` on one dedicated thread at audio priority and write each 480-frame block of mono 32-bit float at 48 000 Hz to a streaming `AudioTrack` with usage media and a buffer of `max(getMinBufferSize, 9 600 × 4)` bytes, with blocking writes; a negative minimum size refuses to start and is logged. Every `Mixer` call, construction and any later chirp scheduling included, SHALL happen on the render thread; other threads reach the `Mixer` only through commands in the command ring. The render loop SHALL take no lock, do no disk or UI work and allocate nothing in steady state. It SHALL count short writes and write the remainder before the next block. A negative write result SHALL end the loop with a recorded write error.

#### Scenario: Declared audio values
- WHEN `ProbeAudioConfig` is read
- THEN it holds 48 000 Hz, mono float, a 480-frame block, a minimum buffer of 38 400 bytes, usage media, a command ring of 256 records, a render event ring of 4 096 records of 10 longs, sample intervals of 1 s, 10 s and 60 s, and the trial preset

#### Scenario: Steady-state render allocates nothing
- WHEN the render loop runs ten seconds of blocks with the core `Mixer` against a fake sink after warm-up, in a test JVM started with `-XX:-DoEscapeAnalysis` and `-XX:TieredStopAtLevel=1`, which the test asserts first (C2 compilation gave false allocation counts)
- THEN the rendering thread's allocated-byte counter does not rise beyond the measured cost of reading it

#### Scenario: A short write is counted and completed
- WHEN the sink accepts fewer frames than requested
- THEN the loop counts one short write, records it, and writes the remaining frames of that block before it renders the next one

#### Scenario: A write error ends the loop
- WHEN the sink returns a negative value
- THEN the loop records `write_short` with that value, stops rendering and reports that it ended

### Requirement: Render thread lifecycle
The system SHALL let only the render thread create, write and release its `AudioTrack`, releasing it in a `finally` block. Stop SHALL set a stop flag and call `pause()`, which returns a blocked write, and SHALL NOT wait on the main thread; the render thread posts "ended" to the main thread when it has released the track. A Play request SHALL be refused until the previous loop has ended. Each Play SHALL use a new `Mixer` and a new, empty command ring, and the main thread sends the trial preset into it at Play.

#### Scenario: Stop then Play keeps one live loop
- WHEN Play, Stop and Play are requested while the sink blocks in `write`
- THEN at most one loop is live at any time, each track is released exactly once by its own render thread, and the second Play starts only after the first loop reported that it ended

#### Scenario: Play before the previous loop ended
- WHEN Play is requested after Stop but before the loop reported that it ended
- THEN the request is refused with `command_refused` reason `not_ended`

### Requirement: Lock-free command hand-off
The system SHALL pass commands from the main thread to the render thread through a single-producer single-consumer ring of 256 preallocated records of 5 longs: opcode, two arguments, intent ID and the time it was received. The producer never blocks: a full ring refuses the command and counts it. The ring SHALL record its producer thread and its consumer thread on first use and SHALL throw `IllegalStateException` for any other thread. The render thread drains the ring only between blocks. Commands are validated before they enter the ring. In this change the only producer of commands is the trial preset at Play; the opcodes for level, room and mute stay defined and validated for the follow-up change that adds controls.

#### Scenario: Two threads deliver every command once, in order
- WHEN a producer thread offers 1 000 000 commands derived from their sequence numbers, retrying each refused offer, while a consumer thread drains concurrently, also with a slowed producer and with a slowed consumer
- THEN the consumer receives exactly 1 000 000 commands, each once, in order, with every field consistent with its sequence number

#### Scenario: A full ring refuses without blocking
- WHEN the producer offers a command while the ring holds 256 undrained records
- THEN the offer returns false at once, the refused count rises by one, and the next drained command is the oldest one

#### Scenario: A second producer or consumer thread is refused
- WHEN a thread other than the recorded producer offers, or a thread other than the recorded consumer drains
- THEN the call throws `IllegalStateException` and the ring is unchanged

#### Scenario: Commands apply only between blocks
- WHEN a command is offered from inside the mixer's `render` call
- THEN the block finishes with the old state, the command applies before the next block, and every call to the mixer comes from the render thread

#### Scenario: Invalid commands never reach the ring
- WHEN a level outside 0 to 100, a slot outside 0 to 4 or an unknown room is requested
- THEN the request is refused and logged, and nothing is offered to the ring

### Requirement: Media session service in the foreground
The system SHALL host the render thread in a Media3 `MediaSessionService` driven by a `SimpleBasePlayer` with a one-item playlist. While playing, the player SHALL be `STATE_READY` with `playWhenReady` true, which Media3 1.11.2 requires before it shows the notification and enters the foreground. The service SHALL set its foreground timeout to 0, so it leaves the foreground as soon as playback stops. Playback SHALL start only while an Activity of the app is visible. A Play request while no Activity is visible is refused and logged. The service requests no audio focus and changes no device volume in this change.

#### Scenario: Play, Stop and Play from adb with the Activity visible
- WHEN Play, Stop and Play are sent by adb while the probe Activity is visible
- THEN the status shows `state=playing` with `fgs_type=2`, then `state=stopped` with `fgs_type` other than 2, then `state=playing` again in the same run and process

#### Scenario: Playback continues with the screen off and on battery
- WHEN power is disconnected and the screen is turned off while the probe plays
- THEN the same process and run keep rendering, and `frames_rendered` keeps rising

#### Scenario: Play is refused in the background
- WHEN the probe Activity was shown as the resumed activity, HOME was pressed, and Play is then requested by adb while no Activity of the app is visible
- THEN the request is refused with the event `play_refused_background`, no frame is rendered and the process does not crash

### Requirement: Exact manifest
The merged manifest of the APK SHALL request exactly `android.permission.FOREGROUND_SERVICE`, `android.permission.FOREGROUND_SERVICE_MEDIA_PLAYBACK` and the signature permission `{applicationId}.DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION` that AndroidX Core declares. It SHALL request no network permission. It SHALL remove `ACCESS_NETWORK_STATE`, which Media3 common adds, and the `BluetoothValidationActivity`, which Media3 session adds. Its exported components SHALL be exactly the launcher Activity and three components protected by `android.permission.DUMP`: the probe command receiver, the probe export provider and the AndroidX profile install receiver. The session service SHALL not be exported and SHALL have only the Media3 session action. Backup and device transfer SHALL be off. The application ID SHALL be the temporary internal ID `quietnook.internal.probe.nativeshell`. The code SHALL use no network class and SHALL never read an audio device's product name or address.

#### Scenario: The APK's permissions and components match the declaration
- WHEN the release APK built for the head is read with `apkanalyzer manifest print`
- THEN its permissions, exported components, service type and action, protection permissions, backup flags and application ID equal the table in the blueprint

#### Scenario: No network code and no device names
- WHEN the sources of `probe/engine` and `probe/app` are searched
- THEN no network class, `getProductName` or `getAddress`, and no Kotlin property `productName` or `address`, is used

### Requirement: Instruments and event log
The system SHALL keep three sources of records, each written by one thread: a render ring of 4 096 preallocated records of 10 longs (kind, time and 8 values) written only by the render thread, which rejects a second producer thread and any kind that is not a render kind; a locked queue for main-thread events; and the logger thread's own samples. The logger thread drains both every second and on lifecycle events, and writes each drained batch to the run file at once, with no line left in a user-space buffer. A run is one process lifetime: it starts with a random run ID of 32 hex characters when the engine first starts in a process. Times are nanoseconds since run start from the elapsed realtime clock; no time of day is stored. The records are listed in the blueprint, among them per-second state samples of foreground state, service type, keyguard, media volume and output device type, underrun samples taken every second of elapsed time, and `AudioTrack` timestamps every 10 s with failed reads counted. A full render ring drops the record and counts it, and never blocks the render thread.

#### Scenario: Underrun samples continue while rendering stalls
- WHEN the fake render loop stalls for 10 simulated seconds while the fake sink reports underrun counts 0, 0, 3
- THEN the log holds one `underrun_sample` for every elapsed second, with the deltas the sink reported

#### Scenario: Every render kind keeps all its fields
- WHEN each render kind is written with eight distinct values and drained
- THEN every value comes back unchanged and in order

#### Scenario: Main-thread events never enter the render ring
- WHEN a main-thread kind is offered to the render ring
- THEN the offer throws and the ring is unchanged

#### Scenario: A full ring drops and counts
- WHEN the render thread records while the ring is full
- THEN the record is dropped, the dropped count rises, and the render thread does not wait

### Requirement: Private export
The system SHALL serialize the log as versioned JSON lines (`quietnook.probe.export/1`) through an allowlist of record kinds and fields, and SHALL refuse any other kind or field. Device fields are limited to manufacturer, model, Android release, SDK level, build ID and security patch. The export never holds a serial, Android ID, account, IMEI, network or Bluetooth name or address, location, IP, package list, file path or time of day. The export of a run and a one-row status SHALL be readable through a content provider protected by `android.permission.DUMP`, a `signature|privileged|development` permission held by the adb shell, also after the service stopped or the process was killed. Only run IDs of 32 hex characters that name an existing run file are served.

#### Scenario: A field outside the allowlist is refused
- WHEN the serializer is given a record with a kind or field outside the allowlist
- THEN it throws and writes nothing

#### Scenario: No personal data patterns
- WHEN a full simulated run, including a device header, is exported
- THEN the output matches no email, MAC address, phone number, `/data/`, `/storage/` or `/sdcard` pattern and no macOS home folder path

#### Scenario: Invalid run IDs are refused
- WHEN the provider on the emulator is asked for the run IDs `%2E%2E%2Fx`, an empty ID, 31 or 33 hex characters, upper-case hex, or a well-formed ID with no run file
- THEN it serves nothing

#### Scenario: The log survives a kill while playing
- WHEN the process is force-stopped while the probe plays, without Stop
- THEN the run's export reads back from a new process, and its last record is at most 3 s older than the last status read before the kill

### Requirement: adb command receiver
The system SHALL accept adb commands through an explicit broadcast receiver protected by `android.permission.DUMP` with the actions `quietnook.probe.action.PLAY` and `quietnook.probe.action.STOP`, each with an optional intent ID. It forwards each command to the same path the screen uses.

#### Scenario: adb plays and stops the probe
- WHEN the PLAY action is sent to the receiver while the Activity is visible, then the STOP action
- THEN the status shows `state=playing`, then `state=stopped`

### Requirement: Bare probe Activity
The system SHALL provide one platform `Activity` built with plain Views: Play and Stop buttons and a status text (state, run time, frames, underruns), refreshed once a second while visible, with no animation. Every visible string SHALL exist in English and Vietnamese with the same keys, and the app name SHALL contain QuietNook in both. Play uses one fixed preset: the porch stand-in, bed on, levels 64, 38, 33, 12 and 47, not muted.

#### Scenario: Both locales have the same strings
- WHEN `values/strings.xml` and `values-vi/strings.xml` of `probe/app` are compared
- THEN both hold the same non-empty set of string names, and `app_name` contains QuietNook in both

### Requirement: CI build
The system SHALL run a CI job `probe-android` on pull requests that touch `probe/` or its workflow. It checks out the PR head commit with commit-pinned actions on Node 24, validates the Gradle wrapper with the commit-pinned action, runs the core and engine JVM tests, builds the release AAR and APK, checks the APK manifest and prints the SHA-256 of the APK and the AAR. It SHALL publish nothing in any form (no artifact, release or other upload; Owner decision, 2026-12-30), SHALL have no write permission and SHALL read no secret. No step may hide a failure, and no test may be filtered or excluded. The workflow writes `on:` as a map and gives its steps no `name:` keys, so each step starts with `- uses:` or `- run:`.

#### Scenario: The job builds and checks without publishing
- WHEN the job runs on a PR head
- THEN its log shows the passed engine tests, the manifest check and the two SHA-256 values, and the run has no artifact

### Requirement: One tester build per head
The tester SHALL build the release APK once per evaluated head that needs the emulator or the phone, from a checkout with no change to a tracked file, and SHALL record it outside the repository in a folder named after the head, with its SHA-256 beside it. Every other APK check, the AVD rehearsal and the phone install SHALL use that file and SHALL refuse it unless it lies in the folder of the head being evaluated, matches its recorded SHA-256 and carries that head's version name. That folder is the only write of the evaluation outside `.orpus/reports/`, and the evaluation does not remove it. Right after the evaluation passes, the lead SHALL copy the APK and its SHA-256 file to a lasting folder outside the repository and check the hash there.

#### Scenario: An APK from another build is refused
- WHEN the recorded APK was replaced after the build, or the head moved to a new commit after the build
- THEN the manifest and emulator checks refuse to run on it

#### Scenario: The phone gets the evaluated file
- WHEN the APK is about to be installed on the phone
- THEN its SHA-256 equals the value recorded in the evaluation of that head, or the install does not happen

#### Scenario: A lost APK needs a new evaluation
- WHEN both the temp copy and the lasting copy of the evaluated APK are lost before the phone run
- THEN a new build of the same head is used only after `apk-builds-for-head`, `apk-manifest-exact` and both emulator criteria pass again on the new file and its SHA-256 is recorded

### Requirement: Early device trial procedure
The system SHALL document, in `trial.md` of this change, an adb procedure for one locked, unplugged run of at least 60 minutes on the Owner's phone on its built-in speaker, with a fallback on the screen for every command that may be missing on the phone's Android version. Every result SHALL need positive evidence to pass: an absent record is never a pass, and zero samples in the window is never a pass. A reader script in the change folder SHALL compute every result from files the run collected: the export, the host samples, the crash logs before and after, and the `dumpsys audio` files before the install and after the run. It SHALL take the SDK level and the media volume from the export and SHALL take no typed value that a collected file can give; the only typed inputs are the Owner's two listening answers. It SHALL end with one line `RUN: Pass`, `RUN: Fail` or `RUN: Can't check yet` and exit 0, 1 or 2 to match. A unit test script beside it SHALL prove the reader's results on in-memory cases. The results are engineering evidence outside the Expo and native comparison and are not merge criteria.

#### Scenario: A silent or stalled run fails
- WHEN the status samples show fewer frames than 0.999 × 48 000 per elapsed second (on the emulator only, the corrected rate of the scenario below), an underrun is counted in the window or between samples A and B, two consecutive per-second samples are more than 2 s apart while the process is unchanged, a write error or a loop end is logged between the samples, a render peak in the window is below −60 dBFS, two render peaks of the window (or a window edge and the nearest one) are more than 10 s apart while the process is unchanged, the status underrun count changes between samples A and B, Android muted the run on Android 17 (a new AudioHardening entry naming the package or the run's uid that reports a step taken, the run's player listed with a mute state, or a mute event of the run's player in the playback activity log, from any source), the crash log names the package a different number of times after the run than before, or the Owner answers that the probe was not heard, before or after the window, while the status said playing
- THEN the reader reports Fail for that result

#### Scenario: Zero samples in the window is never a pass
- WHEN the window holds fewer than ⌈0.99 × floor(W1 − W0 − 10 s)⌉ state samples or underrun samples, and at least 1, or the first or last of them is more than 2 s from the window's edges
- THEN each row that reads window samples reports Fail when sample B has the run ID and PID of sample A, and Can't check yet otherwise, except Window, which reports Can't check yet when a record was dropped; Survival and Underruns still report Fail then

#### Scenario: The emulator's audio clock corrects Continuity on the emulator only
- WHEN both samples say `target` emulator, the export's own device record names an emulator image (manufacturer `Google`, model `sdk_gphone(64)?_(arm64|x86_64|x86)`), Underruns reads Pass, and the first and last valid timestamps of the window are at least 180 s apart with an audio clock error e of at most 0.5 %
- THEN Continuity expects 0.999 × 48 000 × (1 + e) frames per elapsed second and prints e with "corrected for the emulator's audio clock"; in every other case, including any sample with `target` device, a phone record or a missing record, it uses the uncorrected rule

#### Scenario: Only a proven emulator run may use a short window
- WHEN `--min-window` is below 3 600 s and the samples are not both typed emulator, or the export's device record is missing or does not name an emulator image
- THEN the reader prints its reason, no rows and no RUN line, and exits 3

#### Scenario: Sample B must close the window
- WHEN sample B is not later than sample A, or, in the same run, was taken before the window ended
- THEN Continuity, Volume and System clock cannot report Pass, and the RUN line is not Pass

#### Scenario: A failed or repeated sample leaves no file to misread
- WHEN `sample` fails, or its `--out` file already exists
- THEN it exits 3, writes no file and leaves an existing file unchanged

#### Scenario: Hardening reads complete dumps only
- WHEN either `dumpsys audio` file on Android 17, the dump before the install included, is missing, empty, not UTF-8 text, lacks the `## Hardening enforcement`, `# Native state caching`, `players:`, `banned uids:` or `### Playback activity` line or holds one twice, holds `## Hardening enforcement` after `# Native state caching`, or holds a dump timeout
- THEN Hardening reports Can't check yet, even when the dump after the run holds a mute line of the probe

#### Scenario: A readable mute fails before any reason to wait
- WHEN the dump after the run shows a mute of the run that the reader can read, and the pair is otherwise readable but gives another reason to wait (a line of the run it cannot read, no readable `Current time`, a dump taken before the window ended, a full log, a lost player start, a dump of the wrong moment)
- THEN Hardening reports Fail; only a pair that cannot be read at all (a file missing, empty, cut short, not UTF-8 text or incomplete, the two files identical, an unknown line under `players:`, or a banned uids list the reader cannot read) reports Can't check yet before a mute is looked for

#### Scenario: Identical dumps cannot pass or fail
- WHEN the two `dumpsys audio` files are identical
- THEN Hardening reports Can't check yet always, even when they show a mute of the run

#### Scenario: Each dump must be of its moment
- WHEN the dump after the run lists no player with sample A's PID, or the dump before the install already shows that PID
- THEN Hardening reports Can't check yet, never Pass, unless the dump after the run shows a mute of the run, which reports Fail

#### Scenario: The dump after the run is of the end of the window
- WHEN the time from the `new player` line of the run's listed player to the `Current time` line of the dump after the run is shorter than the time from the export's last track record before W0 to W1, less 2 s, or the dump has no `Current time` line the reader can read, or two of them, or no window is found
- THEN Hardening reports Can't check yet, never Pass, unless the dump after the run shows a mute of the run, which reports Fail

#### Scenario: A clock change during the run cannot pass
- WHEN the phone's clock minus the Mac's clock, written at 3.2 and at 3.9 of `trial.md`, moved by more than 5 s, or the phone's time zone changed
- THEN the sheet writes a Hardening Pass as Can't check yet and the run cannot be a Pass; a Fail of any row stays a Fail. This is a rule of the sheet, not of the reader, applied on the phone and in the AVD rehearsal alike, because the dump time rule subtracts two local times and the files hold no steady clock to check them against

#### Scenario: A mute without a hardening entry still fails
- WHEN the run's player is listed with a mute state other than none, or the playback activity log holds a mute event of a run player from any source or a call mute of it, or the run's uid is in a `banning uid:` line or in the `banned uids:` list, or the playback activity log holds `not starting piid:<n>, is banned` for a run player, with no AudioHardening entry
- THEN Hardening reports Fail

#### Scenario: A refused start that may be the run's cannot pass
- WHEN the playback activity log of the dump after the run holds `not starting piid:<n>, is banned` for a piid that no player line of either dump ties to an app
- THEN Hardening reports Can't check yet when the piid is above every piid of the dump before the install, and does not read the line when the piid is at or below them or belongs to another app's player

#### Scenario: Below Android 17 a mute is not judged
- WHEN the device record says an SDK below 37
- THEN Hardening reads "n/a", which counts as Pass and says nothing about muting, and `trial.md` says that only the Heard answers cover a mute there

#### Scenario: A report of a step not taken is not a mute
- WHEN a new AudioHardening entry of the run says "would be muted" or "would be ignored"
- THEN it is counted in the value and Hardening does not report Fail for it

#### Scenario: A log that may have lost the run's entries cannot pass
- WHEN the hardening log of the dump after the run holds 50 entries and shares none with the dump before the install, or the playback activity log no longer holds the start of a listed run player
- THEN Hardening reports Can't check yet, unless the dump after the run shows a readable mute of the run, which reports Fail

#### Scenario: A form the reader does not know cannot pass
- WHEN a file holds a form the reader does not know: a heading missing or twice, a player line, a mute line, a banned uids list or an entry of the run it cannot parse; an unknown hardening entry is the run's when it holds the package or the run's uid as a whole number in any notation, and a longer number holding the uid does not count
- THEN the row that needs it reports Can't check yet and says that it cannot read the form, never Pass, and never Fail by itself: a readable mute of the run in the same dump still reports Fail; an entry of another app in a form the reader does not know is counted in the value and not read

#### Scenario: No text of a dump is printed
- WHEN `read` or `inspect` gives a reason about a line of a `dumpsys audio` file or of the export
- THEN no reason quotes the line; a reason about a dump gives only the file, the section, the line number, counted at line feeds only as `sed` counts, and the kind of problem; and no line that `read` or `inspect` prints holds a control character, so no value starts a line of its own

#### Scenario: A value the reader cannot handle gives no result
- WHEN an input file holds a value that `read` or `inspect` cannot handle, such as `Infinity` in a sample or a value the output cannot hold
- THEN it prints only the kind of error, nothing before it, no traceback, no path and no RUN line, and exits 3

#### Scenario: Dropped records leave the window unproven
- WHEN sample A, sample B or the export counts a dropped record
- THEN Window reports Can't check yet

#### Scenario: The tool check judges nothing
- WHEN `inspect` reads the files of a short run
- THEN it prints which files it can read and the reason for each it cannot, including each reason that would leave Hardening at Can't check yet, no result row and no RUN line, takes no `--min-window`, and exits 0 when every file is readable and 2 otherwise; an unknown entry of another app is counted and does not make it exit 2

#### Scenario: A phone below Android 10 cannot pass
- WHEN the device record says an SDK below 29, where the foreground service type cannot be read, or the export has no device record
- THEN Survival cannot report Pass, and below SDK 29 the reader prints that the trial needs Android 10 or later

#### Scenario: An unknown underrun count cannot pass
- WHEN the status underrun count of sample A or sample B is missing or −1
- THEN Underruns cannot report Pass

#### Scenario: The audio clock needs most of the hour
- WHEN the window holds fewer than two valid timestamps 3 000 s apart
- THEN Audio clock reports Can't check yet; otherwise it reports Pass when the audio clock drifts at most 1 s per hour against the phone's clock, and Fail beyond

#### Scenario: An export of another run cannot pass
- WHEN the export's header names another run ID than sample A
- THEN the reader prints "export is of another run", and no row that reads the export reports Pass

#### Scenario: A missing input cannot pass
- WHEN a listening answer is missing, or the device record says SDK 37 or above and either `dumpsys audio` file, before the install or after the run, is missing or empty, or a crash log file is missing
- THEN the row that needs it reports Can't check yet, and the RUN line is not Pass

#### Scenario: The reader prints one run result
- WHEN the reader has printed its ten result rows
- THEN it prints `RUN: Pass` and exits 0 only when every row passes (Hardening "n/a" below SDK 37 counts as Pass), `RUN: Fail` with exit 1 when any row fails, and `RUN: Can't check yet` with exit 2 otherwise

#### Scenario: Clock results come from intervals
- WHEN the phone's `/proc/uptime` is read at the start and end with the Mac's `CLOCK_MONOTONIC_RAW` before and after each read
- THEN the reader computes the drift with an uncertainty of half the summed round trips plus 0.02 s (10 ms resolution at each end), and reports Pass only when the whole interval lies within ±1 s, Fail when it lies wholly outside, and Can't check yet otherwise

#### Scenario: A disturbed run is not a pass
- WHEN the locked and unplugged window is shorter than 60 minutes, a state sample of the window shows the keyguard unlocked, no power record or screen-off record is found, the output device is not the built-in speaker, or the media volume is 0
- THEN the run is "can't check yet", never pass

#### Scenario: The reader's cases pass without a device
- WHEN `trial_read_test.py` runs under `python3 -I`
- THEN its good, killed, restarted, stalled, silent, disturbed, logger-dead, other-run, missing-input, clock-edge, coverage, edge, emulator-correction, sample B, sample command, hardening, mute, banned uids, refused start, mixed-up dump, dump time, unknown-form, no-quoted-text, odd-value, dropped-record and tool-check cases, the hardening and mute cases on real qn-probe-37 dumps reduced to the probe's own lines, at least 25, each give the row results that `trial.md` section 4 states, and it prints `TRIAL READER CASES OK` with the number of cases and exits 0

#### Scenario: A broken reader fails its cases
- WHEN a copy of the reader passes every row, skips the export's run ID check or skips the zero-sample rule
- THEN `trial_read_test.py` run against that copy exits non-zero and does not print `TRIAL READER CASES OK`

#### Scenario: The procedure is rehearsed on the probe AVD
- WHEN sections 3.2 to 3.10 are run on the probe AVD, started with `-no-audio`, with a 250 s window and the emulator's power commands in place of the cable, with scratch files only under `.orpus/reports/rehearsal-<head12>`
- THEN every step runs or has its stated fallback, every changed setting is restored, the reader prints every result row and the RUN line, every row but Audio clock and Heard reads Pass, the listening answers are recorded as typed test inputs and never as listening, and no spoiled copy of the evidence prints Pass for its spoiled row

### Requirement: Evidence boundary
The system SHALL state, in the header of every engine test file, in `trial.md` and in the PR body, that JVM, CI and emulator results and the early device check are engineering evidence only: they do not count for QN-01, QN-02 or an M0 threshold, and the early check's numbers are never reported for either candidate. Without a recorder, the early check shows that audio was submitted and presented without interruption, not that it was heard throughout.

#### Scenario: Engine test headers state the boundary
- WHEN the first 20 lines of each test file under `probe/engine/src/test` are read
- THEN each says engineering evidence only and names QN-01, QN-02 and M0
