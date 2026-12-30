# Delta for Probe Signal

## ADDED Requirements

### Requirement: Table-backed sine tones
The system SHALL generate each sine from one table of 4 800 samples, filled once at construction with the sine formula of change `probe-signal-core` for frames 0 to 4 799, so that rendering a tone reads the table and calls no trigonometric function. The output at frame n SHALL equal that formula at frame n modulo 4 800, bit for bit, however long the render and across a reset. The system SHALL refuse a frequency that does not complete a whole number of cycles in 4 800 frames at the sample rate.

#### Scenario: Equal to the direct formula over the first 200 table lengths
- WHEN each of the ten profile tones renders 960 000 frames in blocks of mixed sizes
- THEN every sample has the same float bits as the direct formula at the same frame

#### Scenario: Exact phase after a long run and after a reset
- WHEN each of the ten profile tones has rendered 60 minutes and then renders one more second, and is then reset and renders 4 800 frames
- THEN every sample of that second has the same float bits as the direct formula at the frame reduced modulo 4 800, and the samples after the reset equal the first 4 800 samples of a new generator

#### Scenario: Tone that does not fit the table
- WHEN a sine is made at 1 005 Hz at 48 kHz, or a mixer is made from a profile with an 875 Hz porch tone
- THEN construction fails with `IllegalArgumentException`

### Requirement: Profile refuses an impossible ceiling or level range
The system SHALL refuse a `ProbeProfile` whose peak ceiling is above 0 dBFS or whose level floor is not below its level top.

#### Scenario: Ceiling above full scale
- WHEN a profile is made with `peakCeilingDbfs` of 0.5
- THEN construction fails with `IllegalArgumentException`, and a ceiling of 0.0 is accepted

#### Scenario: Inverted level range
- WHEN a profile is made with `levelFloorDb` of 0.5 and the default `levelTopDb` of 0.0
- THEN construction fails with `IllegalArgumentException`

### Requirement: Allocation-free waiting room
The system SHALL start a waiting room, and cut the oldest fade for a request that arrives while every bus plays, without allocating on the rendering thread once warmed up.

#### Scenario: Waiting room starts and the request cuts at once
- WHEN five buses play with no cut in progress, a room request arrives and the render continues until the waiting room starts, after a warm-up of the same sequence, in a test JVM whose input arguments the test first checks for `-XX:-DoEscapeAnalysis` and `-XX:TieredStopAtLevel=1`
- THEN `cutFades` rises by 1 when the request arrives, `busesStarted` rises by 1 inside the measured span, and the rendering thread's allocated-bytes counter does not rise beyond the measured cost of reading it

#### Scenario: Pool-full allocation check verifies its JVM
- WHEN the pool-full sequence is measured for allocation
- THEN the test first checks that the test JVM input arguments contain `-XX:-DoEscapeAnalysis` and `-XX:TieredStopAtLevel=1`

### Requirement: Spare bus starts the fifth room at once
The system SHALL start the room of a request that arrives while every pooled bus is fading on the spare bus in the same call, so that five buses play right after it.

#### Scenario: Fifth request
- WHEN three switches have filled the pool of four buses and a fourth switch arrives while all four are fading
- THEN right after the call `activeBusCount` is 5 and `busesStarted` has risen by 4 since the first switch

### Requirement: A cut never lengthens a fade
The system SHALL end a fade that is cut with less than the mute ramp left at its own end, not after a full mute ramp.

#### Scenario: Fade cut with 480 frames left
- WHEN the bed is off, the first fade of a sequence has 480 frames left and a request cuts it
- THEN five buses play right after the request and four after 480 more frames
