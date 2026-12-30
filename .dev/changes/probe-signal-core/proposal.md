# Proposal: Probe signal core with offline render checks

**Status**: approved

## Summary

Add `probe/core`, a pure Kotlin/JVM module that generates the M0 probe's test sound from scratch, mixes five slots per room stand-in with smoothing, room-switch retirement, a mute gate and a peak ceiling, renders on one thread without steady-state allocation, and provides offline level analysis. It is change 1 of the M0 plan in [plan.md](plan.md) and runs entirely on a Mac with JUnit.

## Motivation

M0 asks whether listening can safely follow a running clock on Android through lock, focus loss and route loss, and compares a minimal native Activity with an Expo shell on the same Kotlin engine (`docs/delivery.md:23`). No code exists yet (`.dev/project.md:9-11`). Both candidates need one engine whose sound, mixing and retirement behave the same. Building and testing that core first, without Android, keeps the first change small and checkable without a phone, and fixes the Kotlin version the shared engine uses so neither candidate is favoured. The plan reaches the Owner's phone right after the next change (plan section 2, early device check).

## Requirements

### Problem Statement
The M0 candidates need one shared, deterministic sound core and offline checks of its mixing before any device work starts.

### Target Users
The M0 builder, the independent tester and reviewer, and the Owner, who reads the comparison.

### User Stories
1. As the builder, I want generated test signals and a five-slot mixer that run on the JVM so that I can check mixing, retirement and mute without a phone.
2. As the tester, I want named offline tests whose names and results I can check, so that I can verify the core on a clean checkout and an empty or failing build cannot pass.
3. As the Owner, I want the core built on the toolchain the Expo candidate already uses so that the later engine is shared unchanged by both candidates.

### Success Criteria
- [ ] `cd probe && ./gradlew :core:test` runs all 24 named tests, none skipped, failed or errored, on JDK 17 with Gradle 9.4.1 (distribution and wrapper jar checksums pinned), Kotlin 2.2.10 and strictly locked dependencies; the build cannot ignore a failing test.
- [ ] `ProbeProfile` holds exactly the declared probe values of the blueprint table.
- [ ] Every probe sound is generated in code; the diff adds no recording, video, image or prototype media.
- [ ] With the bed off, sweeping each of the five slots of both stand-ins changes only its own band; after a level jump the gain reaches its target within 50 ms plus one block, and no gain-envelope step is steeper than the smoothing allows.
- [ ] With the bed off, café tones rise and porch tones fall during the retirement interval, and porch tones read below −90 dBFS after it; with the bed on, the output after the interval equals a reference render in which the porch bus never existed.
- [ ] After rapid switches exactly one bus is active and the output matches a café-only reference; a full pool uses the spare bus, the latest request wins and nothing is allocated.
- [ ] Mute, including a scheduled chirp, reaches exact digital zero within the 20 ms mute ramp; unmute restores the mix without starting a bus.
- [ ] The worst case (all slots at 100, bed on, switch in progress, chirp) and the pool-full sequence stay at or below −1 dBFS.
- [ ] Ten seconds of steady-state render allocate nothing on the rendering thread with escape analysis off, which the test asserts.
- [ ] CI job `probe-core` succeeds on the PR head: it validates the wrapper with a commit-pinned action before the core tests on JDK 17, for pull requests that touch `probe/` or the workflow.

### Constraints
- Generated test signals only; no recordings, images or historical prototype material (`docs/delivery.md:23`; `.dev/project.md:57`).
- No Android dependency in `probe/core`.
- Toolchain: Gradle 9.4.1, Kotlin 2.2.10, JDK 17, the pairing AGP 9.2 documents and both candidates load ([plan.md](plan.md), section 3).
- One rendering thread in this change; no lock, disk or UI work and no allocation on the render path (`ARCHITECTURE.md:16`). The cross-thread hand-off belongs to plan change 2.
- Offline render results are engineering evidence only; they never count for QN-01, QN-02 or an M0 threshold (`docs/spec.md:7-8`, `docs/delivery.md:25-27`).
- No stack choice (`docs/context.md:14`). Wherever this change records the probe-only test command, it says that the product stack stays undecided.
- Public repository: no personal paths, emails, session IDs or captures (`.dev/project.md:56`).

### Open Questions
- None. The lead settled the earlier questions; see Settled decisions.

### Settled decisions (lead, 2026-12-30)
- Q1 Toolchain. Gradle 9.4.1 with KGP 2.2.10 and JDK 17 is the pairing AGP 9.2 documents ([AGP 9.2](https://developer.android.com/build/releases/agp-9-2-0-release-notes)); AGP 9.2.1 brings KGP 2.2.10 at runtime and Expo SDK 58 accepts Kotlin 2.2.10. Kotlin's own table stops at Gradle 8.14 for 2.2.x, so deprecation warnings are possible. No fallback versions: if task 1.1 does not build, stop and report to the lead.
- Q2 Probe values, corrected after critique: the table in [blueprint.md](blueprint.md), "Declared probe values". Tones chosen so no second or third harmonic lands within 25 Hz of another tone (closest is 40 Hz); chirp 2.5–6 kHz, above every tone; slot index 0 (the first slot, product slot 1) bed and tone at half the slot maximum each; pool of 4 plus a spare bus with latest request wins. The retirement interval is a probe value the Owner may revise at the threshold freeze; that does not block this change.
- Q3 Mono float output from the core; channel layout in plan change 2.
- Q4 Dependency locking in strict mode now; Gradle verification metadata in plan change 2, when Android dependencies arrive.
- Q5 Internal Kotlin package `quietnook.probe.core`; not an application ID, never published.

## Scope

### In Scope

- Gradle root `probe/` with the pinned wrapper and wrapper jar, version catalog, Kotlin 2.2.10, JDK 17 toolchain in `probe/core/build.gradle.kts`, strict dependency locking, `probe/.gitignore` for build output, `.gitattributes` rules
- `probe/core`: `ProbeProfile` (with `bedEnabled`), generators (sine, pink noise, sync chirp), slot, bus, room stand-ins, mixer with switch, retirement, pool, mute gate and peak ceiling
- Level analysis: peak dBFS, windowed RMS, Goertzel, digital silence
- 24 tests listed in tasks.md and the contract [criteria.json](criteria.json)
- CI workflow job `probe-core` in the layout of the blueprint
- The probe-only test command as a row in Build Commands of `.dev/project.md` and as a probe-only gate in `.orpus/protocol/process-contract.md`. In both files, the sentences that say no code or test command exists are corrected without implying a stack choice

### Out of Scope

- Separate change: audio service, bare native Activity, basic event log and export — plan change 2, followed by the early device check
- Separate change: threshold freeze and trial protocol (Owner review) — plan change 3
- Separate change: session policy with focus, route and recovery adapters — plan change 4
- Separate change: Expo shell — plan change 5
- Separate change: trial kit, including the gap finder — plan change 6
- Separate change: trial report — plan change 7
- Cross-thread command hand-off (plan change 2)
- Product mixes, room recipes and any recorded or licensed sound (D7)

## Affected Areas

| Area | Impact |
|------|--------|
| `probe/` (new) | Gradle root, `core` module and `probe/.gitignore` |
| `.github/workflows/probe-core.yml` (new) | CI job for the core tests |
| `.gitattributes` | Line endings for the wrapper scripts, `*.jar` binary |
| `.dev/project.md` | One probe-only row in Build Commands; the "no application code" and "no test commands yet" sentences corrected; the product stack stays undecided |
| `.orpus/protocol/process-contract.md` | Owner-review by its own text. A probe-only gate, `cd probe && ./gradlew :core:test`, and the "no application code yet" sentence corrected; the product stack stays undecided |
| `.dev/changes/probe-signal-core/plan.md` | M0 plan this change belongs to |

## Dependencies

- Owner approval of M0 (2026-12-30) and D8 (`docs/context.md:14`)
- This change is first; it depends on no other M0 change
- JDK 17 on the builder's machine and on the CI runner

## Risks

| Risk | Mitigation |
|------|------------|
| The JVM plugin on Gradle 9.4.1 warns or fails outside Kotlin's own table | `allWarningsAsErrors` covers Kotlin compiler warnings only; on failure stop and report to the lead |
| Offline results mistaken for device evidence | Test file headers and the PR body say "engineering evidence only"; the plan table marks every phone-only clause |
| Probe values mistaken for product values | One `ProbeProfile` named as probe values; product mixes stay under D7 |
| Desktop JVM hides allocations that Android makes | Escape analysis off in tests; allocations measured again in the early device check |

## Decision Rationale (WHY)

### Why a JVM-only core first?

**Context:** M0 needs one engine shared by two candidates, and no code exists yet.
**Decision:** Build the sound core as a plain Kotlin/JVM module on the Expo pairing's Kotlin version, with offline tests, then reach the Owner's phone in the next change.
**Alternatives:** Start with the Android engine (needs the Android SDK and a device to test, and a larger first review); the toolchain scaffold alone (proves nothing); Kotlin 2.5.0 (the Expo SDK 58 build loads Kotlin 2.2.10, and forward metadata reading is not guaranteed).
**Trade-offs:** The core is tested only offline. The pinned Kotlin is older than the newest stable.
