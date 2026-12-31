# Codebase Analysis: probe-trial-reader-muting

Generated: 2026-12-31
Scope: correct the M0 trial guide and its reader before the first phone run (Galaxy S21 Ultra, Android 15): Hardening below SDK 37 reads the traces Android 15 and 16 leave and never reads "n/a"; the system audio dump is filtered as it is read; `adb -d` becomes `adb -s` with a serial read at run time; no agent changes a phone setting; a short first phone run; the reviewer's leftovers.

`OLD/` below is `.dev/changes/probe-audio-service/`. An AOSP citation `<tag> <file>:<line>` stands for `https://android.googlesource.com/platform/frameworks/base/+/refs/tags/<tag>/<path of file>`, with these paths: `AudioService.java`, `PlaybackActivityMonitor.java`, `HardeningEnforcer.java` and `FadeOutManager.java` under `services/core/java/com/android/server/audio/`; `EventLogger.java` under `services/core/java/com/android/server/utils/`; `AudioPlaybackConfiguration.java` under `media/java/android/media/`. The tags read are `android-15.0.0_r36` (the last Android 15 tag), `android-16.0.0_r4` (the last Android 16 tag) and `android-17.0.0_r2`, the tag of the existing rules (`ran: git ls-remote --tags https://android.googlesource.com/platform/frameworks/base`).

## Code Facts

### The reader today
- [Direct] Below SDK 37 Hardening returns Pass with the value "n/a (SDK n)" without reading any dump — `OLD/trial_read.py:646-647`
- [Direct] A RUN Pass needs every row Pass, so "n/a" lets a muted run on SDK 35 read `RUN: Pass` — `OLD/trial_read.py:719-725`, `OLD/trial.md:373`, `OLD/trial.md:382`
- [Direct] The oracle confirmed it: "with SDK 36, a dump that shows the probe muted still reads `RUN: Pass`", and asked that the 60-minute trial not run below Android 17 until a separate change is in — local archive `.team/critiques/pr5-804c68e-oracle-merge.md` (git-ignored), section "Known limit below Android 17"
- [Direct] The reader recognises one dump form: the two headings `## Hardening enforcement` and `# Native state caching` (from Android 17), `players:`, `### Playback activity` and `banned uids:`, each once — `OLD/trial_read.py:50`, `OLD/trial_read.py:55-56`, `OLD/trial_read.py:192-200`, `OLD/trial_read.py:222-225`
- [Direct] The dump time comes only from a `Current time:` line — `OLD/trial_read.py:77`, `OLD/trial_read.py:241-247`, `OLD/trial_read.py:373-374`
- [Direct] The mute traces judged today: a new hardening line that reports a step taken; the run player's `mutedState` other than `none`; `event:muted updated source:` other than `none`; `call: muting piid:`; `banning uid:`; `not starting piid:<n>, is banned`; the run's uid in `banned uids:` — `OLD/trial_read.py:59-69`, `OLD/trial_read.py:310-351`
- [Direct] The hardening log is taken as full at 50 lines — `OLD/trial_read.py:57`, `OLD/trial_read.py:362-363`
- [Direct] An unknown line of the run in the playback activity log reads Can't check yet only when it mentions a mute or a ban — `OLD/trial_read.py:348-349`
- [Direct] The reader calls adb with `-d` for the phone and `-e` for the emulator — `OLD/trial_read.py:806-807`, `OLD/trial_read.py:815`
- [Direct] `read_dump` reads a whole raw dump file; the trial saves raw dumps and deletes them after reading — `OLD/trial_read.py:847-855`, `OLD/trial.md:184`, `OLD/trial.md:271`, `OLD/trial.md:313-317`
- [Direct] An `events_dropped` value in a sample that is missing or not an int counts as no drop — `OLD/trial_read.py:480`
- [Direct] With no `track` record before W0, Hardening returns Can't check yet — `OLD/trial_read.py:665-667`
- [Direct] The device record without `t` is taken as time 0; this is commit dcf83b6, "fix(probe): read the device record without a time", which contract rev 4 did not list — `OLD/trial_read.py:125-128`, `ran: git show --stat dcf83b6`, local archive `.team/critiques/pr5-804c68e-oracle-merge.md` ("One change the list does not name")
- [Direct] The cases load the reader from their own folder and print `TRIAL READER CASES OK <n>` when all pass; `wasSuccessful()` is true with skipped cases too — `OLD/trial_read_test.py:20-23`, `OLD/trial_read_test.py` last 6 lines
- [Direct] 162 cases pass today — `ran: python3 -I .dev/changes/probe-audio-service/trial_read_test.py`

### The trial guide today
- [Direct] Every phone command uses `adb -d` — `searched: grep -c 'adb -d' in OLD/trial.md` (sections 3.1 to 3.10)
- [Direct] Agents change phone settings: airplane mode, Wi-Fi, Bluetooth, Do Not Disturb, media volume and the logcat buffer sizes, and restore them — `OLD/trial.md:197-204`, `OLD/trial.md:290-300`
- [Direct] Section 3.1b is a short tool check that judges nothing — `OLD/trial.md:117-149`
- [Direct] The sentence "Ducking, unducking and fades lower the volume without muting" is loose; Android's default fade-out ends at volume 0 and can be logged as `volumeShaper` — `OLD/trial.md:371`, local archive review `reviewer-pr5/pr5-804c68e-review/report.md`, non-blocking point 2
- [Direct] The reviewer's three behaviours without a case (no `track` before W0, a second `banned uids:` heading, the two headings in the wrong order) and the unreadable `events_dropped` — same review, non-blocking points 1 and 3
- [Direct] The oracle found the volume step not rehearsed: `cmd media_session volume --set` did nothing on the AVD — `OLD/trial.md:422`, local archive `.team/critiques/pr5-804c68e-oracle-merge.md` ("Gaps in the evaluation")
- [Direct] Links to `trial.md` from the old change folder: `OLD/proposal.md`, `OLD/blueprint.md`, `OLD/tasks.md`, `OLD/design.md`, `OLD/specs/probe-audio/spec.md`, `OLD/criteria.json` — `searched: grep -rln 'trial_read|probe-audio-service/trial' in the repository`
- [Direct] `.dev/specs/` holds no spec yet; `OLD` is not archived — `ran: ls .dev/specs`

### What Android 15 and 16 print in `dumpsys audio`
- [Direct] Android 15 and 16 print no `Current time:` line; Android 17 does — `searched: grep 'Current time' in the 15 and 16 files`, `android-17.0.0_r2 AudioService.java:15006`
- [Direct] Their only clock in the dump is `PlaybackActivityMonitor dump time:` with a locale time and no date — `android-15.0.0_r36 PlaybackActivityMonitor.java:674-675`, `android-16.0.0_r4 PlaybackActivityMonitor.java:673-674`
- [Direct] Their event log headings read `Events log: <title>` — `android-15.0.0_r36 EventLogger.java:41`, `android-16.0.0_r4 EventLogger.java:41`
- [Direct] The playback activity log is `Events log: playback activity as reported through PlayerBase`, 100 events; in 17 it is `### Playback activity` — `android-15.0.0_r36 PlaybackActivityMonitor.java:1575-1576`, `android-16.0.0_r4 PlaybackActivityMonitor.java:1565-1566`, `android-17.0.0_r2 PlaybackActivityMonitor.java:1582`
- [Direct] The hardening log is `Events log: Hardening enforcement`, printed first after the flags, then `Audio routes:`, then the playback monitor, and `Absolute volume devices with their volume driving streams:` near the end — `android-15.0.0_r36 AudioService.java:12776`, `:12782`, `:12840`, `:12873`; `android-16.0.0_r4 AudioService.java:13454`, `:13460`, `:13518`, `:13553`
- [Direct] Android 15 keeps 20 hardening lines, and its only line form is `Focus request DENIED for uid:<uid> clientId:<id> req:<n> procState:<n>`; no `AudioHardening` text exists in 15 — `android-15.0.0_r36 HardeningEnforcer.java:48`, `:57-58`, `:193-196`, `searched: grep -c AudioHardening in the android-15.0.0_r36 files` (0 in each)
- [Direct] Android 16 keeps 50 hardening lines and prints `AudioHardening background playback [would be ]muted for <package> (<uid>), level: partial|full`, and the volume and focus forms of 17 — `android-16.0.0_r4 AudioService.java:13338`, `:13377-13378`, `:952-958`, `HardeningEnforcer.java:175-181`, `:227-243`
- [Direct] The player line, with `u/pid:<uid>/<pid>` and `mutedState:` followed by `none` or the words `master streamVolume streamMute opPlayAudio clientVolume volumeShaper portVolume opControlAudio`, is the same text in 15, 16 and 17 — `android-15.0.0_r36 AudioPlaybackConfiguration.java:900-944`, `ran: diff of that range with android-17.0.0_r2` (no difference), `android-16.0.0_r4 AudioPlaybackConfiguration.java:919`
- [Direct] The mute event `player piid:<n> event:muted updated source:<words>` is the same in 15 and 17 — `android-15.0.0_r36 PlaybackActivityMonitor.java:1337-1372`, `ran: diff with android-17.0.0_r2 PlaybackActivityMonitor.java:1345-1428` (no difference), `android-16.0.0_r4 PlaybackActivityMonitor.java:1327`
- [Direct] `new player piid:<n> uid/pid:<uid>/<pid> package:<package> …`, `call: muting piid:<n> uid:<uid>`, `not starting piid:<n>, is banned` and the `banned uids:` list exist in 15 and 16; `banning uid:` is logged only in debug builds — `android-15.0.0_r36 PlaybackActivityMonitor.java:1445-1446`, `:920`, `:401`, `:708-711`, `:195-206`; `android-16.0.0_r4 PlaybackActivityMonitor.java:910`, `:392`, `:707-710`
- [Direct] Two lists of the playback monitor show a silenced player: `muted player piids due to call/ring:` and `faded out players piids:` (entries `uid:<uid> piids:piid: <n> Volume shaper: …`); the reader reads neither today — `android-15.0.0_r36 PlaybackActivityMonitor.java:699-705`, `FadeOutManager.java:320-323`, `android-16.0.0_r4 PlaybackActivityMonitor.java:698-704`, `searched: grep 'call/ring|faded out' in OLD/trial_read.py` (none)
- [Direct] `dumpsys audio` prints no app-op mode; a `PLAY_AUDIO` app-op mute shows as `mutedState:opPlayAudio` and `source:opPlayAudio` — `android-15.0.0_r36 AudioPlaybackConfiguration.java:288`, `:925-927`; local archive `dumpsys-qn-probe-37/README.md` (d3 of qn-probe-37)
- [Direct] The probe requests no audio focus, so no focus refusal can name it — `OLD/proposal.md:65` (Q6)
- [Inferred] On a stock Android 15 there is no background-playback hardening: given that 15 has no `AudioHardening` text and its enforcer only refuses focus and volume calls, a mute of the probe on 15 can only come from the general paths (volume, master mute, app-ops, a ban, a call or a fade), all of which leave the traces above
- [Unknown] Does the Galaxy S21 Ultra on Android 15 (One UI) print the AOSP forms above, or its own? — `searched: no dump of an Android 15 or a Samsung device exists in the repository or the local archive`
- [Unknown] Does Samsung silence a locked app in a way that leaves none of these traces (for example a vendor policy in the audio HAL)? — `searched: none of the AOSP files above; no Samsung source is public for this`

## Execution Flow
1. **Entry**: `trial.md` 3.3 and 3.9 run `adb -d shell dumpsys audio > file`; the raw dump lands on disk
2. **Step**: `trial_read.py:main` `read` → `read_dump` → `evaluate` → `hardening_row`
3. **Step**: `hardening_row` returns "n/a" Pass below SDK 37 (`trial_read.py:646-647`); at 37 or above `DumpPair` parses both dumps (`Dump`, `trial_read.py:162-261`) and judges the traces
4. **Step**: `sample` (`take_sample`, `trial_read.py:810-824`) calls `adb -d` or `adb -e`
5. **Step**: `inspect` (`trial_read.py:732-785`) reports readability through the same `DumpPair`

## Affected Files
| File | Why |
|------|-----|
| `OLD/trial.md` → `probe/trial/trial.md` | moved; every phone step rewritten; settings table; first phone run; statements of items 5 and 6 |
| `OLD/trial_read.py` → `probe/trial/trial_read.py` | moved; form B (15 and 16); no "n/a"; `dump` and `usb-serial` subcommands; serial for `sample`; `events_dropped` fix; two new silenced-player lists |
| `OLD/trial_read_test.py` → `probe/trial/trial_read_test.py` | moved; new cases; the runner refuses skipped cases and reports named cases |
| `OLD/proposal.md`, `blueprint.md`, `tasks.md`, `design.md`, `specs/probe-audio/spec.md` | links to `trial.md` point to the new place |
| `.dev/project.md` | `probe/trial/` in Key Directories and the reader-cases command in Build Commands |

## Conventions to Follow
- Standard library only; run as `python3 -I` — `OLD/trial_read.py:1`
- A reason never quotes a dump line; it gives the file, the section, the line number and the kind of problem; control characters print as `?` — `OLD/trial_read.py:81-88`
- A form the reader does not know is never Pass; a readable mute fails first — `OLD/trial.md:326`, `OLD/trial.md:356`
- Each rule change in `trial.md` is dated and names the review that caused it — `OLD/trial.md:324-327`
- Cases hold their fixtures; the real dumps are reduced to the probe's own lines — `OLD/trial_read_test.py:116-121`

## Tests Covering the Flow
- `OLD/trial_read_test.py`: 162 cases: rows, coverage, emulator guard, Hardening on synthetic and real Android 17 dumps, no quoted text, odd values, `inspect`, `sample` parsing
