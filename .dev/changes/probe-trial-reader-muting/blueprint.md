# Architecture Blueprint: probe-trial-reader-muting

Revised 2026-12-31 after the oracle's and the tester's reviews of f92abbc, the lead's decisions Q1 to Q8 and the scope cuts, and the qn-probe-35 capture ([analysis](analysis.md)).

## Design Summary

At SDK 35 the reader judges Hardening from two filtered Android 15 dumps, in the early or the late form, and needs the Owner's typed `--hand-mute-seen yes` for a Pass. Every other SDK below 37 reads Can't check yet; nothing reads "n/a". A new `dump` command runs `dumpsys audio` itself and writes only the probe's lines, rebuilt from their parts, and the numbers of other players. A new `pick` command finds the one USB phone by its transport id and checks its model and SDK; every phone command uses `adb -t`. `trial.md` keeps only allowed read commands for agents, gains one settings table set by the Owner's hand, two spot listening answers, a first phone run in place of 3.1b, and the statements below. The three files move to `probe/trial/`. SDK 37 keeps its rules and its raw dumps.

## File Blueprint

### Files to CREATE (by `git mv`, so the history follows)
| File | Purpose | Phase |
|------|---------|-------|
| `probe/trial/trial.md` | The trial guide, from `.dev/changes/probe-audio-service/trial.md` | 1 |
| `probe/trial/trial_read.py` | The reader, from the same folder | 1 |
| `probe/trial/trial_read_test.py` | The cases, from the same folder | 1 |

### Files to MODIFY
| File | Modifications | Phase |
|------|---------------|-------|
| `probe/trial/trial_read.py` | The Android 15 forms at SDK 35; no "n/a"; `pick`, `dump`, `sample --transport`; Heard during the hour; `--hand-mute-seen`; the trace report; `events_dropped` | 2 to 4 |
| `probe/trial/trial_read_test.py` | Five old cases rewritten; new cases; the runner | 1 to 5 |
| `probe/trial/trial.md` | Sections 3, 4 and 5 as below; the link to `criteria.json` (old line 102) | 5 |
| `.dev/changes/probe-audio-service/{proposal,blueprint,tasks,design}.md`, `specs/probe-audio/spec.md` | Links and `$READER` paths point to `probe/trial/` | 1 |
| `.dev/project.md` | `probe/trial/` row; `python3 -I probe/trial/trial_read_test.py` as a probe-only command | 1 |

Not changed here: `.dev/changes/probe-audio-service/criteria.json`, which stays the record of the merged contract, and the command path at old `trial.md:91` inside a code block, which the archive PR of `probe-audio-service` fixes (Q8).

## Data Model and Interface Changes

### Reader command line
- **`pick --model <model> --sdk <n> [--compare <start file>]`**:
  1. Runs `adb devices -l` and keeps the output in memory.
  2. Requires the list to hold exactly one entry, and that entry to have a `usb:` field, state `device`, a `transport_id:<n>`, and a first word that does not start with `emulator-`. A second entry of any kind (an emulator, a Wi-Fi or mDNS entry) or an `unauthorized` entry exits 3.
  3. Runs `adb -t <n> shell getprop ro.product.model` and `adb -t <n> shell getprop ro.build.version.sdk`, and compares them with `--model` and `--sdk`. Otherwise it exits 3.
  4. With `--compare`: reads the start values again (below) and compares them with the file. The probe must be installed with the recorded `lastUpdateTime`, `boot_count` must be the recorded one, and the phone's uptime must have grown by the Mac's monotonic elapsed time within 5 s. Otherwise it exits 3.
  5. Prints `<n>` and nothing else.
- **`pick --model <model> --sdk <n> --transport <n> --record <start file>`**, run once right after the install. It lists no devices: it uses the id given, checks the model and SDK, reads the start values and writes them with mode `x`, then prints the same id. The start values are:
  - the probe's `lastUpdateTime=` from `adb -t <n> shell dumpsys package <probe package>`;
  - `adb -t <n> shell settings get global boot_count`;
  - the first number of `adb -t <n> shell cat /proc/uptime`;
  - the Mac's `CLOCK_MONOTONIC_RAW`, read around the uptime call.

  All three phone commands are on the allowlist. The file holds no serial, no model and nothing of another app.

  A reason of `pick` names the step and the kind of error only (`no authorised USB phone`, `more than one device`, `unauthorised`, `model differs`, `SDK differs`, `probe missing`, `another install`, `phone restarted`, `adb failed`). It never holds the serial, the model read, or the text of an exception. `pick` never retries.
- **`dump --transport <n> --out <file> [--pid <pid of sample A>]`**:
  1. Refuses an `--out` that exists, before any adb call.
  2. Runs `adb -t <n> shell date '+%Y-%m-%d %H:%M:%S'`, then `adb -t <n> shell dumpsys audio`. Both stay in memory, decoded as UTF-8 with replacement.
  3. Writes the filtered text (below) with mode `x`, and prints one summary line: the form, the kept and dropped counts per section. For `form: unknown` the line names how often each of the five required headings, the three optional lists, the Android 17 heading and `DUMP TIMEOUT` were found and, when the five are each there once, whether their order is wrong, in fixed words and numbers only (lead, 2026-12-31). The runner keeps that line, and it may be sent to the dev with the `trace:` lines.

  When adb fails or times out, nothing is written, and the reason is the step and the kind of error. `dump` never calls `adb devices`.
- **`sample --transport <n>`** replaces `--target device`. `sample --target emulator` stays as it is.
- **`read`** gains:
  - `--heard-min20 yes|no` and `--heard-min40 yes|no`;
  - `--hand-mute-seen yes|no`.

  Any other value is a usage error, exit 3.
- **`inspect`** prints the trace report for the dump it is given. It is run once per dump. The `inspect` export line drops the maker, the model and the run id. Every report line starts with `trace:`.
- **One adb function.** Every adb call goes through `adb_run(args)`. The cases replace it with a stub that records its arguments. The only argument lists it may receive are `["devices", "-l"]`, lists starting `["-t", "<n>"]`, and lists starting `["-e"]` for `--target emulator`.

### The filtered dump (format 1, Android 15 only)
The first lines are:
1. `QN filtered dumpsys audio 1`.
2. `phone time: <YYYY-MM-DD HH:MM:SS>`, from the `date` call just before the dump.
3. `form: early`, `form: late`, `form: android15` or `form: unknown`.
4. One `dropped:` line per section (below).

Then come the read sections, in a fixed order: hardening, players, faded out, call/ring, banned, awaiting, activity. Each section ends with one blank line, and blank lines are not counted as dropped. Every kept line is matched in full and rebuilt from its matched parts; no text is copied.

**The form.** The dump is in an Android 15 form when these headings each appear exactly once, in this order:
1. `Events log: Hardening enforcement`;
2. `  players:`;
3. `  banned uids:`;
4. `Events log: playback activity as reported through PlayerBase`;
5. `  allowed capture policies:`, the one end marker.

`  faded out players piids:`, `  muted player piids due to call/ring:` and `  muted players (piids) awaiting device connection:` are read where they are, between `players:` and the activity log. `Audio routes:` and `Absolute volume devices…` are not required. A read section is its heading line and the lines after it up to the first blank line.

These five headings alone make an Android 15 dump. Early or late is read from any player line, of any process: `early` when one has `deviceId:`, `late` when one has `deviceIds:`. A dump with no player line is `form: android15`. The form word is information for the trace report and decides no row, so a dump before the install with no player line pairs with any dump after the run. Anything else (a dump with a `## Hardening enforcement` heading, any other order, a second copy of a heading, no end marker, a cut or timed-out dump) is `form: unknown`, and only lines 1 to 3 are written.

**Kept lines.**

| Section | Source line | Written as |
|---|---|---|
| Hardening log | `<time> Focus request DENIED for uid:<uid> …` | `<time> focus denied uid:<uid>`; the run's uid is marked `(run)` |
| `players:` | `[(not logged)]  AudioPlaybackConfiguration piid:<n> deviceId:<d>\|deviceIds:[…] type:… u/pid:<uid>/<pid> state:<w> … mutedState:<words> …`, the run's (its pid is `--pid`) | `AudioPlaybackConfiguration piid:<n> u/pid:<uid>/<pid> state:<w> mutedState:<words>`. A word in neither list is written as `(unknown)` |
| `players:` | the same, of another process | `AudioPlaybackConfiguration piid:<n> u/pid:<uid>/<pid>` |
| `faded out players piids:` | `\t uid:<uid> piids:piid: <n> …`, or a uid with no piid | `uid:<uid> piids:<n>[,<n>…]` |
| call/ring, awaiting | the piid list | the piids, numbers only |
| `banned uids:` | the uid list | the uids, numbers only; `10123(com.x)` and other forms are dropped |
| Activity log | `<time> new player piid:<n> uid/pid:<uid>/<pid> …` (with or without `package:`) | `<time> new player piid:<n> uid/pid:<uid>/<pid>` |
| Activity log | `<time> player piid:<n> event:muted updated source:<words>` | the same, with an unknown word written as `(unknown)` |
| Activity log | `call: muting piid:<n> uid:<uid>`, `call: unmuting piid:<n>`, `not starting piid:<n>, is banned`, `banning uid:<n>`, `unbanning uid:<n>`, `releasing player piid:<n>, uid:<uid>`, `fading out player piid:<n> uid/pid:<uid>/<pid> …` | rebuilt from the time and the numbers |
| Activity log | `<time> player piid:<run piid> event:<e>` of a run player, where `<e>` is `started`, `paused`, `stopped`, `idle`, `released` or `device updated deviceId:<n>` | the same |

The early mute words are `master streamVolume streamMute appOps clientVolume volumeShaper` (`android-15.0.0_r1 AudioPlaybackConfiguration.java:840-861`). The late words add `opPlayAudio portVolume opControlAudio` in place of `appOps` (`android-15.0.0_r36 AudioPlaybackConfiguration.java:912-940`). The event source words are the same lists with `masterMute`, plus `none` (`PlaybackActivityMonitor.java`, cited in [analysis](analysis.md)).

**Dropped lines.** Every other line of a read section is dropped. Each section has one count line: `dropped: <section> <n> of the run <k> about a mute <m>`, where:
- *of the run* means the line names the package, or holds the run's pid, uid or a run piid as a whole number after its leading log time (on qn-probe-35 a log time ends in `:103`, the run's piid); in the hardening log a piid does not count, because that log names apps, not players;
- *about a mute* means it also holds `mut`, `ban` or `fad`, in any case.

The run's numbers come from `--pid` and the lines that hold it. The dump before the install is taken without `--pid`, so its counts of the run are 0. A `players:` line or a list line whose piid or u/pid cannot be read is counted as `unread`. Lines outside the read sections (the port map, `playback listeners:`, the other event logs) are counted in one total and decide no row. Nothing of a dropped line is written, not even its log time. Any dropped hardening line of the run keeps Hardening at Can't check yet, also when the dump before the install holds the same line, because nothing is kept to tell them apart. The activity log counts one `unread` line when its section does not end at `allowed capture policies:`.

### Hardening rules
- **By SDK**, from the export's `device` record:
  - 37 or above: as today, from raw dumps.
  - 35: from two filtered dumps, as below.
  - 36, below 35, or no record: Can't check yet, "not judged at SDK n". Never "n/a".
- **SDK 35, Fail**, before any reason to wait, from the dump after the run:
  - the run player's `mutedState` other than `none`, or `(unknown)`;
  - a mute event of a run piid with a source other than `none`, or `(unknown)`, also when a later event reads `none`;
  - `call: muting` of a run piid;
  - the run's uid in `banned uids:`, or `banning uid:` of it;
  - `not starting piid:<n>, is banned` of a run piid;
  - a run piid in the call/ring, faded-out or awaiting lists;
  - `fading out player piid:` of a run piid.
- **SDK 35, Can't check yet:**
  - either dump missing, not format 1, or `form: unknown`;
  - the two files the same;
  - no run player under `players:` of the dump after the run;
  - the dump before the install shows the run's pid (swapped files);
  - the activity log of the dump after the run no longer holds the `new player` line of a listed run player;
  - `phone time` of the dump after the run missing or unreadable, or that dump taken before W1 − 2 s by the same time rule as today, with `phone time` in place of `Current time`;
  - in the dump after the run, an `unread` count above 0 in `players:`, in a list or in the activity log (one unread line when its section does not end at `allowed capture policies:`);
  - in the dump after the run, a dropped line of the run about a mute;
  - in the dump after the run, any dropped hardening line of the run, also when the dump before the install holds the same line;
  - a refused focus request of the run's uid in the dump after the run that the dump before the install does not hold;
  - `--hand-mute-seen` missing or `no`.

  The dump before the install decides no Fail and no wait except the swapped-files check: its `unread` and dropped counts are information only.
- **SDK 35, Pass:** none of the above.
- **SDK 37:** the old rules. The three lists, the `fading out` line and `--hand-mute-seen` are not read.

There is no full-log rule at SDK 35 (the Android 15 hardening log holds only refused focus requests), and no Fail rule for `Focus request DENIED`.

**Why not "a `source:` line of the run" for Pass.** The oracle asked that a Pass below 37 need at least one `event:muted updated source:` line of the run player, as evidence that the mute reporter works. On qn-probe-35 (early form, `AE3A.240806.043`), a normal start logs no such line; the first one comes with the first mute. That rule would make every healthy hour Can't check yet on this form. The evidence of the reporter is instead the Owner's typed `--hand-mute-seen yes`, from the first phone run, where a hand mute must show the run's `streamVolume` event in the trace report.

### Heard during the hour
- `--heard-min20` and `--heard-min40`: the Owner listens at about minutes 20 and 40 of the window, without touching the phone.
- A `no` makes Heard Fail at every SDK, whatever the playback status of the samples was. (`--heard-before` and `--heard-after` keep their old rule, which fails a `no` only while the status says playing.)
- A missing answer makes Heard Can't check yet below SDK 37, and changes nothing at SDK 37 and above.

### Other reader fixes
- `events_dropped` in sample A or B that is missing, `null`, a bool or not a whole number leaves Window at Can't check yet (review of 804c68e, point 3). This also applies at SDK 37: it is stricter, and real samples always hold a whole number.
- `adb_run` decodes with replacement.

### trial.md

**Reaching the phone.** The names block holds:

```
QN_MODEL='<typed at run time>'; QN_SDK='<typed at run time>'
QN_T=$(python3 -I "$READER" pick --model "$QN_MODEL" --sdk "$QN_SDK")
qn_adb() { [ -n "$QN_T" ] || { echo "stop: no phone picked" >&2; return 1; }; adb -t "$QN_T" "$@"; }
```

- `pick` runs right before the first install, uninstall or run command.
- Right after the install (3.3, and the install of the first phone run): `QN_T=$(python3 -I "$READER" pick --model "$QN_MODEL" --sdk "$QN_SDK" --transport "$QN_T" --record "$D/pick-start.json")`.
- A step whose command fails because the connection is lost stops the run. Nobody retries or looks for another device.
- The id changes at a replug. The guide holds exactly one new `pick --compare "$D/pick-start.json"` for each replug it writes: 3.8, and the replug of the first phone run. No other step reads a new id.
- The replug steps, in this order (accepted by the lead on 2026-12-31):
  1. Plug the cable in without waking the screen.
  2. Wait 5 s, so that the probe logs the replug as W1.
  3. The Owner wakes and unlocks the phone without touching the probe screen, and confirms that the cable is in and the phone is unlocked.
  4. `pick --compare`.
  5. Sample B.
  6. Listen.
  7. The dump.

  The window ends at W1, the first screen-on or replug after W0, and the reader counts window samples only up to W1, so the unlock after step 2 changes no row. Only a wake before the cable is in would move W1 to the screen-on, which shortens the window by those seconds. The 3.1 unplug check no longer asks whether adb answers while the phone is locked.
- adb over Wi-Fi is not used: Wireless debugging stays off, and a Wi-Fi entry in `adb devices -l` stops `pick`.
- The guide never prints or saves `adb devices` output. It has no `adb -d`.
- The emulator steps keep `adb -e`. In section 5 the row "`adb -d` → `adb -e`" becomes "`qn_adb` → `adb -e`".
- Section 5 gains one line on the raw Android 17 dump of the emulator: it is taken with `adb -e shell dumpsys audio > "$D/dumpsys-audio.txt"` (and the same before the install), as today, because `dump` reads the Android 15 forms only. This path is for the AVD rehearsal at SDK 37; the phone at SDK 35 always uses `dump`.
- In section 3, every code-block line and every inline code span that holds `adb` as a command is a `qn_adb` command or the `qn_adb` definition. A bare `adb` there fails the guide case. `adb -e` stays in section 5 only.
- Before the hour starts (3.4), the runner checks that no emulator is running and that the machine slot covers the whole run: a second device during the replug stops the run at `pick --compare`.

**Allowed commands.** Every `qn_adb` command in section 3, in a code block or inline, starts with one of:
- `install`, `uninstall`;
- `logcat -d` without `-c`, `logcat -g`;
- `shell getprop`, `shell settings get`, `shell date '+…'` with a format only (no `-s`, no other argument), `shell cat /proc/uptime`;
- `shell dumpsys package`, `shell dumpsys activity services`, `shell dumpsys meminfo`, `shell dumpsys battery` (no further word), `shell dumpsys power`, `shell dumpsys deviceidle whitelist` (no further word);
- `shell am start`, `shell am broadcast` of the PLAY or STOP action, `shell am get-standby-bucket`;
- `shell cmd media_session volume --stream 3 --get`, `shell cmd appops get`;
- `shell content query`, `shell content read`.

**Settings table** (section 3.1). The Owner sets and restores every row by hand.

| Setting | Value for the trial | Why it is needed | Who sets it | How to put it back |
|---|---|---|---|---|
| Developer options, USB debugging | on | adb reaches the phone | the Owner, by hand | the Owner, to the recorded state; revoke the Mac's authorisation if it was new, before turning Developer options off |
| Power button instantly locks | on | the keyguard locks at the power press, so W0 is found | the Owner, by hand | the Owner, to the recorded value |
| Airplane mode | on | no call can mute the player, and no network can set the clock or zone | the Owner, by hand | the Owner, to the recorded value |
| Bluetooth | off | a Bluetooth audio device would take the route | the Owner, by hand | the Owner, to the recorded value |
| Wi-Fi | off (Q3) | network time could move the clock | the Owner, by hand | the Owner, to the recorded value |
| Media volume | the level agreed with the Owner | the Owner must hear it, and Volume needs v > 0 | the Owner, by hand, with the volume keys | the Owner, to the recorded index |
| Auto Blocker (Samsung) | off, only if USB debugging is greyed out or the install is blocked | it blocks USB commands and app installs from outside the store | the Owner, by hand | the Owner, back on |

Below the table:
- The screen lock is not a setting of the trial. Nobody sets, changes or clears it. Without one the trial does not run.
- Dropped: **Do Not Disturb** (Q2). Airplane mode keeps calls and messages out, and Do Not Disturb could itself silence media. `zen_mode` is only read and written on the sheet; a value other than 0 means the Owner's own Do Not Disturb is on, and the Owner checks that it lets media play before Play, or Heard can read Fail.
- Dropped: **the logcat buffer sizes** (`logcat -G`). The crash baseline is taken right before the install, a crash changes the PID and fails Survival on its own, and `-G` writes a lasting setting.
- The Owner checks that no alarm or timer is due in the next 80 minutes: it would turn the screen on and end the window early.
- The Owner's agreement covers this final table: the lead shows the Owner this table and takes the agreement before the first run, and without it nothing runs on the phone. O4 alone does not cover it (O4 named Do Not Disturb, which is dropped).

**Volume.**
1. In 3.2, `qn_adb shell cmd media_session volume --stream 3 --get` (fallback: the volume panel). The runner records the index and compares it with the agreed level.
2. If they differ, the Owner sets it by hand, and the runner reads it again. The step goes on only when they are equal.
3. In 3.6, after sample A, the same read again.

**Statements**, at the top of section 3 and in section 4:
- Below Android 17, use only a reader that has the `dump` command and never prints n/a. A Hardening row that reads `n/a` marks the old reader: that hour is void.
- A Hardening row at Can't check yet makes `RUN: Can't check yet`: the trial is then not a pass, whatever the other rows say.
- No dump of an Android 15 phone or of a Samsung device has been read; the early form comes from the qn-probe-35 AVD and AOSP, the late form from AOSP only. One UI may print other forms, or silence a player without a trace.
- The hand mute proves the reporting path for a volume mute only. It does not prove that Samsung has no silent path of its own.
- The typed inputs are the four listening answers and `--hand-mute-seen` (old line 11).

**Dumps.**
- 3.3 and 3.9 run `python3 -I "$READER" dump --transport "$QN_T" --out "$D/dumpsys-audio-before.txt"` and `… --pid "$PID" --out "$D/dumpsys-audio.txt"`. The raw dump is never saved.
- `read` takes both dump arguments at SDK 35 and at 37 and above.
- The filtered files are still deleted after the reading.

**What Hardening reads (section 4)** gains a part *At SDK 35*, with each trace and its AOSP file and tag. The *Not judged* part takes the reviewer's sentence: "Ducking and unducking lower the volume without muting; a fade that ends in silence and is logged as `volumeShaper` is a mute."

**Listening.** At about minutes 20 and 40 of the window the Owner listens without touching the phone, and the runner writes "heard min20" and "heard min40" on the sheet.

**First phone run** (section 3.1b, replacing the tool check; Q7). It judges nothing and prints no RUN line. What it proves:
- that the reader can read every file of this phone, and which Android 15 form it prints;
- whether the run's player and its `new player` line appear;
- whether a short locked, unplugged span leaves a mute trace;
- with the Owner's hand mute (Q5), whether this phone reports a volume mute of the run.

Its steps:
- **Duration:** about 5 minutes of sound:
  1. Install, `pick --record`; Play; 30 s to sample A.
  2. Unplug, wait 5 s, press power; 180 s locked and unplugged.
  3. The replug steps 1 to 7 above: replug, wait 5 s, unlock and confirm, `pick --compare`, sample B, listen, the dump after.
  4. The Owner unlocks, presses volume down to 0, holds 10 s, and back up to the agreed level; wait 10 s; the hand-mute dump.
  5. Stop; uninstall.
- **Volume:** the agreed level, read with `--get` before Play and after the hand mute.
- **What the Owner does:**
  - turns on Developer options and USB debugging;
  - checks the screen lock and "Power button instantly locks";
  - sets the volume by hand;
  - presses Play if `am start` cannot show the probe;
  - unplugs, presses power and replugs when told;
  - the hand mute;
  - after the run, puts only the media volume back; USB debugging, Developer options and "Power button instantly locks" stay on until 3.10.

  Airplane mode and the rest of the table are not needed for this run.
- **What it collects:** the export, the two samples, the two crash files, and the three filtered dumps. Then `inspect` twice: with the dump after the locked span, and with the hand-mute dump as `--dumpsys-audio`.
- **The trace report** of each `inspect`, one `trace:` line per item, fixed words and numbers only:
  - `trace: form early|late|android15|unknown`;
  - `trace: heading <name> found`, per required heading, or `trace: headings not read` for a dump of form unknown, whose filtered file holds no heading;
  - `trace: run player piid <n> state <w> muted <words>`, or `trace: run player none`;
  - `trace: run player start found, dump <n> s after it`, `trace: run player start found, dump time not read`, or `trace: run player start not found`;
  - `trace: run mute event source <word> <count>`;
  - `trace: run in banned|call/ring|faded out|awaiting yes|no`;
  - `trace: run hardening lines <n>` and `trace: run hardening lines new <n>`;
  - `trace: dropped <section> <n> run <k> mute <m>`;
  - `trace: run mute seen yes|no`.

  Only `trace:` lines, and the `dump:` summary line of a dump of form `unknown`, may be sent to the dev. The files stay on the Owner's Mac.
- **What it decides**, stated in the guide in sentences the case looks for:
  - Type `--hand-mute-seen yes` only when the hand-mute report shows `run mute seen yes` with source `streamVolume`. Otherwise the hour cannot give a pass.
  - The hour starts only after the first phone run's report shows a recognised form (`early`, `late` or `android15` for the dump before the install), the run's player, the start line of the run's player (`trace: run player start found, dump <n> s after it`, n a few minutes, never below 0 and never hours), and the hand mute as a mute.

  If the form is unknown, a `mute` or `unread` count is above 0, `trace: run hardening lines new` is above 0, or the `dropped hardening` line has a `run` count above 0, the hour does not start, and the trial ends early. The dev reads the counts. For an unknown form, a `mute` or `unread` count or a dropped hardening line of the run, the reader is fixed first, in a later change; for a new refused focus request of the run, the dev looks at the probe and the phone. A `run` count above 0 with `mute 0` is normal in the activity log only (port and format updates of the run).
  - Ending early, one rule for 3.1b and the hour: the Owner presses Stop, the probe is uninstalled, the dump files of that run folder are deleted, and the Owner does 3.10 at once; steps that do not apply are skipped, also after step 5 of 3.1b; without `qn_adb` the Owner reads the settings on the screen. A `grep` that finds no line is not a failed command.

## Errors and Edge Cases
- No entry, two entries of any kind, one unauthorised or offline, one without `transport_id:`, or only an emulator: `pick` exits 3 and prints no id.
- The wrong model or SDK: `pick` exits 3, and the guide's next step does not run.
- After the replug, another `lastUpdateTime`, no probe, another `boot_count`, or an uptime that did not grow with the Mac's time: `pick --compare` exits 3, prints no id, and the run stops.
- adb fails in `sample` or `dump`: exit 3, no file, no `adb devices` call, no serial.
- A dump that is cut, timed out, or of another form: `form: unknown`; Hardening and the trace report read it as such.
- One UI prints extra lines inside a read section: dropped and counted; they block only as `unread`, as a run line about a mute, or as any hardening line of the run.
- A run whose `new player` line was pushed out: the run player line with `--pid` still ties the run, and Hardening reads Can't check yet, since events of the run may have been pushed out with it.
- A dump before the install with no player line: `form: android15`, which pairs with a dump after the run of either form.
- A byte that is not UTF-8: replaced; the line is then dropped if it no longer matches.

## Testing

All in `probe/trial/trial_read_test.py`, in memory or in temporary folders. The cases replace `adb_run` with a stub; no case runs adb, Gradle or an emulator.

- **Fixtures.**
  - Early form: the qn-probe-35 dumps, reduced to the probe's lines, the required headings, the end marker and a few other-app lines with their names replaced. They are the main Pass and Fail fixtures. They keep the line `12-31 09:26:44:103 …` outside the read sections and the port map line `portId: 15 piid: 103`, both of which hold a run number.
  - The dump before the install: reduced from the real d0 with no player line at all (the main one), and as is, with its two player lines of other processes.
  - The phone time of the d1b fixture is `2026-12-31 09:35:25`, one second before the dump's own `dump time: 9:35:26 AM`, since the capture ran no `date` call.
  - Late form: synthetic, built from `android-15.0.0_r36`, marked in the file as built from source.
  - Neither is a phone result.
- **Fail at SDK 35:** in the early form, the run's `mutedState:streamVolume` and `mutedState:appOps`, `source:appOps`, `source:streamVolume` followed by `source:none`, `call: muting`, the run uid banned, a refused start, a run piid in call/ring, faded-out or awaiting, `fading out` of a run piid, an unknown mute word; in the late form, `mutedState:opPlayAudio`. The `streamVolume` fixture shows only the `mutedState` (no event line), and the `source:streamVolume` then `source:none` fixture shows only the events (`mutedState:none`), so that ignoring either one alone (m2, m3) is caught.
- **Can't check yet:** each SDK 35 case of the spec, including one dump missing (before, after), swapped files, the run's `new player` line pushed out, an early dump taken too early, an `unread` player line, a dropped run line about a mute, and no or `no` `--hand-mute-seen`; SDK 36, 34, 29 and 24, and no device record.
- **Pass at SDK 35:** an unmuted early pair with `--hand-mute-seen yes`, with the before dump that has no player line; the same with the real d0 and its two players; the same with one hardening line of the run's uid in both dumps (m26); then the late form.
- **SDK 37:** the old cases unchanged, except the five named in the spec; a run piid in the call/ring list at SDK 37 reads what it read before.
- **Filter:** planted names on every kind of kept and dropped line; an unknown line dropped and counted; every SDK 35 Fail fixture also fails after `dump`; `dump` writes only `--out`, refuses an existing one, writes nothing when the stub fails.
- **Transport:** each `pick` refusal; `--record` then `--compare` with the same install and no restart prints the id; another install time, a missing probe, another boot count and an uptime that did not grow each exit 3 with no id, each in its own case; a planted serial in the listing, the stub's error text and the raised exception, in no file and no printed line; every stub call is `devices -l` or starts with `-t`.
- **Heard:** `no` at 35 and 37, with the samples playing and not playing; missing at 35 and 37; a bad value.
- **trial.md:** the allowlist with `shell date '+…'` and `logcat -d` without `-c`; no bare `adb` in section 3; the table; the statements; the check before the hour; the raw Android 17 dump line of section 5; the two rules of what the first phone run decides; `READER=` names a file that exists; no "n/a" Pass text; no `adb -d`.
- **Leftovers, trace report, runner:** as the spec says.

By hand, on the phone only: the first phone run.

## Implementation Phases

### Phase 1: Move and runner
- [ ] 1.1 Move the three files, fix the links and `.dev/project.md` · check: `node .github/scripts/check-links.cjs`
- [ ] 1.2 Runner · Test: `probe/trial/trial_read_test.py`

**Completion Criteria**: the 162 cases pass from `probe/trial/`; the link check passes.

### Phase 2: Hardening at SDK 35
- [ ] 2.1 Format 1 read by a new `FilteredDump`; the SDK 35 rules; Can't check yet for 36, below 35 and no record; the two old cases rewritten (and, in 3.2, the three `sample` cases)
- [ ] 2.2 `--hand-mute-seen`; Heard during the hour

### Phase 3: Filter and transport
- [ ] 3.1 `filter_dump` and `dump`
- [ ] 3.2 `pick`, `sample --transport`, `adb_run`

### Phase 4: Leftovers and trace report
- [ ] 4.1 `events_dropped` and the three reviewer cases
- [ ] 4.2 The trace report

### Phase 5: The guide
- [ ] 5.1 `trial.md` sections 3, 4 and 5

## Risks and Mitigations
| Risk | Mitigation |
|------|------------|
| The Galaxy S21 Ultra prints a third form | `form: unknown` reads Can't check yet; the first phone run reports the form before the hour |
| A silent mute with no trace on One UI | Stated as unknown; Heard at four moments; a kill or freeze still fails Survival or Continuity |
| The filter hides a mute | Every Fail fixture also fails after `dump`; a dropped run line about a mute, or an unread player line, reads Can't check yet |
| The phone is replugged and gets a new id | One `pick --compare` per written replug, after the Owner confirms the cable and the unlock, with the model, SDK, install time, boot count and uptime checks; any mismatch stops the run |
| The reporter does not work on this phone | No Pass without `--hand-mute-seen yes` from the first phone run |

## Open Questions
- None of Q1 to Q8; the lead decided them on 2026-12-31 ([proposal](proposal.md)).
