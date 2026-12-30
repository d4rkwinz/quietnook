# Delta for Probe Audio

## ADDED Requirements

### Requirement: Pinned Android toolchain
The system SHALL build the Android modules `probe/engine` (library, AAR) and `probe/app` (application, APK) in the existing `probe/` Gradle root with Gradle 9.4.1, AGP 9.2.1, Kotlin 2.2.10 (built-in Kotlin of AGP 9 and the Compose compiler plugin 2.2.10), a JDK 17 toolchain, compileSdk 37, build tools 37.0.0, targetSdk 36 and minSdk 24; Media3 1.11.2, the Compose BOM 2026.09.00 and activity-compose 1.13.1. Every module SHALL lock its dependencies in strict mode, and the build SHALL verify every downloaded artifact against `probe/gradle/verification-metadata.xml` by SHA-256. `probe/core` stays a JVM module with no Android dependency, and this change does not edit it.

#### Scenario: A clean checkout builds the APK and the AAR
- WHEN a contributor with JDK 17 and the Android SDK (platform 37.0, build tools 37.0.0) runs `cd probe && ./gradlew :engine:assembleRelease :app:assembleRelease`
- THEN the build resolves only locked and verified artifacts and writes `engine-release.aar` and the release APK

#### Scenario: Lock drift is refused
- WHEN an entry is missing from a module's `gradle.lockfile`
- THEN the build fails with Gradle's lock state error

#### Scenario: A tampered artifact is refused
- WHEN the SHA-256 of a dependency in `verification-metadata.xml` does not match the downloaded file
- THEN the build fails with Gradle's dependency verification error

### Requirement: Render thread
The system SHALL render the change 1 `Mixer` on one dedicated thread at audio priority and write each 480-frame block of mono 32-bit float at 48 000 Hz to a streaming `AudioTrack` with usage media and a buffer of at least 9 600 frames (200 ms), with blocking writes. The render loop SHALL take no lock, do no disk or UI work and allocate nothing in steady state. It SHALL count short writes and write the remainder of a short write before the next block.

#### Scenario: Declared audio values
- WHEN `ProbeAudioConfig` is read
- THEN it holds 48 000 Hz, mono float, a 480-frame block, a buffer of at least 9 600 frames, usage media, a command queue of 256 records, an event ring of 4 096 records and sample intervals of 1 s, 5 s and 60 s

#### Scenario: Steady-state render allocates nothing
- WHEN the render loop runs ten seconds of blocks against a fake sink after warm-up, with escape analysis off
- THEN the rendering thread's allocated-byte counter does not rise beyond the measured cost of reading it

#### Scenario: A short write is counted and completed
- WHEN the sink accepts fewer frames than requested
- THEN the loop counts one short write, records it, and writes the remaining frames of that block before it renders the next one

### Requirement: Lock-free command hand-off
The system SHALL pass commands from the main thread to the render thread through a single-producer single-consumer ring of 256 preallocated fixed-size records. Each record holds an opcode, two arguments, an intent ID and the time it was received. The producer never blocks: a full ring refuses the command and counts it. The render thread drains the ring only between blocks and applies each command to the `Mixer` in order. Commands are validated before they enter the ring, so the render thread never receives an invalid level, slot or room.

#### Scenario: Two threads deliver every command once, in order
- WHEN a producer thread offers one million commands, each derived from its sequence number, while a consumer thread drains concurrently
- THEN the consumer receives every accepted command exactly once, in order, with every field consistent with its sequence number

#### Scenario: A full ring refuses without blocking
- WHEN the producer offers a command while the ring holds 256 undrained records
- THEN the offer returns false at once, the refused count rises by one, and the next drained command is the oldest one

#### Scenario: A second producer thread is refused
- WHEN a thread other than the first producer offers a command
- THEN the offer throws `IllegalStateException` and the ring is unchanged

#### Scenario: Commands apply only between blocks
- WHEN a command is offered while a block is being rendered
- THEN the block finishes with the old state, and the command applies before the next block

#### Scenario: Invalid commands never reach the ring
- WHEN a level outside 0 to 100, a slot outside 0 to 4 or an unknown room is requested
- THEN the request is refused and logged, and nothing is offered to the ring

### Requirement: Media session service in the foreground
The system SHALL host the render thread in a Media3 `MediaSessionService` driven by a `SimpleBasePlayer` that plays and stops the probe. Playback SHALL start only while an Activity of the app is visible; the service then runs in the foreground with type media playback until Stop. A Play request while no Activity is visible is refused and logged, and nothing plays. The service requests no audio focus and changes no device volume in this change.

#### Scenario: Play from the visible Activity
- WHEN the probe Activity is visible and Play is requested by the screen or by adb
- THEN the service runs in the foreground with type media playback, `frames_rendered` rises, and the status shows `state=playing`

#### Scenario: Playback continues with the screen off
- WHEN the screen is turned off while the probe plays
- THEN the same process and run keep rendering, and `frames_rendered` keeps rising

#### Scenario: Play is refused in the background
- WHEN Play is requested by adb while no Activity of the app is visible
- THEN the request is refused with the event `play_refused_background`, the status stays stopped and the process does not crash

### Requirement: Exact manifest
The merged manifest of the APK SHALL request exactly `android.permission.FOREGROUND_SERVICE`, `android.permission.FOREGROUND_SERVICE_MEDIA_PLAYBACK` and the signature permission `{applicationId}.DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION` that AndroidX Core declares. It SHALL request no network permission. It SHALL remove `ACCESS_NETWORK_STATE`, which Media3 common adds, and the `BluetoothValidationActivity`, which Media3 session adds. Its exported components SHALL be exactly the launcher Activity and three components protected by `android.permission.DUMP`: the probe command receiver, the probe export provider and the AndroidX profile install receiver. The session service SHALL not be exported. Backup and device transfer SHALL be off. The application ID SHALL be the temporary internal ID `quietnook.internal.probe.nativeshell`.

#### Scenario: The APK's permissions and components match the declaration
- WHEN the release APK from CI is read with `apkanalyzer manifest print`
- THEN its permissions, exported components, service type, protection permissions, backup flags and application ID equal the table in the blueprint

#### Scenario: No network code
- WHEN the sources of `probe/engine` and `probe/app` are searched
- THEN no network class (`java.net`, sockets, URL connections, OkHttp, Cronet) is used

### Requirement: Instruments and event log
The system SHALL record, in a preallocated ring that the render thread fills without allocating and a logger thread drains every second and on lifecycle events, the underrun count and its delta every second, short writes, the `AudioTrack` timestamp every 5 s, render thread CPU time, worst block time, master peak and RMS and bus counts every second; service, foreground, screen and power events; every command with its intent ID and its received and applied times; the previous exit reason on start (API 30 and later); and battery level, charge counter, temperature, PSS and runtime GC counters every 60 s. A run is one process lifetime: it starts with a random run ID when the engine first starts in a process, and its log is one app-private file. Times are nanoseconds since run start from the elapsed realtime clock; no time of day is stored. A full ring drops the record and counts it, and never blocks the render thread.

#### Scenario: Underrun delta every second
- WHEN a fake sink reports underrun counts 0, 0, 3 over three simulated seconds
- THEN the log holds three `underrun_sample` records with deltas 0, 0 and 3

#### Scenario: A full ring drops and counts
- WHEN the render thread records while the ring is full
- THEN the record is dropped, the dropped count rises, and the render thread does not wait

### Requirement: Private export
The system SHALL serialize the event log as versioned JSON lines (`quietnook.probe.export/1`) through an allowlist of record kinds and fields, and SHALL refuse any other kind or field. Device fields are limited to manufacturer, model, Android release, SDK level, build ID and security patch. The export never holds a serial, Android ID, account, IMEI, network or Bluetooth name or address, location, IP, package list, file path or time of day; route names and addresses are never read. Run IDs are random. The export and a one-row status SHALL be readable only through a content provider protected by `android.permission.DUMP`, also when the service is stopped or the process was stopped.

#### Scenario: A field outside the allowlist is refused
- WHEN the serializer is given a record with a kind or field outside the allowlist
- THEN it throws and writes nothing

#### Scenario: No personal data patterns
- WHEN a full simulated run, including a device header, is exported
- THEN the output matches no email, MAC address, phone number, `/data/`, `/storage/` or `/sdcard` pattern and no macOS home folder path

#### Scenario: Export after the process was stopped
- WHEN the probe was stopped and the app process force-stopped
- THEN `adb shell content read --uri content://quietnook.internal.probe.nativeshell.probe/run/<run id>` with the run ID of the stopped run prints that run's export, starting with the schema header

### Requirement: adb command receiver
The system SHALL accept adb commands through an explicit broadcast receiver protected by `android.permission.DUMP` with the actions `quietnook.probe.action.PLAY`, `STOP`, `SET_LEVEL` (slot, level), `SWITCH_ROOM` (porch or cafe) and `SET_MUTED` (muted), each with an optional intent ID. It forwards each command to the same validation and hand-off the screen uses.

#### Scenario: adb plays and stops the probe
- WHEN `adb shell am broadcast -n quietnook.internal.probe.nativeshell/quietnook.probe.engine.command.ProbeCommandReceiver -a quietnook.probe.action.PLAY` is sent while the Activity is visible, then the STOP action
- THEN the status shows `state=playing`, then `state=stopped`

### Requirement: Bare probe Activity
The system SHALL provide one Compose Activity with Play and Stop, a porch and café stand-in switch, five level sliders 0 to 100 for the current stand-in, a mute switch and a status text (state, elapsed run time, frames, underruns, active buses), with no animation. Every visible string SHALL exist in English and Vietnamese with the same keys, and the app name SHALL contain QuietNook in both. The trial preset plays the porch stand-in with the bed on.

#### Scenario: Both locales have the same strings
- WHEN `values/strings.xml` and `values-vi/strings.xml` of `probe/app` are compared
- THEN both hold the same non-empty set of string names, and `app_name` contains QuietNook in both

### Requirement: CI build and artifact
The system SHALL run a CI job `probe-android` on pull requests that touch `probe/` or its workflow. It checks out the PR head commit, validates the Gradle wrapper with the commit-pinned action, runs the engine JVM tests, builds the release AAR and APK, checks the APK manifest, and uploads the APK, the AAR, the core JAR and their `SHA256SUMS` as one artifact named `probe-android-<head sha>`. The release APK SHALL be signed with the Android debug key that the build creates on the runner; the workflow and the build read no stored secret and no keystore file is committed.

#### Scenario: The tester gets the APK without building
- WHEN the job succeeds on a PR head
- THEN `gh run download --name probe-android-<head sha>` returns the APK, the AAR, the core JAR and `SHA256SUMS`, and every checksum matches

#### Scenario: The APK is release-like and debug-signed
- WHEN the APK from the artifact is inspected
- THEN it is not debuggable, it is minified, its signer certificate is `CN=Android Debug`, its version name names the head commit, its targetSdk is 36 and its minSdk is 24

### Requirement: Early device trial procedure
The system SHALL document, in `trial.md` of this change, an adb procedure for one locked and unplugged 60-minute run on the Owner's phone on speaker: preconditions, install, start, lock, unplug, replug, collect, stop, uninstall and restore of every changed setting; what is recorded; and how pass, fail and "can't check yet" are told apart for survival, underruns and clock. The results are engineering evidence outside the Expo and native comparison and are not merge criteria.

#### Scenario: A person can run the trial from the document
- WHEN a person with the phone, a Mac with adb and the CI artifact follows `trial.md`
- THEN every step has an exact command or action, every changed setting is restored, and each outcome reads as pass, fail or can't check yet by a written rule

#### Scenario: A short or disturbed run is not a pass
- WHEN the run is shorter than 60 minutes locked and unplugged, a round trip to the phone exceeds 100 ms in five tries, or the phone was touched, charged or called during the run
- THEN the affected result is "can't check yet", never pass

### Requirement: Evidence boundary
The system SHALL state, in the header of every engine test file, in `trial.md` and in the PR body, that JVM, CI and emulator results and the early device check are engineering evidence only: they do not count for QN-01, QN-02 or an M0 threshold, and the early check's numbers are never reported for either candidate.

#### Scenario: Engine test headers state the boundary
- WHEN the first 20 lines of each test file under `probe/engine/src/test` are read
- THEN each says engineering evidence only and names QN-01, QN-02 and M0
