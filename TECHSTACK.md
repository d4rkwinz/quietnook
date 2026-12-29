# QuietNook technology proposal

Decision requested for M0 only. Try Android on physical phones first. Evaluate React Native with TypeScript for shared screens, localization and typed commands, Kotlin for session ownership and a native mixer. Keep iOS as a later feasibility target with a Swift adapter. Team experience, deployment floors, release toolchain and framework are unconfirmed.

| Candidate | Same test of five layers, lock, route loss and later parity | Main cost and reversal |
|---|---|---|
| React Native plus native engine | Share presentation and command schema. Keep render callbacks, scheduling and interruption handling independent of JS. | Two runtimes and adapter lifetime races. Prefer Kotlin UI if remounts duplicate events, frame stalls persist or no shared UI team exists. |
| Kotlin Android then Swift iOS | Direct platform lifecycle integration. Strong fallback for M0 control measurement. | Duplicate screen work and parity checks. Prefer if Android is the only funded target or native ownership materially improves reliability. |
| Web shell around reference | Quick visual reuse. Require identical output evidence through suspension and route changes. | Browser lifecycle and native controls need proof. Reconsider only after equivalent device results and lower maintenance cost. |

## Trial candidates only

| Candidate | Proposed role and decision |
|---|---|
| React Native, strict TypeScript, Expo development build | Slim shell for potential iOS reuse. Test New Architecture, Hermes and one Expo Modules API bridge for native access. Check [development builds](https://docs.expo.dev/develop/development-builds/introduction/) before pinning. |
| Kotlin Media3 MediaSessionService and AudioTrack | Trial SimpleBasePlayer adapter for session commands, streaming five-slot PCM mixer for synthesis. Measure buffer latency. Skip ExoPlayer track playback for custom mixing. |
| Jetpack DataStore | One atomic native record. Defer SQLite until relational queries arise. |
| Expo Router and Zustand | Defer until multiple routes or independent JS state justify them. One screen reads native snapshots via useSyncExternalStore. |
| Reanimated and Skia | Consider M2 animation only after static M0–M1 baseline. Profile blur, frames and battery first. |
| JUnit, Jest, Maestro | Fake-clock Kotlin tests first, lightweight JS rendering tests and a few UI smoke flows. Shipworthy UI assessment subject to tool support. Capture audio separately. |
| Swift AVAudioEngine | Later iOS candidate only. Compare replaceable rendered PCM loops for easier parity against repetition and bundle size. |

Compare synthesized, recorded and hybrid sources for scene fit, rights, package size, repetition and device cost. Native PCM is one trial option. Compare a shared C++ DSP core only if duplication or measured performance warrants its build complexity. A generic track player needs evidence of independent envelopes, event or loop scheduling and retirement. Test Android media session integration for the custom renderer including notification, service stop and focus denial. A documented player service alone cannot establish custom mixer continuity.

Official references reviewed 2026-12-29. [React Native native modules](https://reactnative.dev/docs/turbo-native-modules-introduction) describes typed platform integration. [Android media sessions](https://developer.android.com/media/media3/session/background-playback) describes playback outside the activity. [Android audio focus](https://developer.android.com/media/optimize/audio-focus) documents differing system behavior across versions. [Apple engine reference](https://developer.apple.com/documentation/avfaudio/avaudioengine) is a later investigation starting point. Validate Apple session categories, interruptions, route events, background capability and lock controls before promising parity.

Before M0 select compatible stable versions from official release matrices, pin node and package manager, framework, JDK, Gradle, Android SDK, optional native tools and dependencies with lockfiles. Record min and target API, ABIs, service declarations, permissions and OS restrictions. Repeat for Xcode, Swift and minimum iOS later. No version combination or device support has been verified.

[Android 17 hardening](https://developer.android.com/about/versions/17/changes/bg-audio) reviewed 2026-12-29 requires visibility or a qualifying non-short foreground service for affected audio interactions. Target API 37 adds while-in-use capability requirements for this media case. Start mediaPlayback service from visible user action. Playback can fail silently and focus can return AUDIOFOCUS_REQUEST_FAILED. Avoid background retries after expiry. Test Android 15 target focus restrictions separately. Media3 can leave foreground after ten minutes of inactivity. Never assume process survival. Check [16 KB compatibility](https://developer.android.com/guide/practices/page-sizes) for every native dependency, service permissions, store declarations and target rules before release. Verify Expo SDK pairing, Media3 adapter APIs and DataStore migration behavior before pinning.
