# Delta for Probe Signal

## ADDED Requirements

### Requirement: Pinned JVM toolchain
The system SHALL build the `probe/core` module with the Gradle wrapper 9.4.1 pinned to distribution SHA-256 `2ab2958f2a1e51120c326cad6f385153bb11ee93b3c216c5fccebfdfbb7ec6cb`, the Kotlin JVM plugin 2.2.10, a JDK 17 toolchain declared in `probe/core/build.gradle.kts`, and dependencies locked in strict mode, with no Android dependency.

#### Scenario: Core tests run on a clean checkout
- WHEN a contributor with JDK 17 runs `cd probe && ./gradlew :core:test` on a clean checkout
- THEN the build downloads the distribution matching the pinned checksum, resolves dependencies from `probe/core/gradle.lockfile` and runs every core test

#### Scenario: Lock drift is refused
- WHEN a resolved module is missing from `probe/core/gradle.lockfile` or differs from it
- THEN the build fails with a lock state error

### Requirement: Generated test signals only
The system SHALL produce every probe sound from code in `quietnook.probe.core.signal`: a phase-continuous sine, seeded pink noise and a sync chirp, each bounded to [-1, 1]. No recording, image or prototype media enters the change.

#### Scenario: Sine continues across blocks
- WHEN a sine is rendered as one block and as many short blocks of the same total length
- THEN both renders are sample-identical

#### Scenario: Pink noise repeats for a seed and has a pink slope
- WHEN pink noise is rendered twice with the same seed
- THEN both renders are sample-identical, and the octave band level falls by 3 dB per octave within ±1 dB between 125 Hz and 4 kHz

#### Scenario: Sync chirp from its frame
- WHEN a chirp is scheduled at frame N
- THEN samples before N are unchanged and samples from N equal the reference chirp for the declared chirp length

#### Scenario: Chirp scheduled in the past
- WHEN a chirp is scheduled before the frames already rendered
- THEN the call fails with `IllegalArgumentException`

#### Scenario: No media file enters the change
- WHEN the files the change adds are listed against the base branch
- THEN none is an audio, image or HTML file

### Requirement: Five-slot bus with smoothed levels
The system SHALL hold five slots per bus, each with one generator and an integer level 0–100 mapped to gain by the declared probe curve, where level 0 is exact silence, the curve rises monotonically, a level change ramps the gain envelope over the declared smoothing time, and slot 1's bed and tone together stay within the slot maximum.

#### Scenario: Sweeping one slot moves only its band
- WHEN `bedEnabled` is false and slot k of the porch stand-in sweeps 0, 50, 100 while the other slots stay at 50
- THEN the Goertzel level over a window of at least 1 s at slot k's frequency rises with the level and every other slot's frequency changes by less than 0.5 dB

#### Scenario: No envelope step on a level change
- WHEN a slot level jumps from 0 to 100 in one command
- THEN no per-sample change of that slot's gain envelope exceeds the slot maximum gain divided by the smoothing length in samples

#### Scenario: Invalid level
- WHEN a level outside 0–100 or a slot outside 0–4 is set
- THEN the call fails with `IllegalArgumentException` and the mix is unchanged

### Requirement: Room switch retires the outgoing bus
The system SHALL switch room stand-ins by fading in the incoming bus and fading out the outgoing bus within the declared retirement interval, with linear envelopes whose sum stays at or below 1, then return the outgoing bus to the preallocated pool, so that exactly one bus is active after the interval that follows the final switch.

#### Scenario: Single switch without bed
- WHEN `bedEnabled` is false and the mixer switches from porch to café stand-in
- THEN café frequencies rise, porch frequencies fall, and after the retirement interval `activeBusCount` is 1 and every porch frequency reads below −90 dBFS over a window of at least 1 s

#### Scenario: Retirement with bed matches a render without the old room
- WHEN `bedEnabled` is true and the mixer switches from porch to café stand-in
- THEN after the retirement interval the output is sample-identical to a render with the same seed and café bus start frame in which the porch bus never existed

#### Scenario: Rapid switches
- WHEN the room switches porch, café, porch, café within 100 ms
- THEN after the retirement interval from the final switch `activeBusCount` is 1 and the output matches a café-only reference render

#### Scenario: Pool full
- WHEN a switch arrives while every pooled bus is fading
- THEN the oldest fading bus is cut with the declared mute-ramp fade, the incoming room starts at once on the spare bus, any further request before a bus frees is replaced by the latest one, and nothing is allocated

#### Scenario: Same room selected
- WHEN the active room is selected again
- THEN no bus starts or fades and the output is sample-identical to a render without the command

### Requirement: Master mute gate
The system SHALL ramp the master output, including any sync chirp, to exact digital zero within the declared mute ramp when muted, keep it at zero while muted, and restore the current mix on unmute without rebuilding buses.

#### Scenario: Mute reaches digital silence with a chirp scheduled
- WHEN mute is set during a five-slot render and a chirp is scheduled inside the muted span
- THEN every sample after the mute ramp is exactly 0.0

#### Scenario: Level change while muted
- WHEN levels change while muted
- THEN output stays exactly 0.0, and after unmute the new levels are heard with the same bus identities

### Requirement: Peak ceiling
The system SHALL keep the rendered master output at or below the declared peak ceiling with all five slots at 100, the bed on, a room-switch fade in progress and a sync chirp present.

#### Scenario: Worst case
- WHEN all slots are at 100 with the bed on, a switch is in progress and a chirp plays
- THEN the peak of the render is at or below the declared ceiling

### Requirement: Allocation-free steady-state render
The system SHALL render blocks on a single caller thread without allocating once warmed up; the hand-off between threads belongs to the Android service change.

#### Scenario: Ten seconds of render allocate nothing
- WHEN the mixer renders 10 s of blocks with level changes, switches and mute toggles after 1 s of warm-up, in a test JVM started with `-XX:-DoEscapeAnalysis`
- THEN the HotSpot per-thread allocated-bytes counter of the rendering thread does not increase beyond the measured cost of reading it

### Requirement: Offline level analysis
The system SHALL provide peak dBFS, windowed RMS, Goertzel band level and a digital-silence check for the core tests and later captures.

#### Scenario: Known signals
- WHEN the helpers read a full-scale sine and a sine at −20 dBFS
- THEN peak, RMS and the Goertzel level at the sine frequency match the expected values within 0.1 dB

#### Scenario: Silence check is exact
- WHEN one sample of an all-zero buffer is set to the smallest positive float
- THEN the digital-silence check returns false

### Requirement: Core tests in CI
The system SHALL run the core tests in a CI job named `probe-core` on JDK 17 after validating the Gradle wrapper with `gradle/actions/wrapper-validation` pinned to a commit, for pull requests that touch `probe/` or the workflow.

#### Scenario: Pull request touching the probe
- WHEN a pull request changes a file under `probe/`
- THEN the `probe-core` job validates the wrapper, runs `./gradlew :core:test` on JDK 17 and fails if any test fails

#### Scenario: Tampered wrapper
- WHEN `gradle-wrapper.jar` does not match a published Gradle wrapper checksum
- THEN the `probe-core` job fails before running tests
