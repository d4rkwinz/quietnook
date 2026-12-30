# Delta for Probe Signal

## ADDED Requirements

### Requirement: Pinned JVM toolchain
The system SHALL build the `probe/core` module with the Gradle wrapper 9.4.1 pinned to distribution SHA-256 `2ab2958f2a1e51120c326cad6f385153bb11ee93b3c216c5fccebfdfbb7ec6cb` and a `gradle-wrapper.jar` equal to the published 9.4.1 wrapper checksum `55243ef57851f12b070ad14f7f5bb8302daceeebc5bce5ece5fa6edb23e1145c`, the Kotlin JVM plugin 2.2.10, a JDK 17 toolchain declared in `probe/core/build.gradle.kts`, a test JVM started with `-XX:-DoEscapeAnalysis`, and dependencies locked in strict mode, with no Android dependency, plugin or import. The test task SHALL fail on any failing, skipped or missing test: it sets no `ignoreFailures`, test exclusion or disabled flag.

#### Scenario: Core tests run on a clean checkout
- WHEN a contributor with JDK 17 runs `cd probe && ./gradlew :core:test` on a clean checkout
- THEN the build downloads the distribution matching the pinned checksum, resolves dependencies from `probe/core/gradle.lockfile`, and runs all 24 named core tests, none skipped, failed or errored

#### Scenario: Lock drift is refused
- WHEN a resolved module is missing from `probe/core/gradle.lockfile` or differs from it
- THEN the build fails with a lock state error

#### Scenario: Wrapper jar checked before it runs
- WHEN `probe/gradle/wrapper/gradle-wrapper.jar` differs from the published 9.4.1 wrapper checksum
- THEN the wrapper check fails before any command runs `gradlew`

### Requirement: Declared probe values
The system SHALL hold every probe value in one `ProbeProfile`, equal to the table "Declared probe values" in the blueprint: 48 000 Hz mono float, 480-frame block, level 0 silent and levels 1 to 100 linear in dB from −60 dB to 0 dB of the slot maximum, slot maximum −17 dBFS, slot index 0 (the first slot, product slot 1) holding the bed and the tone at half the slot maximum each, smoothing 50 ms, retirement 2 000 ms, mute ramp 20 ms, a pool of 4 buses plus 1 spare, porch tones 870, 1 270, 1 520, 1 700 and 1 900 Hz, café tones 550, 810, 1 050, 1 400 and 1 460 Hz, the bed on by default, a 100 ms chirp from 2.5 to 6 kHz at −20 dBFS and a peak ceiling of −1 dBFS.

#### Scenario: Profile matches the blueprint
- WHEN the default `ProbeProfile` is read
- THEN every value equals the blueprint table

### Requirement: Generated test signals only
The system SHALL produce every probe sound from code in `quietnook.probe.core.signal`: a phase-continuous sine, seeded pink noise and a sync chirp, each bounded to [-1, 1]. No recording, video, image or prototype media enters the change.

#### Scenario: Sine continues across blocks
- WHEN a sine is rendered as one block and as many short blocks of the same total length
- THEN both renders are sample-identical

#### Scenario: Pink noise repeats for a seed and has a pink slope
- WHEN pink noise is rendered twice with the same seed
- THEN both renders are sample-identical, and the octave band level falls by 3 dB per octave within ±1 dB between 125 Hz and 4 kHz

#### Scenario: Every generator stays within full scale
- WHEN each generator renders at its maximum setting
- THEN every sample is within [-1, 1]

#### Scenario: Sync chirp from its frame
- WHEN a chirp is scheduled at frame N
- THEN samples before N are unchanged and samples from N equal the reference chirp for the declared chirp length

#### Scenario: Chirp scheduled in the past or over another chirp
- WHEN a chirp is scheduled before the frames already rendered, or so that it overlaps a chirp already scheduled
- THEN the call fails with `IllegalArgumentException`

#### Scenario: No media file enters the change
- WHEN the files the change adds are listed against the base branch
- THEN none is an audio, video, image or HTML file, and none is under a `resources` folder of `probe/`

### Requirement: Five-slot bus with smoothed levels
The system SHALL hold five slots per bus, indexes 0 to 4, each with one generator and an integer level 0–100 mapped to gain by the declared probe curve, where level 0 is exact silence, the curve rises monotonically, a level change ramps the gain envelope linearly over the declared smoothing time, and slot index 0's bed and tone together stay within the slot maximum.

#### Scenario: Level zero is exact silence
- WHEN every slot of a bus is at level 0
- THEN every rendered sample is numerically equal to 0.0f

#### Scenario: Sweeping each slot moves only its band
- WHEN `bedEnabled` is false and, for each of the five slots of the porch and of the café stand-in in turn, the slot sweeps 0, 50, 100 while the other slots stay at 50
- THEN the Goertzel level at the swept slot's frequency rises at each step, and every other slot's frequency changes by less than 0.5 dB, over rectangular windows of a whole multiple of 4 800 samples and at least 48 000

#### Scenario: No envelope step on a level change
- WHEN a slot level jumps from 0 to 100 in one command
- THEN the slot's gain envelope reaches the target within 2 400 samples plus one 480-frame block, and no per-sample change exceeds the slot maximum gain divided by 2 400 by more than 1e-6 of the slot maximum gain

#### Scenario: Invalid level
- WHEN a level outside 0–100 or a slot outside 0–4 is set
- THEN the call fails with `IllegalArgumentException` and the mix is unchanged

### Requirement: Room switch retires the outgoing bus
The system SHALL start in the porch stand-in at full envelope from frame 0, and switch room stand-ins by fading in the incoming bus and fading out the outgoing bus within the declared retirement interval, with linear envelopes whose sum stays at or below 1, the outgoing gain ending at exactly 0.0 and the incoming gain at exactly 1.0, then return the outgoing bus to the preallocated pool, so that exactly one bus is active once the retirement interval has passed, counted from the start of the last incoming bus; a request that waited for a free bus starts its bus later than its switch call. A bus taken from the pool resets its generators, seeded noise included, at its start frame.

#### Scenario: Single switch without bed
- WHEN `bedEnabled` is false and the mixer switches from porch to café stand-in
- THEN between two consecutive 1 s windows inside the 2 000 ms interval the café frequencies rise and the porch frequencies fall, and from the end of the interval `activeBusCount` is 1 and every porch frequency reads below −90 dBFS over a window of at least 1 s

#### Scenario: Retirement with bed matches a render without the old room
- WHEN `bedEnabled` is true and the mixer switches from porch to café stand-in
- THEN after the retirement interval the output is sample-identical to a render with the same seed and café bus start frame in which the porch bus never existed

#### Scenario: Rapid switches
- WHEN the room switches porch, café, porch, café within 100 ms
- THEN after the retirement interval from the final switch `activeBusCount` is 1 and the output matches a café-only reference render

#### Scenario: Pool full
- WHEN a switch arrives while every pooled bus is fading
- THEN the oldest fading bus is cut with the declared mute-ramp fade and `cutFades` rises by 1, the incoming room starts at once on the spare bus, any further request before a bus frees is replaced by the latest one, the room of the last request is the room heard, and the rendering thread's allocated-bytes counter does not rise across the sequence beyond the measured cost of reading it

#### Scenario: Same room selected
- WHEN the active room is selected again
- THEN no bus starts or fades and the output is sample-identical to a render without the command

### Requirement: Master mute gate
The system SHALL ramp the master output, including any sync chirp, to exact digital zero (every sample numerically equal to 0.0f) within the declared 20 ms mute ramp when muted, keep it at zero while muted, and restore the current mix on unmute without starting a bus.

#### Scenario: Mute reaches digital silence with a chirp scheduled
- WHEN mute is set during a five-slot render and a chirp is scheduled inside the muted span
- THEN every sample after the mute ramp is numerically equal to 0.0f

#### Scenario: Level change while muted
- WHEN levels change while muted
- THEN output stays numerically equal to 0.0f, `busesStarted` is unchanged across mute and unmute, and after unmute every slot's Goertzel level is within 0.1 dB of the same commands rendered without mute

### Requirement: Peak ceiling
The system SHALL keep the rendered master output at or below the declared peak ceiling of −1 dBFS (0.8913) with all five slots at 100, the bed on, a room-switch fade in progress and a sync chirp present, and through the pool-full sequence.

#### Scenario: Worst case
- WHEN all slots are at 100 with the bed on, a porch to café switch is mid-fade and a chirp overlaps it
- THEN the peak of the render is at or below 0.8913

#### Scenario: Pool-full cut
- WHEN the pool-full sequence runs with all slots at 100, the bed on and a chirp present
- THEN the peak of the render is at or below 0.8913

### Requirement: Allocation-free steady-state render
The system SHALL render blocks on a single caller thread without allocating once warmed up; the hand-off between threads belongs to the Android service change.

#### Scenario: Ten seconds of render allocate nothing
- WHEN the mixer renders 10 s of blocks with level changes, switches and mute toggles after 1 s of warm-up, in a test JVM whose input arguments the test first checks for `-XX:-DoEscapeAnalysis`
- THEN the HotSpot per-thread allocated-bytes counter of the rendering thread does not increase beyond the measured cost of reading it

### Requirement: Offline level analysis
The system SHALL provide peak dBFS, windowed RMS, Goertzel band level and a digital-silence check for the core tests and later captures. A full-scale sine reads 0 dBFS peak, −3.01 dBFS RMS and 0 dBFS Goertzel level at its frequency; the Goertzel window is rectangular.

#### Scenario: Known signals
- WHEN the helpers read a full-scale sine and a sine at −20 dBFS
- THEN peak, RMS and the Goertzel level at the sine frequency match the expected values within 0.1 dB

#### Scenario: Silence check is exact
- WHEN one sample of an all-zero buffer is set to the smallest positive float
- THEN the digital-silence check returns false

### Requirement: Core tests in CI
The system SHALL run the core tests in a CI job named `probe-core` on Temurin JDK 17, with read-only permissions and no step condition or `continue-on-error`, after validating the Gradle wrapper with `gradle/actions/wrapper-validation` pinned to a commit, for pull requests that touch `probe/` or the workflow file.

#### Scenario: Pull request touching the probe
- WHEN a pull request changes a file under `probe/` or `.github/workflows/probe-core.yml`
- THEN the `probe-core` job validates the wrapper, runs `./gradlew :core:test` on JDK 17 and fails if any test fails

#### Scenario: Tampered wrapper
- WHEN `gradle-wrapper.jar` does not match a published Gradle wrapper checksum
- THEN the `probe-core` job fails before running tests

### Requirement: Probe command documented
The system SHALL list `cd probe && ./gradlew :core:test`, labelled probe-only, in Build Commands of `.dev/project.md` and as a gate in `.orpus/protocol/process-contract.md`, without implying a choice of product stack.

#### Scenario: Both files name the probe-only command
- WHEN the two files are read
- THEN each has a line holding the command and the label probe-only
