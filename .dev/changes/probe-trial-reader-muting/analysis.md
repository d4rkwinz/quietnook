# Codebase Analysis: probe-trial-reader-muting

Generated: 2026-12-31. Revised 2026-12-31 after the oracle's and the tester's reviews of f92abbc, the lead's decisions on them, and one run on the API 35 AVD qn-probe-35.

Scope: correct the M0 trial guide and its reader before the first phone run (Galaxy S21 Ultra, Android 15):
- Hardening never reads "n/a"; at SDK 35 it reads the traces Android 15 leaves.
- The Android 15 system audio dump is filtered as it is read.
- The phone is reached by `adb -t` with a transport id, never `adb -d`.
- No agent changes a phone setting.
- A short first phone run.
- The reviewer's leftovers.

`OLD/` below is `.dev/changes/probe-audio-service/`. An AOSP citation `<tag> <file>:<line>` stands for `https://android.googlesource.com/platform/frameworks/base/+/refs/tags/<tag>/<path of file>`, with these paths: `AudioService.java`, `PlaybackActivityMonitor.java`, `HardeningEnforcer.java` and `FadeOutManager.java` under `services/core/java/com/android/server/audio/`; `EventLogger.java` under `services/core/java/com/android/server/utils/`; `AudioPlaybackConfiguration.java` under `media/java/android/media/`.

The tags read:
- `android-15.0.0_r1`, `r14`, `r20`, `r24` and `r36` (the last Android 15 tag);
- `android-16.0.0_r4`;
- `android-17.0.0_r2`, the tag of the existing rules.

(`ran: git ls-remote --tags https://android.googlesource.com/platform/frameworks/base`.) "qn-probe-35" facts come from the local, git-ignored capture `.orpus/reports/dumpsys-qn-probe-35/` of this worktree. That capture is Android 15, API 35, build `AE3A.240806.043`, 2026-12-31 09:26 to 09:36 +07, and its `README.md` holds the details.

## Code Facts

### The reader today
- [Direct] Below SDK 37 Hardening returns Pass with the value "n/a (SDK n)" without reading any dump — `OLD/trial_read.py:646-647`
- [Direct] A RUN Pass needs every row Pass, so "n/a" lets a muted run on SDK 35 read `RUN: Pass` — `OLD/trial_read.py:719-725`, `OLD/trial.md:373`, `OLD/trial.md:382`
- [Direct] On the real qn-probe-35 files, today's reader prints `Hardening: Pass  n/a (SDK 35)`, and `inspect` says both dumps "cannot read" (no `## Hardening enforcement`) — `ran: trial_read.py read` and `inspect` on the qn-probe-35 capture (`read.txt`, `inspect.txt`)
- [Direct] The oracle of PR 5 found the same at SDK 36 and asked that the 60-minute trial not run below Android 17 until a separate change is in — local archive `.team/critiques/pr5-804c68e-oracle-merge.md`, "Known limit below Android 17"
- [Direct] The reader recognises one dump form: the headings `## Hardening enforcement` and `# Native state caching`, `players:`, `### Playback activity` and `banned uids:`, each once — `OLD/trial_read.py:50`, `:55-56`, `:192-200`, `:222-225`
- [Direct] The dump time comes only from a `Current time:` line — `OLD/trial_read.py:77`, `:241-247`, `:373-374`
- [Direct] The mute traces judged today:
  - a new hardening line that reports a step taken;
  - the run player's `mutedState` other than `none`, read as Fail even for an unknown word;
  - `event:muted updated source:` other than `none`;
  - `call: muting piid:`;
  - `banning uid:`;
  - `not starting piid:<n>, is banned`;
  - the run's uid in `banned uids:`.

  — `OLD/trial_read.py:59-69`, `:310-351`, `:327-333`
- [Direct] An unknown hardening line that holds the package or the run's uid reads Can't check yet — `OLD/trial_read.py:313-315`
- [Direct] An unknown line of the run in the playback activity log reads Can't check yet only when it mentions a mute or a ban — `OLD/trial_read.py:348-349`
- [Direct] A section ends at a blank line or a line starting with `#`; the banned list ends at a line that ends in `:` or starts with `#` — `OLD/trial_read.py:202-209`, `:227-233`
- [Direct] The reader calls adb with `-d` for the phone and `-e` for the emulator, decodes strictly, and prints the exception text when `sample` fails — `OLD/trial_read.py:806-807`, `:815`, `:896-897`
- [Direct] `read_dump` reads a whole raw dump file; the trial saves raw dumps and deletes them after reading — `OLD/trial_read.py:847-855`, `OLD/trial.md:184`, `:271`, `:313-317`
- [Direct] An `events_dropped` value in a sample that is missing or not an int counts as no drop — `OLD/trial_read.py:480`
- [Direct] With no `track` record before W0, Hardening returns Can't check yet — `OLD/trial_read.py:665-667`
- [Direct] `inspect` prints the maker, the model and the run id on its export line — `OLD/trial_read.py:759-760`
- [Direct] The device record without `t` is taken as time 0. This is commit dcf83b6, which contract rev 4 did not list — `OLD/trial_read.py:125-128`, `ran: git show --stat dcf83b6`
- [Direct] Two existing cases assert the old rule:
  - `test_good_run_below_sdk_37_reads_na_without_dumpsys` expects Pass and "n/a" at SDK 36;
  - `test_sdk_28_survival_cannot_pass` leaves Hardening at Pass at SDK 28.

  — `OLD/trial_read_test.py:657-661`, `:1471-1474`
- [Direct] The cases load the reader from their own folder. The runner prints `TRIAL READER CASES OK <n>` when `wasSuccessful()`, which is also true with skipped cases, expected failures and unexpected successes — `OLD/trial_read_test.py:20-23` and its last 6 lines
- [Direct] 162 cases pass today — `ran: python3 -I .dev/changes/probe-audio-service/trial_read_test.py`

### The trial guide today
- [Direct] Every phone command uses `adb -d` — `searched: grep 'adb -d' in OLD/trial.md` (sections 3.1 to 3.10)
- [Direct] Agents change phone settings: airplane mode, Wi-Fi, Bluetooth, Do Not Disturb, media volume and the logcat buffer sizes (`logcat -b <buffer> -G`) — `OLD/trial.md:197-204`, `:290-300`
- [Direct] One phone command is in prose, not in a block — `OLD/trial.md:234`
- [Direct] The guide says the only typed inputs are the two listening answers — `OLD/trial.md:11`
- [Direct] Section 3.1b is a short tool check that judges nothing — `OLD/trial.md:117-149`
- [Direct] The sentence "Ducking, unducking and fades lower the volume without muting" is loose — `OLD/trial.md:371`, local archive review `reviewer-pr5/pr5-804c68e-review/report.md`, point 2
- [Direct] The reviewer's three behaviours without a case and the unreadable `events_dropped` — same review, points 1 and 3
- [Direct] `cmd media_session volume --set` did nothing on qn-probe-37, and nothing on qn-probe-35 either; the volume keys work — `OLD/trial.md:422`; qn-probe-35 `README.md`
- [Direct] `trial.md` holds a command path into the old folder and a link to `criteria.json` there — `OLD/trial.md:91`, `:102`
- [Direct] `.dev/specs/` holds no spec yet, and `OLD` is not archived — `ran: ls .dev/specs`

### What Android 15 prints in `dumpsys audio`
- [Direct] Android 15 has two forms. The early form is in `r1`, `r14` and `r24`; the late form is in `r20` and `r36`.
  - Early: the player line has `deviceId:<n>`, the app-op word is `appOps`, and `new player` has no `package:`.
  - Late: `deviceIds:[…]`, `opPlayAudio` (plus `portVolume`, `opControlAudio`), and `package:<name>`.

  — `android-15.0.0_r1 AudioPlaybackConfiguration.java:833`, `:853`, `PlaybackActivityMonitor.java:1353`, `:1408-1409`; `android-15.0.0_r24` the same at `:833`, `:853`, `:1365`, `:1420-1421`; `android-15.0.0_r36 AudioPlaybackConfiguration.java:906`, `:926`, `PlaybackActivityMonitor.java:1381`, `:1445-1446`
- [Direct] qn-probe-35 prints the early form: `deviceId:2`, `mutedState:appOps`, `source:appOps`, and `new player piid:103 uid/pid:10207/4302 type:…` with no `package:` — qn-probe-35 `d1b`, `d4`
- [Direct] The early mute words are `master streamVolume streamMute appOps clientVolume volumeShaper`; the event source words are the same with `masterMute` — `android-15.0.0_r1 AudioPlaybackConfiguration.java:840-861`, `PlaybackActivityMonitor.java:1340-1361`
- [Direct] No Android 15 tag prints `Current time:`; the only clock in the dump is `PlaybackActivityMonitor dump time:` with a locale time and no date (`9:35:26 AM` on qn-probe-35) — `searched: grep 'Current time' in the five 15 tags`, `android-15.0.0_r36 PlaybackActivityMonitor.java:674-675`, qn-probe-35 `d1b:346`
- [Direct] Event log headings read `Events log: <title>`. The playback activity log is `Events log: playback activity as reported through PlayerBase` and holds 100 events — `android-15.0.0_r1 EventLogger.java:41`, `PlaybackActivityMonitor.java:1539`, qn-probe-35 `d1b:375`
- [Direct] The heading order in every 15 tag is:
  1. `Events log: Hardening enforcement`;
  2. `Audio routes:`;
  3. the playback monitor (`players:`, `ducked players piids:`, `faded out players piids:`, `muted player piids due to call/ring:`, `banned uids:`, `muted players (piids) awaiting device connection:`, the port map);
  4. the activity log;
  5. `allowed capture policies:`, right after the activity log.

  — `android-15.0.0_r1 AudioService.java:11831`, `:11837`, `:11895`, `PlaybackActivityMonitor.java:670-735`; `android-15.0.0_r36 PlaybackActivityMonitor.java:683-741`; qn-probe-35 `d1b:21`, `:290`, `:352-375`, `:406`
- [Direct] `Absolute volume devices with their volume driving streams:` exists only from `r20` on; qn-probe-35 does not print it — `android-15.0.0_r1 AudioService.java` (`searched`, absent), `android-15.0.0_r24 AudioService.java:12475`, qn-probe-35 (`searched`, absent)
- [Direct] A player line can start with `(not logged)` — `android-15.0.0_r1 PlaybackActivityMonitor.java:676-678`, qn-probe-35 `d1b:353`
- [Direct] Android 15 has no `AudioHardening` line; its hardening log holds only `Focus request DENIED for uid:<uid> clientId:<id> …`. That log is empty on qn-probe-35, and `autoPublicVolumeApiHardening` is false — `android-15.0.0_r36 HardeningEnforcer.java:48`, `:193-196`, `searched: grep -c AudioHardening in the r36 files` (0), qn-probe-35 `d0` to `d5` (lines 10 and 21)
- [Direct] These are the same in every 15 tag:
  - `call: muting piid:<n> uid:<uid>`;
  - `call: unmuting piid:<n>`;
  - `not starting piid:<n>, is banned`;
  - `releasing player piid:<n>, uid:<uid>`;
  - `fading out player piid:<n> uid/pid:<uid>/<pid> …`;
  - the `banned uids:` list.

  `banning uid:` is logged only in debug builds.

  — `android-15.0.0_r1 PlaybackActivityMonitor.java:907-908`, `:932-933`, `:89`, `:1440-1450`, `:195-206`; qn-probe-35 `d5:410`
- [Direct] Three lists show a silenced player:
  - `muted player piids due to call/ring:` (piids);
  - `faded out players piids:` (entries `\t uid:<uid> piids:piid: <n> Volume shaper: …`, possibly a uid with no piid);
  - `muted players (piids) awaiting device connection:`.

  The reader reads none of them today.

  — `android-15.0.0_r1 PlaybackActivityMonitor.java:686-705`, `FadeOutManager.java:319-325`, `searched: grep 'call/ring|faded out|awaiting' in OLD/trial_read.py` (none)
- [Direct] **A normal start logs no `event:muted updated` line on qn-probe-35.** The first such line comes with the first mute. On qn-probe-37 every start logged `source:none` — qn-probe-35 `d1b:378-382`, `d2:406`; local archive `dumpsys-qn-probe-37/README.md`
- [Direct] On qn-probe-35:
  - Volume 0 by the keys gives `mutedState:streamVolume` and `event:muted updated source:streamVolume`, and back up gives `source:none`. The `streamVolume` line stays in the log.
  - App-op `PLAY_AUDIO ignore` gives `mutedState:appOps` and `source:appOps`, with no hardening line.

  — qn-probe-35 `d2:355`, `:406`; `d3:407`; `d4:355`, `:408`
- [Direct] `dumpsys audio` prints no app-op mode — `searched: grep 'appops' in the qn-probe-35 dumps` (none)
- [Direct] The probe requests no audio focus — `OLD/proposal.md:65` (Q6)
- [Direct] `adb devices -l` gives each device a `transport_id:<n>`, and `adb -t <n>` reaches it. An error then names the transport id, not the serial ("no device with transport id"). A reconnect gets a new id — oracle review of f92abbc, B5 (adb `transport.cpp:918-921`, main)
- [Inferred] On a stock Android 15 a mute of the probe can only come from volume, master mute, app-ops, a ban, a call, a fade or a device wait. Given the source above, all of these leave a trace in the player line, the activity log or one of the lists
- [Direct] The dump before the install on qn-probe-35 lists two players of other processes (`deviceId:0`, u/pid `1000/566` and `10179/962`) and nothing of the run. A real phone's before dump may list none. So the form word cannot come from the run player, and the two dumps cannot be required to show the same form — qn-probe-35 `d0:352-355`
- [Direct] Two lines of the dump after the run hold a run number outside the player and activity lines: the port map line `portId: 15 piid: 103`, and a Bluetooth log line whose time ends in `:103`. Both sit outside the read sections — qn-probe-35 `d1b:371`, `d1b:493`
- [Direct] The run's lines in the activity log that no rule keeps are `port updated portId:15 mapped to player piid:103` and `player piid:103 format update:FormatInfo{…}`; neither holds `mut`, `ban` or `fad` in any case — qn-probe-35 `d1b:379`, `:381`
- [Direct] Walked by hand through the SDK 35 rules of the blueprint, the qn-probe-35 pair `d0` and `d1b` gives Hardening Pass with `--hand-mute-seen yes`. The dump after the run comes 261 s after the run's `new player` line (phone time taken as 09:35:25, one second before the dump time line), and the rule needs W1 − track − 2 s = 246.8 s (export: track at 2.163 s, W1 at 250.955 s) — qn-probe-35 `d1b:346`, `:378`, `run-export.jsonl`
- [Inferred] The start values of `pick --record` come from allowlisted commands: `lastUpdateTime=` in `dumpsys package <package>`, `settings get global boot_count` (`Settings.Global.BOOT_COUNT`, API 24), and `/proc/uptime`. Not read on qn-probe-35
- [Unknown] Does the Galaxy S21 Ultra on Android 15 (One UI 7) print the early form, the late form or its own? — `searched: no Samsung dump exists; One UI's base (AP3A, AP4A or BP1A) shows in Settings, About phone, Build number`
- [Unknown] Does Samsung silence a locked app in a way that leaves none of these traces? — `searched: no Samsung source is public for this`

## Execution Flow
1. **Entry**: `trial.md` 3.3 and 3.9 run `adb -d shell dumpsys audio > file`; the raw dump lands on disk
2. **Step**: `trial_read.py:main` `read` → `read_dump` → `evaluate` → `hardening_row`
3. **Step**: `hardening_row` returns "n/a" Pass below SDK 37 (`trial_read.py:646-647`); at 37 or above `DumpPair` parses both dumps (`Dump`, `trial_read.py:162-261`)
4. **Step**: `sample` (`take_sample`, `trial_read.py:810-824`) calls `adb -d` or `adb -e`
5. **Step**: `inspect` (`trial_read.py:732-785`) reports readability through the same `DumpPair`

## Affected Files
| File | Why |
|------|-----|
| `OLD/trial.md` → `probe/trial/trial.md` | moved; phone steps by `qn_adb` (`adb -t`); settings table; first phone run replaces 3.1b; statements; volume read; spot listening |
| `OLD/trial_read.py` → `probe/trial/trial_read.py` | moved; the Android 15 form at SDK 35; no "n/a"; `pick` and `dump`; `sample` by transport id; Heard during the hour; `--hand-mute-seen`; trace report; `events_dropped` fix |
| `OLD/trial_read_test.py` → `probe/trial/trial_read_test.py` | moved; two cases rewritten; new cases; the runner refuses skips and reports named cases |
| `OLD/proposal.md`, `blueprint.md`, `tasks.md`, `design.md`, `specs/probe-audio/spec.md` | links to `trial.md` point to the new place |
| `.dev/project.md` | `probe/trial/` and the reader-cases command |

## Conventions to Follow
- Standard library only; run as `python3 -I` — `OLD/trial_read.py:1`
- A reason never quotes a dump line, and control characters print as `?` — `OLD/trial_read.py:81-88`
- A form the reader does not know is never Pass; a readable mute fails first — `OLD/trial.md:326`, `:356`
- Each rule change in `trial.md` is dated and names its review — `OLD/trial.md:324-327`
- Cases hold their fixtures; real dumps are reduced to the probe's own lines — `OLD/trial_read_test.py:116-121`

## Tests Covering the Flow
- `OLD/trial_read_test.py`: 162 cases covering rows, coverage, the emulator guard, Hardening on synthetic and real Android 17 dumps, no quoted text, odd values, `inspect` and `sample` parsing
