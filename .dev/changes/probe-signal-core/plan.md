# M0 audio probe plan

Draft, revised 2026-12-30 after critique. Owner approval of M0: 2026-12-30 (D8 in [context](../../../docs/context.md)). This plan proposes; it chooses no stack and favours no candidate.

**Question.** Can listening safely follow a running clock on Android through lock, focus loss and route loss? The same Kotlin engine runs under a minimal native Activity and an Expo shell ([delivery](../../../docs/delivery.md), M0). The Owner chooses the stack after the result.

**Evidence rule.** (a) unit or offline render tests on a Mac, (b) a dedicated probe emulator (AVD), (c) a physical phone, with a recording path where output matters. A clause that needs (c) is never met by (a) or (b); those find bugs early and prove nothing about QN-01, QN-02 or an M0 threshold.

**Device facts.** The Owner has one Android phone; model, Android version, headphones and recorder are unknown. Measurements run over USB with adb, without Appium. **First step, before change 2:** ask the Owner for the phone model, Android version, and whether wired or Bluetooth headphones and a recorder exist. The answer costs nothing and decides which rows can ever be filled.

## 1. Fairness rules

1. **One engine artifact.** The engine is built once as an AAR into a repository-local Maven directory under `probe/build/` (not committed). Both shells consume it by coordinate. The trial sheet records its SHA-256.
2. **One toolchain.** All Kotlin code uses JDK 17, Gradle 9.4.1, AGP 9.2.1 and Kotlin 2.2.10, the versions an Expo SDK 58 build loads. This holds the native app to Expo's versions; the report says so.
3. **Same platform settings.** Same compile, target and minimum SDK, ABIs, permissions and service declaration; service, session, focus and route handling come from the AAR's manifest.
4. **Same build type.** Release, `debuggable=false`, R8 on, same consumer rules, signed with the local debug key, never distributed. Expo builds locally (`npx expo prebuild` and Gradle); no EAS.
5. **Same probe screen.** Same controls, layout and VI/EN strings, no animation.
6. **Command paths.** On visible-screen cells, adb commands go through each shell's UI intent path, so the bridge is measured. Lock-time and recovery commands go straight to the engine in both apps, because [architecture](../../../ARCHITECTURE.md) gives lock-time control to the native owner and JavaScript may be paused or absent then.
7. **Same remounts.** 50 UI subtree remounts (Compose content swap, React key change) and, separately, 50 Activity recreations, driven by the same adb command in both apps.
8. **Same conditions.** Same phone, route, brightness, starting charge (80 ± 2 %), ambient temperature, airplane mode (Bluetooth on only for Bluetooth cells), Do Not Disturb on. A B B A order. Idle baselines matched per device and route.
9. **Freeze before measuring.** Both shells are complete and their APK digests recorded before the first trial. A fix goes into the engine, both shells are rebuilt and affected cells rerun for both. The early device check (section 2) is outside the comparison; its numbers are never reported for either candidate.
10. **Same thresholds.** "Prefer Compose fallback if only Expo fails" and "if neither passes, revise audio handling" are reading rules, not scoring advantages.

## 2. Changes, in order

One change = one branch = one contract = one PR: eight PRs. This plan has no PR of its own; it travels with change 1 on `feat/probe-signal-core` under change 1's title. Every pair passes `node .github/pr-naming/standard.cjs check`.

| # | Branch | PR title | Contract in one line | Checked where |
|---|---|---|---|---|
| 1 | `feat/probe-signal-core` | `feat(probe): add the signal core with offline render checks` | This plan and the JVM core: generated signals, five-slot mixer, retirement, mute, ceiling, level analysis ([proposal](proposal.md)) | (a), review |
| 2 | `feat/probe-audio-service` | `feat(probe): play the core through a media service in a native activity` | AAR with `AudioTrack` render thread, lock-free command hand-off and its two-thread test, Media3 `MediaSessionService`, instruments, event log and private export; bare platform Activity with plain Views: Play, Stop and one fixed preset | (a), (b) smoke |
| — | Early device check | No PR | On the Owner's phone, no spending: 60 minutes locked and unplugged on speaker; underruns, process survival, clock against the Mac, allocations. A throwaway build proving an Expo SDK 58 module consumes the AAR. Engineering evidence, outside the comparison; noted in the change 3 PR | (c), not a trial |
| 2b | `feat/probe-mix-controls` | `feat(probe): add the Compose probe screen with mix controls` | Compose probe screen (plan L5) in place of the Views screen: five level sliders, stand-in switch and mute, on screen and over adb, through the existing command ring; VI and EN strings. May run beside changes 3 and 4; merges before change 5, whose screen must match it (rule 5) | (a), (b) smoke |
| 3 | `docs/m0-threshold-freeze` | `docs(delivery): freeze the M0 thresholds and trial protocol` | Owner-review edit of [delivery](../../../docs/delivery.md): numbers, exposure limits, matrix, equipment, Owner decisions in section 8 | Owner review |
| 4 | `feat/probe-session-policy` | `feat(probe): add the session policy with focus, route and recovery` | JVM policy (clock, pause, checkpoint, boot rule, duck, transient and permanent loss, hold, retry) plus Android adapters, checkpoint store, exit reasons, focus-competitor test app | (a), (b) smoke |
| 5 | `feat/probe-expo-shell` | `feat(probe): add the Expo shell over the shared engine` | Expo SDK 58 app, one local Expo module over the same AAR, same screen and remount driver, Node and lockfile pinned | (b) smoke |
| 6 | `feat/probe-trial-kit` | `feat(probe): add capture analysis and the adb trial kit` | adb scripts for setup, commands, collection and restore; trial sheet. Gap finder and capture analysis only if a recorder will exist, tested on noise-filled gaps, bed-only gaps and skips without silence | (a) |
| 7 | `docs/m0-trial-report` | `docs(m0): report the M0 trial results` | Aggregated results per clause; no raw captures | Owner review |

**Stop rule.** If the early device check fails (underruns, service killed, clock error), fix the engine or report failure before building the Expo shell.

## 3. Versions to pin

Checked 2026-12-30 against the linked pages and published artifacts.

| Item | Pin | Evidence | Unverified |
|---|---|---|---|
| JDK | 17 (Temurin, patch recorded) | [AGP 9.2](https://developer.android.com/build/releases/agp-9-2-0-release-notes) minimum and default 17; RN recommends 17 | Exact 17.0.x patch |
| Gradle | 9.4.1, SHA-256 `2ab2958f…7ec6cb` | Expo SDK 58 [template wrapper](https://raw.githubusercontent.com/expo/expo/sdk-58/templates/expo-template-bare-minimum/android/gradle/wrapper/gradle-wrapper.properties); AGP 9.2 minimum and default; [checksum](https://services.gradle.org/distributions/gradle-9.4.1-bin.zip.sha256) | — |
| AGP | 9.2.1 | RN 0.88.0 [Gradle plugin catalog](https://raw.githubusercontent.com/facebook/react-native/v0.88.0/packages/gradle-plugin/gradle/libs.versions.toml) supplies it to Expo apps | — |
| Kotlin | 2.2.10 | AGP 9.2 minimum and default KGP; [AGP 9.2.1 POM](https://dl.google.com/android/maven2/com/android/tools/build/gradle/9.2.1/gradle-9.2.1.pom) brings it; Expo [KSP lookup](https://raw.githubusercontent.com/expo/expo/sdk-58/packages/expo-modules-autolinking/android/expo-gradle-plugin/expo-autolinking-plugin/src/main/kotlin/expo/modules/plugin/KSPLookup.kt) accepts it | The Kotlin a real Expo build resolves (inferred 2.2.10; confirmed in the early check). [Kotlin's table](https://kotlinlang.org/docs/gradle-configure-project.html) lists 2.2.x up to Gradle 8.14, so Gradle warnings are possible |
| compileSdk | 37 | Android 17 stable since 2026-06-16 ([announcement](https://developer.android.com/blog/posts/android-17-is-here)); `platforms;android-37.0` in the stable [SDK channel](https://dl.google.com/android/repository/repository2-3.xml); AGP 9.2 maximum 37.0 | — |
| targetSdk | 36, both | [Expo versions](https://docs.expo.dev/versions/latest/); [Play](https://developer.android.com/google/play/requirements/target-sdk) requires 36 since 2026-08-31 | **No target-37 build is tested.** The `enable` and `throw` hardening modes apply the target-37 while-in-use rule to any app ([bg audio](https://developer.android.com/about/versions/17/changes/bg-audio)) |
| minSdk | 24 | Shared floor of RN 0.88.0 and Expo modules | — |
| Build tools | 37.0.0 | RN 0.88.0 catalog; stable channel | — |
| Media3 | 1.11.2 | [Releases](https://developer.android.com/jetpack/androidx/releases/media3); [POM](https://dl.google.com/android/maven2/androidx/media3/media3-session/1.11.2/media3-session-1.11.2.pom) needs kotlin-stdlib 2.2.10; AAR: minSdk 23, minCompileSdk 36 | — |
| Compose | BOM chosen in change 2b | — | Not checked yet |
| Expo SDK | 58.0.0 | [Changelog](https://expo.dev/changelog/sdk-58) (2026-10-15); SDK 59 is beta | — |
| React Native | 0.88.x, patch from the lockfile | Expo SDK 58 pairing | Exact patch |
| New Architecture, Hermes | Template defaults (on) | [Template properties](https://raw.githubusercontent.com/expo/expo/sdk-58/templates/expo-template-bare-minimum/android/gradle.properties) | — |
| Node | 24.24.0 LTS, npm lockfile | Expo SDK 58 supports 22.13+, 24.3+ or 26+ ([changelog](https://expo.dev/changelog/sdk-58)) | — |
| CI action | `gradle/actions/wrapper-validation@e8fca55a592a1b6a1217db26eec54c8faaf5aceb` | v6.5.0, 2026-12-11 | — |

## 4. Older test phone

**Recommend API 30 (Android 11) as its floor; the probe keeps `minSdk 24`** so it installs on the Owner's phone whatever its version.

- API 30 adds `ApplicationExitInfo` ([reference](https://developer.android.com/reference/android/app/ApplicationExitInfo)), so the restarted probe records why the previous process ended. Below 30 the cause is only inferred.
- It sits before the API 31 rule against background foreground-service starts ([restrictions](https://developer.android.com/develop/background-work/services/fgs/restrictions-bg-start)) and the API 34 service-type rule; with an Android 17 phone the pair spans both regimes and the hardening.
- It is above both candidates' floor of 24.

The product floor is an Owner decision (O2). Device share by API level was not checked.

## 5. Measurement table

"1 phone" means the Owner's phone of unknown version with a Mac and USB. Missing equipment: **A17** Android 17 phone, **2nd** second (minimum-target OEM) phone, **W** wired headphones or adapter, **BT** Bluetooth headphones, **BTR** Bluetooth receiver with line output, **R** recorder with line input, **M** calibrated microphone in an enclosure, **TH** room thermometer. "Partial" means logs show it but the clause needs output evidence. Every result covers one device profile; the matrix needs both device classes.

| ID | Clause | How measured | (a) | (b) | (c) | 1 phone | Also needs |
|---|---|---|---|---|---|---|---|
| M0-C1 | Output noise floor | 60 s capture per route, probe muted then off | code | — | yes | no | R; W, BT+BTR |
| M0-C2 | Timestamp uncertainty | Chirps every 5 min vs logged frames; adb round trip | code | — | yes | partial | R |
| M0-C3 | Release-like, no debugger | `dumpsys package` flags; APK and AAR digests | config | — | yes | yes | — |
| M0-T01 | Zero new underruns | `getUnderrunCount()` delta every 1 s | logic | — | yes | speaker only | W, BT |
| M0-T02 | No unintended gap > 20 ms | Capture through gap finder, intended silences masked from the log | code | — | yes | no | R, W; BT+BTR |
| M0-T03 | Muted output at noise floor | Capture during muted lock vs C1 | digital zero | — | yes | no | R |
| M0-T04 | Clock error ≤ 1 s after 60 min incl. recovery | Probe elapsed vs Mac clock over adb at start and end; round trip < 100 ms | math | — | yes | yes | — |
| M0-T05 | 50 subtree remounts: no duplicate events, no orphan buses | Listener count, duplicate intent IDs, bus generations | bus count | rehearsal | yes | yes | — |
| M0-U3 | 50 Activity recreations: same | Same counters | — | rehearsal | yes | yes | — |
| M0-T22 | Same workload with and without remounts | Paired runs, T01, T09 and stalls compared | — | — | yes | yes | — |
| M0-U1 | Command latency, each candidate | Received by shell, applied by engine, new state drawn; median and 95th percentile | — | — | yes | yes | — |
| M0-U2 | UI stalls | Main thread: Choreographer frames over 2× vsync, `dumpsys gfxinfo`. Expo: JavaScript timer drift too | — | — | yes | yes | — |
| M0-T07 | Drain ≤ 2 pp/h vs matched idle | Charge counter and level every 60 s, unplugged | — | — | yes | speaker only | W, BT |
| M0-T08 | Temperature rise ≤ 3 °C above idle rise | `EXTRA_TEMPERATURE`, checked against `dumpsys battery` | — | — | yes | speaker only | W, BT, TH |
| M0-T09 | Render thread CPU ≤ 5 % of one core | Render thread CPU time over wall time | — | — | yes | yes | — |
| M0-T10 | Keep-awake repeat, if requested | T07–T09 with screen on, fixed brightness | — | — | yes | yes | — |
| M0-T11 | Total drain recorded | As T07 | — | — | yes | yes | — |
| M0-T21 | Memory recorded | PSS every 60 s, `dumpsys meminfo` | — | — | yes | yes | — |
| M0-T20 | Time to silence | Gate time from the log; audible end from capture | — | — | yes | partial | R |
| M0-T12 | Spill ≤ 100 ms from disconnection | Headphone line and speaker mic on two synchronized channels. Bluetooth: disconnection instant from the system disconnect event, with its added uncertainty reported | code | — | yes | no | R, M, W; BT+BTR |
| M0-T13 | Spill peak ≥ 12 dB below speaker reference | Same capture plus same-volume speaker reference | code | — | yes | no | R, M, W; BT+BTR |
| M0-T14 | Callback delay recorded | Disconnection instant to callback and gate | — | — | yes | partial | R, W; BT+BTR |
| M0-T23 | 15-minute hold: silent, clock continues, no automatic restart | Hold after permanent focus loss for 15 min; log, Mac clock, capture | rules | rehearsal | yes | partial | R |
| M0-T17 | Expired-service retry through visible UI | After T23, Retry by `adb shell input tap` at `uiautomator dump` bounds | rules | rehearsal | yes | partial | R |
| M0-T16 | Hardening, default, `enable` and `throw`: zero AudioHardening violations, output verified, setting restored | `logcat -d`, `dumpsys audio`, capture | — | API 37 AVD rehearsal | yes | only on Android 17 | A17, R |
| M0-T24 | Stop on exposure above limits | Proposed: stop at battery 45 °C, or above 80 dB(A) at the listening position where M exists; Owner freezes in change 3 | — | — | yes | partial | M |
| M0-T15 | Missing resolution leaves a check inconclusive | Reading rule | — | — | — | yes | — |
| M0-T06 | Compose fallback if only Expo fails; revise audio if neither passes | Reading rules | — | — | — | yes | — |
| M0-T18 | Identical load | Section 1 checklist per run | — | — | yes | yes | — |
| M0-T19 | Android 17 and minimum-target OEM phone | Device rows | — | — | yes | no | A17, 2nd |
| QN-01.a | Five-layer porch probe on Android | Log shows five active slots | — | rehearsal | yes | yes | — |
| QN-01.b | Sweeping each slot: output shows it responding | Goertzel per slot frequency on capture, aligned by chirps | analogue | — | yes | no | R |
| QN-01.c | Café switch while interacting: incoming sound | Café tones rise in capture | analogue | — | yes | no | R |
| QN-01.d | Outgoing retirement | Porch tones within 3 dB of a café-only baseline; bus released in log | analogue | — | yes | partial | R |
| QN-01.e | No second old bus after the declared interval | Bus count in log; porch tones as in .d | analogue | log | yes | partial | R |
| QN-01.f | Underruns recorded | As T01 | — | — | yes | yes | — |
| QN-01.g | UI stalls recorded | As U2 | — | — | yes | yes | — |
| QN-02.a | Matrix: 60-min wired and Bluetooth locks, muted lock, 15-min hold | Section 7 | — | — | yes | no | A17, 2nd, W, BT, BTR, R |
| QN-02.b | Focus loss | Focus-competitor app by adb, foreground and locked | rules | rehearsal | yes | partial | R |
| QN-02.c | Route removal | Wired unplug; Bluetooth disconnect at the headphones | rules | — | yes | no | W, BT, BTR, R |
| QN-02.d | Output compared with lifecycle timestamps | Capture aligned to log | code | — | yes | no | R |
| QN-02.e | Bed continues while authorized | Bed band continuous outside intended silences | analogue | — | yes | partial | R |
| QN-02.f | M0 thresholds met | Rows above | — | — | yes | no | as rows |
| QN-02.g | Interruption rules | Log of callbacks and reactions, plus capture | rules | rehearsal | yes | partial | R; W, BT |
| QN-02.h | Time advances after silent recovery | Muted lock, self-kill at 30 min, reopen by `am start`; Mac clock; no playback before a visible action | math | rehearsal | yes | yes | — |

QN-14 headset, lock-screen and call cases stay with M3; M0 claims none of them.

**One phone covers**: M0-C3, T01 and T07 to T08 on speaker only, T04, T05, U3, T22, U1, U2, T09, T10, T11, T21, T18, QN-01.a, .f, .g and QN-02.h, plus the log half of T17, T20, T23, QN-01.d, .e, QN-02.b and .g. T16 only on Android 17. Each result covers that one device profile. The M0 exit cannot be MET with one phone; the report lists the rest as "Can't check yet" with the missing equipment named.

## 6. Instruments

All instruments live in the engine AAR, so both apps carry them; the shells add only their command and stall timestamps. Times are `elapsedRealtimeNanos` offsets from run start; no time of day is stored. The render thread writes fixed-size records into a preallocated ring buffer; a logger thread drains it to an app-private file every second and on lifecycle events.

- **Audio:** underrun count and delta (1 s), short writes, `getTimestamp` frame position and latency (5 s), render thread CPU and worst block time, digital master and slot peaks and RMS (1 s), bus count and generations, chirp frames.
- **Events:** focus request results and changes, route device type added or removed, noisy intent, callback-to-gate time, lifecycle (UI mount, remount and recreation counters, service and foreground state, screen, keyguard), previous exit reason on start (API 30+), boot count, every command with its intent ID and three timestamps.
- **Device:** charge counter, level and temperature (60 s), PSS (60 s), frame stalls and, in Expo, JavaScript timer drift while the screen is on.
- **Host, over USB before and after:** `dumpsys package`, `batterystats`, `gfxinfo`, `meminfo`, `audio`, `logcat -d` (buffer enlarged first). USB is attached only at start and end of battery runs.

**Export without personal data.** A versioned allowlist schema; the serializer refuses other fields (tested in change 2). Device fields: manufacturer, model, Android release, SDK level, build ID, security patch. Never: serial, Android ID, accounts, IMEI, network or Bluetooth names or addresses, location, IP, packages, paths, time of day. Route events keep the device type only; `getProductName()` and `getAddress()` are never read. Run IDs are random. A test fails any export containing MAC-address, email, phone-number or path patterns. Export leaves the phone through a content provider readable only with `android.permission.DUMP` (`adb shell content read`), which works when the service is stopped; the document picker is the fallback. Captures can pick up speech: record in an empty room or enclosure, trim to trial windows, keep captures and raw exports outside the repository, and report only derived numbers.

## 7. Trial schedule and cost

Per phone and candidate: wired and Bluetooth 60-minute locked audible runs, muted 60-minute lock with self-kill at 30 min, 15-minute hold, focus set (about 20 min), route set (about 20 min), remount and recreation sets (about 15 min), and on Android 17 the hardening set in default, `enable` and `throw` (about 45 min). Matched idle runs per route. Two repetitions, A B B A.

| Matrix | Device time per phone | Lab days per phone, with recharging |
|---|---|---|
| Full, both candidates (default) | about 26 h | 5 to 7 |
| Reduced: full on native; on Expo one 60-min audible lock, muted lock with recovery, remounts, stalls, memory and drain; the rest on Expo only if one of those differs | about 20 h | 4 to 5 |

The reduced matrix changes "identical load" in delivery, so it is a question for the Owner in change 3; the full matrix stays the default.

Stop on exposure above the frozen limits. At the end restore the hardening setting, Do Not Disturb and airplane mode, and uninstall the probe apps.

## 8. Decisions

**Owner, open.** None blocks changes 1 or 2.

| # | Decision | Recommended default | Needed before |
|---|---|---|---|
| O1 | Thresholds, including the retirement interval (2 000 ms probe value) and exposure limits | Delivery's proposed numbers; limits as in M0-T24 | Change 3 |
| O2 | Product minimum Android version | API 30 for the older phone | Second phone |
| O3 | Equipment and spending | Use what exists; buying needs a separate spending decision; rows without equipment stay "Can't check yet" | Change 6 |
| O4 | Using the Owner's personal phone | Probe apps only, DND, airplane mode, no personal data read, uninstall and restore at the end | Early device check |
| O5 | Full or reduced matrix | Full | Change 3 |
| O6 | Repetitions (the phone is out of use for days) | Two per cell, A B B A | Change 3 |
| O7 | Phone model, Android version, headphones, recorder | — (ask first) | Change 2 |
| O8 | Stack | After M0 | Change 7 |

**Lead, settled** (as corrected by the critique).

| # | Decision | Setting |
|---|---|---|
| L1 | Engine sharing | One AAR by coordinate |
| L2 | Toolchain | JDK 17, Gradle 9.4.1, AGP 9.2.1, Kotlin 2.2.10 (documented by AGP 9.2) |
| L3 | targetSdk | 36 for both; hardening `enable` cell added; no target-37 build tested |
| L4 | Probe minSdk | 24 |
| L5 | Native UI toolkit | Compose |
| L6 | Probe strings | VI and EN, identical |
| L7 | adb control | DUMP-protected receiver; UI path only on visible-screen cells; lock-time and recovery commands straight to the engine; `input tap` for visible actions; no Appium |
| L8 | Export | DUMP-protected content provider; document picker fallback |
| L9 | 15-minute hold | Hold after permanent focus loss, past Media3's 10-minute foreground limit, then Retry from visible UI |
| L10 | Process removal | Probe self-kill at 30 min; exit reason on restart |
| L11 | Independent clock | Mac clock over adb, round trip < 100 ms |
| L12 | Battery metric | Charge counter, then level; inconclusive if neither resolves 1 pp over the run |
| L13 | Hardening restore | Record with `dumpsys audio` first, restore after; if not readable back, reboot and record the limit |
| L14 | Node | 24.24.0 (26 is also supported) |
| L15 | Application IDs | Two temporary internal IDs, never published |
| L16 | Order | Early device check before the threshold freeze |
| L17 | Probe signal values | [blueprint](blueprint.md), "Declared probe values" |
| L18 | Proposal Q1 to Q5 | Settled in [proposal](proposal.md) |
