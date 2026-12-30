# Codebase Analysis: probe-signal-core

Generated: 2026-12-30
Scope: Add a pure Kotlin/JVM module `probe/core` that generates the M0 probe's test sound from scratch (sine, seeded pink noise, sync chirp), mixes five slots per room stand-in with smoothing, room-switch retirement, a mute gate and a peak ceiling, renders on one thread without steady-state allocation, and offers offline level analysis. Revised 2026-12-30 after critique. First of the M0 changes listed in [plan.md](plan.md).

## Code Facts
- [Direct] The repository holds documents and team setup only; no source file, Gradle build, package manifest or test exists — ran: `git ls-tree -r --name-only origin/main` at `fd7e6a0` (39 files: Markdown, `.github/pr-naming/*`, `.github/scripts/check-links.cjs`, `.github/workflows/pr-naming.yml`, `.orpus/config.toml`, `.orpus/protocol/*`, `.orpus/team/*`, `.orpus/templates/*`, `.dev/*`, `.claude/settings.json`, `.gitattributes`, `.gitignore`)
- [Direct] The stack is undecided and nothing is installed; candidates are only in TECHSTACK.md — `.dev/project.md:9-11`
- [Direct] D8 allows work on the M0 feasibility trial; M1 and later need the M0 result and an Owner stack decision; no release, publication, distribution or spending authority — `docs/context.md:14`
- [Direct] M0 uses "the same Kotlin engine in a minimal Activity and Expo shell" and "static stand-ins for the engineering baseline only" — `docs/delivery.md:23`
- [Direct] M0 thresholds: zero new underruns, no unintended gap over 20 ms above calibrated capture resolution, muted output at noise floor, clock error ≤1 s after 60 minutes, 50 remounts with zero duplicate events or orphan buses — `docs/delivery.md:25`
- [Direct] QN-01 needs "synchronized output" showing each slot responding, incoming sound, outgoing retirement and "no second active old bus after the declared retirement interval" — `docs/spec.md:7`
- [Direct] Architecture asks the audio owner to fade the old bus, tag callbacks by generation, release retired sources even after rapid taps, and to "Schedule output on the audio clock with preallocated buffers. Avoid disk, locks and UI calls on render callbacks." — `ARCHITECTURE.md:9`, `ARCHITECTURE.md:16`
- [Direct] TECHSTACK proposes a "streaming five-slot PCM mixer for synthesis" in Kotlin and "Fake-clock Kotlin tests first" — `TECHSTACK.md:16`, `TECHSTACK.md:20`
- [Direct] Mix vectors are five integers 0–100 per room; active levels derive from them — `DATA_MODEL.md:12`, `DATA_MODEL.md:14`
- [Direct] Media rule: keep the historical HTML and images out; other media only with a rights record in docs/assets.md — `.dev/project.md:57`, `AGENTS.md:3`
- [Direct] Public repository: no personal paths, emails, credentials, session IDs, private data or captures — `.dev/project.md:56`
- [Direct] Build Commands says "There are no app build, format, lint or test commands yet. The change that adds the app adds them here and in the process contract."; its table lists the naming, validator, spec and link gates only — `.dev/project.md:62-72`
- [Direct] The process contract says "The repository has no application code yet, so it has no build, format, lint or test gate. The change that adds the app adds those commands here and in `.dev/project.md`."; its gates are naming, vendored validator, specs and relative links — `.orpus/protocol/process-contract.md:9-14`
- [Inferred] The probe core is the first code that adds a gate, so this change adds its probe-only test command to both files and corrects their "no code" sentences, without implying a stack choice (lead, 2026-12-30)
- [Direct] The only workflow pins actions by major tag (`actions/checkout@v4`, `actions/setup-node@v4`) and sets `permissions: contents: read` — `.github/workflows/pr-naming.yml:7-8`, `.github/workflows/pr-naming.yml:22-27`
- [Direct] `.gitattributes` has one rule, for the vendored validator; nothing covers `gradlew` line endings or `.jar` files — `.gitattributes:1`
- [Direct] No spec domains exist yet — ran: `ls .dev/specs` (only `.gitkeep`)
- [Direct] Expo SDK 58.0.0 (2026-10-15) pairs with React Native 0.88; its app template wrapper is Gradle 9.4.1 and sets `android.builtInKotlin=false` — https://docs.expo.dev/versions/latest/ , https://raw.githubusercontent.com/expo/expo/sdk-58/templates/expo-template-bare-minimum/android/gradle/wrapper/gradle-wrapper.properties (read 2026-12-30)
- [Direct] AGP 9.2 lists Gradle 9.4.1, KGP 2.2.10 and JDK 17 as minimum and default, maximum API 37.0 — https://developer.android.com/build/releases/agp-9-2-0-release-notes (read 2026-12-30)
- [Direct] React Native 0.88.0's Gradle plugin catalog has `agp = "9.2.1"`, `kotlin = "2.2.0"`; the AGP 9.2.1 POM depends at runtime on `kotlin-gradle-plugin` 2.2.10 — https://raw.githubusercontent.com/facebook/react-native/v0.88.0/packages/gradle-plugin/gradle/libs.versions.toml , https://dl.google.com/android/maven2/com/android/tools/build/gradle/9.2.1/gradle-9.2.1.pom (read 2026-12-30)
- [Direct] Expo SDK 58 autolinking maps Kotlin 2.2.10 to KSP `2.2.10-2.0.2`, so Expo modules accept Kotlin 2.2.10 — https://raw.githubusercontent.com/expo/expo/sdk-58/packages/expo-modules-autolinking/android/expo-gradle-plugin/expo-autolinking-plugin/src/main/kotlin/expo/modules/plugin/KSPLookup.kt (read 2026-12-30)
- [Direct] Kotlin's own table supports KGP 2.2.0–2.2.10 on Gradle 7.6.3–8.14; Gradle 9.4.1 is tested with Kotlin 2.0.0 through 2.3.20-Beta1 — https://kotlinlang.org/docs/gradle-configure-project.html , https://docs.gradle.org/9.4.1/userguide/compatibility.html (read 2026-12-30)
- [Direct] Gradle 9.4.1 distribution SHA-256 is `2ab2958f2a1e51120c326cad6f385153bb11ee93b3c216c5fccebfdfbb7ec6cb` — https://services.gradle.org/distributions/gradle-9.4.1-bin.zip.sha256 (read 2026-12-30)
- [Direct] Gradle 9 fails the test task when test sources exist but no test is discovered; with no test sources it does not fail — https://docs.gradle.org/9.4.1/userguide/upgrading_major_version_9.html (read 2026-12-30)
- [Direct] `gradle/actions` v6.5.0 (2026-12-11) tags commit `e8fca55a592a1b6a1217db26eec54c8faaf5aceb`, which contains `wrapper-validation/action.yml` — ran: `gh api repos/gradle/actions/releases/latest`, `gh api repos/gradle/actions/git/tags/d9d69bd53b82c40a04b07db222e699e178d0a04e`
- [Supported] Kotlin 2.2.10 on Gradle 9.4.1 with JDK 17 is the documented Android pairing (AGP 9.2 notes) and the version both candidates would load (AGP 9.2.1 POM, Expo KSP lookup); for a JVM-only module Kotlin's table stops at Gradle 8.14, so Gradle deprecation warnings are possible — citations above
- [Inferred] Using one Kotlin version everywhere avoids relying on forward metadata reading, which Kotlin describes as "Preferably (but we can't guarantee it)" — https://kotlinlang.org/docs/kotlin-evolution-principles.html (read 2026-12-30)

## Execution Flow
1. **Entry**: `probe/core/src/main/kotlin/quietnook/probe/core/mix/Mixer.kt:render(out, frames)`: the owner (later the Android render thread; in this change a JUnit test) asks for one block of mono float samples.
2. **Step**: `Mixer.setLevel()`, `switchRoom()`, `setMuted()` and `scheduleChirp()`: each command takes effect at the call, between two `render` calls, so at a block boundary; a room that waits for a free bus starts at the end of the render chunk in which a bus frees. All calls come from one thread in this change.
3. **Step**: `Bus.render()`: each active bus renders its five `Slot`s; each slot multiplies its generator by a smoothed gain from `ProbeProfile.levelToGain`.
4. **Step**: `Mixer.render()`: buses are summed with linear fade envelopes whose sum stays at or below 1; a fully faded outgoing bus is returned to the preallocated pool; the sync chirp is added when scheduled; then the mute gate ramps, so it silences the chirp too.
5. **Exit**: the filled block goes to the caller; `analysis/*` reads rendered blocks in tests.

## Affected Files
| File | Why |
|------|-----|
| `probe/settings.gradle.kts`, `probe/gradle/libs.versions.toml`, `probe/gradle/wrapper/*`, `probe/gradlew`, `probe/gradlew.bat`, `probe/gradle.properties`, `probe/.gitignore` | New Gradle root with pinned toolchain and wrapper jar; no root `build.gradle.kts` |
| `probe/core/build.gradle.kts`, `probe/core/gradle.lockfile` | New JVM module, locked dependencies |
| `probe/core/src/main/kotlin/quietnook/probe/core/**` | `ProbeProfile.kt`; generators in `signal/`; slot, bus, rooms and mixer in `mix/`; level analysis in `analysis/` |
| `probe/core/src/test/kotlin/quietnook/probe/core/**` | The 24 tests named in tasks.md, in 8 files |
| `.github/workflows/probe-core.yml` | CI job `probe-core` |
| `.gitattributes` | Line endings for `gradlew`, `gradlew.bat`; `*.jar` binary |
| `.dev/project.md` | Probe-only test command in Build Commands; "no code" sentences corrected |
| `.orpus/protocol/process-contract.md` | Probe-only test gate; "no application code yet" sentence corrected (owner-review by its own text) |

## Conventions to Follow
- Branch and titles `type(scope): summary`, checked with `node .github/pr-naming/standard.cjs check` — `.dev/project.md:55`
- Actions by major tag, least permissions, `persist-credentials: false` — `.github/workflows/pr-naming.yml:7-24`
- English prose, relative links — `AGENTS.md:3`

## Tests Covering the Flow
- None exist — searched: `git ls-files` (no test files)
