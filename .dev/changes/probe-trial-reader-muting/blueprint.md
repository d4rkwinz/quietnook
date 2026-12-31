# Architecture Blueprint: probe-trial-reader-muting

## Design Summary

The reader learns a second `dumpsys audio` form for SDK 35 and 36. It captures each dump itself through a filter that keeps only the probe's lines and fixed words and numbers, and reaches the phone by a serial it reads and never writes. `trial.md` loses every setting-changing command, gains a settings table, the statements on Android 17 and on Can't check yet, the volume read, and a short first phone run. All three files move to `probe/trial/`. [analysis](analysis.md) has the code facts and the AOSP citations.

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
| `probe/trial/trial_read.py` | Form B, no "n/a", the two lists, `dump`, `usb-serial`, serial in `sample`, phone time, `events_dropped`, trace report in `inspect` | 2 to 4 |
| `probe/trial/trial_read_test.py` | New cases; the runner refuses skipped cases and reports named cases | 1 to 5 |
| `probe/trial/trial.md` | Sections 3, 4 and 5 as below | 5 |
| `.dev/changes/probe-audio-service/{proposal,blueprint,tasks,design}.md`, `specs/probe-audio/spec.md` | Links and `$READER` paths point to `probe/trial/` | 1 |
| `.dev/project.md` | `probe/trial/` row; `python3 -I probe/trial/trial_read_test.py` as a probe-only command | 1 |

## Data Model and Interface Changes

### Reader command line (additive; `read` and `inspect` keep their arguments)
- `usb-serial`: reads `adb devices -l` from standard input. It prints the serial of the one USB phone, and nothing else, only when:
  - exactly one line has a `usb:` field;
  - that line's state is `device`;
  - standard output is not a terminal.

  Otherwise it prints nothing on standard output, prints a reason without any serial on standard error, and exits 3. An emulator line (`emulator-<port>`, no `usb:`) or a TCP device (no `usb:`) is not counted.
- `dump --target device|emulator --out <file> [--pid <pid of sample A>]`:
  1. Refuses an `--out` that exists, before any adb call.
  2. Reads `adb devices -l` itself with the rule of `usb-serial`, keeping the serial in memory (`device`), or uses `-e` (`emulator`).
  3. Runs `adb -s <serial> shell date '+%Y-%m-%d %H:%M:%S'`, then `adb -s <serial> shell dumpsys audio`, both into memory.
  4. Writes the filtered text, below, with mode `x`, and prints one summary line: the form, the counts kept and dropped per section, and nothing of the dump.

  A failed adb call writes no file.
- `sample --target device` uses the same serial rule in place of `-d`.
- `inspect` gains the trace report (first phone run) and an optional `--dumpsys-audio-mute <file>`.

### The filtered dump (format 1)
Line 1 is `QN filtered dumpsys audio 1`. Line 2 is `phone time: <YYYY-MM-DD HH:MM:SS>`, from the `date` call just before the dump. Next come the `dropped` count lines (below). After them, the dump's own lines, in their own order and only these:

| Kept line | When | Form |
|---|---|---|
| `Current time: …` | the form of 17 (`android-17.0.0_r2 AudioService.java:15006`) | word for word, only if it matches the known form |
| Headings: `## Hardening enforcement`, `# Native state caching`, `players:`, `banned uids:`, `### Playback activity` (form A, SDK 37+); `Events log: Hardening enforcement`, `Audio routes:`, `players:`, `banned uids:`, `Events log: playback activity as reported through PlayerBase`, `Absolute volume devices with their volume driving streams:` (form B, SDK 35 and 36); and in both forms `muted player piids due to call/ring:` and `faded out players piids:` | always | word for word (the banned uids and the call/ring piids on the heading line are numbers, kept) |
| A player line under `players:` | every player | rewritten to `AudioPlaybackConfiguration piid:<n> u/pid:<uid>/<pid> state:<word> mutedState:<words>`; the words come from the fixed list of `AudioPlaybackConfiguration.java` (15 r36 `:912-940`), anything else drops the line |
| Banned uids and call/ring piids | always | numbers only |
| A faded-out entry | always | rewritten to `uid:<uid> piids:<n>[,<n>…]` |
| Playback activity: `new player`, `player piid:<n> event:muted updated source:<words>`, `call: muting piid:<n> uid:<uid>`, `call: unmuting piid:<n>`, `not starting piid:<n>, is banned`, `banning uid:<n>`, `unbanning uid:<n>`, `releasing player piid:<n>, uid:<n>` | the probe's `new player` (its `package:` is the probe) word for word; another app's as `<time> new player piid:<n> uid/pid:<uid>/<pid> package:(other app) `; the others word for word, since they hold only numbers and fixed words | |
| Other playback activity lines of the run (`player piid:<run piid> event:<state>` and the like) | their form is in a fixed list | word for word |
| A hardening line | names the probe's package or the run's uid (form A: the `AudioHardening` forms; form B on 16: the same; on 15: `Focus request DENIED for uid:<run uid> …`) | word for word |
| A hardening line of another app in a known form | always | `<time> (other app)`: the time keeps the before/after comparison and the 50- or 20-line count; the name goes |

Every other line under one of these headings is dropped and counted. Each count is one line, `dropped: <section> <n> of the run <k> about a mute <m>`, where:
- *of the run* means the line holds the probe's package, or the run's uid, pid or piid as a whole number (the uid, pid and piids come from `--pid` and the run's player and `new player` lines);
- *about a mute* means it also holds `mut`, `ban` or `fade`.

Lines outside these sections are dropped and only counted in one total. A dump whose headings are not one of the two forms is written as line 1, line 2 and `form: unknown` with its counts. Nothing of its text is written.

### Hardening rules (the reader, `hardening_row` and `DumpPair`)
- **Form** comes from the SDK of the export's `device` record:
  - 37 or above: form A, as today.
  - 35 and 36: form B.
  - below 35, or no record: Can't check yet, with "no dump form known for SDK n". Never "n/a", never Pass.
- **Form B completeness:** each heading of form B appears once, in this order: hardening log, `Audio routes:`, `players:`, `banned uids:`, playback activity log, `Absolute volume devices…`. There is no `DUMP TIMEOUT`, and both files are filtered dumps whose `dropped: players` is 0.
- **Dump time:**
  - Form A uses `Current time`, as today.
  - Form B uses `phone time` (one line, readable); it is taken before the dump, so it errs early.
  - The rule "from the run player's `new player` to the dump at least W1 − last `track` before W0 − 2 s" is unchanged.
- **The full log:** 50 lines at SDK 36 and 37+ (`android-16.0.0_r4 AudioService.java:13338`, 17 as today), 20 at SDK 35 (`android-15.0.0_r36 HardeningEnforcer.java:48`). The playback activity log keeps 100 events in every form.
- **Fail**, at every SDK from 35, and before any reason to wait (the order of today):
  - every trace judged today;
  - a run piid in `muted player piids due to call/ring:` (Q6);
  - the run's uid in `faded out players piids:` (Q6);
  - at SDK 35, a new `Focus request DENIED for uid:<run uid>` line. It cannot happen while the probe requests no focus; it is read for the same reason as the 17 focus line.
- **Can't check yet:**
  - each `dropped` count of the run about a mute in the dump after the run (as `trial_read.py:348-349` does for an unknown line today);
  - an unknown form;
  - every wait of today.
- A raw dump (no line 1 of format 1) is still read with the same rules, so the existing cases stay as they are. `trial.md` never makes one.

### Other reader fixes
- `events_dropped` in sample A or B that is missing, `null`, a bool or not a whole number counts as a drop: Window reads Can't check yet (review of 804c68e, point 3).

### trial.md

**One USB phone.** The names block defines one function. Every phone command is `qn_adb …`; no `adb -d` is left. The emulator steps keep `adb -e`, and in section 5 the row "`adb -d` → `adb -e`" becomes "`qn_adb` → `adb -e`".

```
qn_adb() { local s; s=$(adb devices -l | python3 -I "$READER" usb-serial) || { echo "stop: exactly one authorised USB phone must be attached" >&2; return 1; }; adb -s "$s" "$@"; }
```

The serial lives only in the local variable for one call. Every call reads it again, so a replug or a second phone attached later stops the next step. The guide forbids `set -x` and `bash -x` in the phone steps. It never prints or saves `adb devices` output.

**Settings table** (one table, section 3.1). Agents run only read commands (`settings get`, `getprop`, `cmd media_session volume --get`, `logcat -g`, `date`, `dumpsys … | grep`, `am get-standby-bucket`, `cmd appops get`, `content query`/`read`). The other commands that touch the phone and change no setting (`install`, `uninstall`, `am start`, the PLAY and STOP broadcasts) stay, as O4 allows.

| Setting | Value for the trial | Why it is needed | Who sets it | How to put it back |
|---|---|---|---|---|
| Developer options, USB debugging | on | adb reaches the phone | the Owner, by hand | the Owner, to the recorded state; revoke the Mac's authorisation if it was new, before turning Developer options off |
| Screen lock | the Owner's own, unchanged | the keyguard must lock for Window; nobody sets, changes or clears it, and without one the trial does not run | nobody | nothing to put back |
| Power button instantly locks | on | the keyguard locks at the power press, so W0 is found | the Owner, by hand | the Owner, to the recorded value |
| Airplane mode | on | no call can mute the player (`call: muting`), and no network can set the clock or zone (clock rule) | the Owner, by hand | the Owner, to the recorded value |
| Bluetooth | off | a Bluetooth audio device would take the route (Route row) | the Owner, by hand | the Owner, to the recorded value |
| Wi-Fi | off (Q3) | network time could move the clock; O4 | the Owner, by hand | the Owner, to the recorded value |
| Media volume | the level agreed with the Owner (Q10 of `probe-audio-service`) | the Owner must hear it, and Volume needs v > 0 | the Owner, by hand, with the volume keys | the Owner, to the recorded index |

The table also lists what is dropped, and why:
- **Do Not Disturb** (Q2): airplane mode keeps calls and messages out, and Do Not Disturb can itself silence media.
- **The logcat buffer sizes** (`logcat -G`):
  - The crash baseline is taken right before the install.
  - A crash changes the PID, which fails Survival on its own.
  - `logcat-probe.txt` is recorded, not judged.
  - `-G` writes a lasting setting.

Read-only checks with no change: screen timeout, battery saver (`settings get global low_power`), standby bucket, background app-op, battery whitelist.

**Volume (item 6).**
1. In 3.2, `qn_adb shell cmd media_session volume --stream 3 --get` (fallback: the volume panel). The runner writes the index and compares it with the agreed level.
2. If they differ, the Owner changes it by hand, and the runner reads it again. The step goes on only when they are equal.
3. In 3.6, after sample A, the same read again.
4. The Volume row prints v from the export, and the runner compares it with the sheet.

**Statements (item 5)**, at the top of section 3 and in section 4:
- The 60-minute trial must not run on a phone below Android 17 until `probe-trial-reader-muting` is merged.
- A Hardening row at Can't check yet makes `RUN: Can't check yet`: the trial is then not a pass, whatever the other rows say.
- On the Galaxy S21 Ultra, Android 15, the Hardening row reads only what the AOSP 15 forms print. No dump of that phone or of any Android 15 or Samsung device has been read yet, and One UI may print other forms or silence a player without a trace.

**Dumps.**
- 3.3 and 3.9 call `python3 -I "$READER" dump --target device --out "$D/dumpsys-audio-before.txt"` and `… --pid "$PID" --out "$D/dumpsys-audio.txt"`. The raw dump is never saved.
- `read` takes both dump arguments at every SDK; the line "Leave out both `--dumpsys-audio` arguments below SDK 37" goes.
- The filtered files are still deleted after the reading. They hold the run's numbers and timestamps, but no other app's name.

**What Hardening reads (section 4)** gains a part *Below SDK 37*, with each trace and its AOSP citation ([analysis](analysis.md)). The *Not judged* part takes the reviewer's sentence: "Ducking and unducking lower the volume without muting; a fade that ends in silence and is logged as `volumeShaper` is a mute."

**First phone run** (new section 3.1b, replacing the tool check; Q7). What it proves:
- that the reader can read every file of this phone;
- which dump form this phone prints;
- whether the run's player, its `new player` line and its `source:none` event appear;
- whether a short locked, unplugged span leaves any mute trace;
- with the Owner's hand mute (Q5), whether this phone reports a real mute at all.

It judges nothing and never prints a RUN line.

- **Duration:** about 5 minutes of sound. Play, then 30 s to sample A; unplug, wait 5 s, press power; 180 s locked and unplugged; replug, wait 5 s, sample B; the dump; (Q5) unlock, volume to 0 for 10 s and back, wait 10 s, the second dump; Stop; uninstall.
- **Volume:** the agreed level, read with `--get` before Play and after the hand mute.
- **What the Owner does:** turns on Developer options and USB debugging; checks the screen lock and "Power button instantly locks"; sets the volume by hand; presses Play if `am start` cannot show the probe; unplugs, presses power and replugs when told; (Q5) the hand mute; after the run, puts each setting back. Airplane mode and the rest of the table are not needed for this run.
- **What it collects:**
  - the export, the two samples and the two crash files;
  - `dumpsys-audio-before.txt`, `dumpsys-audio.txt` and (Q5) `dumpsys-audio-mute.txt`, all filtered;
  - the `inspect` output with its trace report: per dump, the form, every heading found or missing (fixed names), the number of run players and their `mutedState` words, the run's mute events by source word, whether the run is in the banned, call/ring or faded-out lists, the run's hardening lines by kind, and the dropped counts per section.

  The trace report holds no serial and no text of the dump, so the Owner may send it to the dev. The files stay on the Owner's Mac.
- **What it needs from the dev afterwards:** if the form is unknown or a section's dropped count is above 0, the dev reads the counts and line numbers. Then, if needed, a later change adds the real form, with a sample the Owner chose to share.

## Errors and Edge Cases
- No USB phone, two USB phones, one unauthorised or offline: `usb-serial`, `sample` and `dump` exit 3 before any other adb call. No file is written, and no serial is printed.
- `usb-serial` with a terminal as standard output exits 3, so a bare run cannot show the serial.
- adb fails or times out during `dump`: exit 3, no file.
- A dump that is cut, timed out, or in neither form: the filtered file says `form: unknown`. Hardening and `inspect` read Can't check yet.
- A line of another app in a form the filter does not know: dropped and counted. Under `players:` it stops Hardening (Can't check yet), as today.
- One UI prints extra lines inside a section: dropped and counted. They block only under `players:`, or when they are lines of the run about a mute.
- A run whose `new player` line was pushed out: the filter still knows the run's uid and piid from the player line with `--pid`. The reader's waits are unchanged.
- The phone's clock or zone changes during the run: the clock rule of the sheet, unchanged.

## Testing

All in `probe/trial/trial_read_test.py`, in memory or in temporary folders. adb is replaced by a stub (the test sets `tr.adb_run` to a function), so no case runs adb, Gradle or an emulator.

- **Form B fixtures:** synthetic dumps built from the AOSP 15 and 16 forms (headings, logger titles, player, event and list lines as cited), marked in the file as built from source, not captured.
- **Fail at SDK 35:**
  - the run player `mutedState:streamVolume`;
  - a mute event `source:opPlayAudio`;
  - `call: muting`;
  - the run uid banned;
  - a refused start;
  - a run piid in call/ring;
  - the run uid faded out;
  - a new `Focus request DENIED` line of the run uid.
- **Fail at SDK 36:** a new `AudioHardening background playback muted for` line of the run.
- **Can't check yet:**
  - SDK 35 with an unknown heading set;
  - with headings out of order;
  - with no run player;
  - without the phone time;
  - without the dumps;
  - with a dropped players line;
  - with a dropped run line about a mute;
  - SDK 34;
  - SDK 24 to 36 with no dump: no value says "n/a" and none reads Pass.
- **Pass at SDK 35:** a complete, unmuted pair of the right moment. Without it, a reader that always says Can't check yet would pass the cases.
- **SDK 37 unchanged:**
  - each existing real-dump case and each Hardening case run raw and filtered, with the same three result rows;
  - the existing 162 cases unchanged.
- **Filter:**
  - names planted on every line kind of the real d1 to d4 and of the form B fixtures (`com.example.private.healthapp`, `ZaloChat`, `Jane's AirPods`, `00:11:22:33:44:55`): none is in the filtered text, in `read`, in `inspect` or in the `dump` summary;
  - an unknown line is dropped and counted;
  - every Fail case still fails after the filter;
  - `dump` writes only `--out` (the temporary folder holds one file), refuses an existing `--out`, and leaves no file when the stub adb fails.
- **Serial:**
  - `usb-serial` and the shared parser over zero, one, two, one-unauthorised, one-offline, emulator-plus-phone and TCP-plus-phone listings;
  - a planted serial is in no output, no file and no reason of `sample`, `dump`, `inspect` or `read`;
  - a terminal standard output is refused.
- **trial.md:**
  - no `adb -d` in the file;
  - every `adb` in sections 3 and the first phone run goes through `qn_adb`, except its definition;
  - no line of those sections matches the denylist: `settings put`, `svc `, `cmd connectivity`, `set_dnd`, `--set`, `logcat -G`, `locksettings`, `cmd appops set`, `setprop`, `pm grant`, `pm revoke`, `cmd power`, `input keyevent`, `wm dismiss-keyguard`, `deviceidle whitelist +`;
  - the settings table has its four columns, and every row's setter is the Owner;
  - the fades sentence of 804c68e is gone.
- **Leftovers:**
  - no `track` before W0;
  - a second `banned uids:` heading;
  - headings in the wrong order (form A and form B);
  - `events_dropped` missing, `null`, text, bool or 1.5 in sample A and in sample B.
- **Runner:** a skipped case makes it exit 1 with no OK line. With case names as arguments, it runs only those, fails on a name that does not exist, and prints `TRIAL READER CASE OK <name>` for each, then `TRIAL READER NAMED CASES OK <k>`.

By hand, on the phone only: the first phone run (`trial.md`), which shows the real form of the Galaxy S21 Ultra.

## Implementation Phases

### Phase 1: Move and runner
**Tasks**:
- [ ] 1.1 `git mv` the three files to `probe/trial/`; set `READER=probe/trial/trial_read.py` in `trial.md`; update the links in `.dev/changes/probe-audio-service/` and `.dev/project.md` · check: `node .github/scripts/check-links.cjs`
- [ ] 1.2 Runner: fail on skipped cases; named-case mode with per-case lines · Test: `probe/trial/trial_read_test.py`

**Completion Criteria**: `python3 -I probe/trial/trial_read_test.py` prints `TRIAL READER CASES OK 162`; the link check passes.

### Phase 2: Hardening below 37
**Tasks**:
- [ ] 2.1 Form B in `Dump` (headings, order, logger titles, phone time), the full-log size per SDK, no "n/a", Can't check yet below 35 · Test: `probe/trial/trial_read_test.py`
- [ ] 2.2 The 15 focus line, the call/ring and faded-out lists, at every SDK from 35 · Test: `probe/trial/trial_read_test.py`

### Phase 3: Filter and serial
**Tasks**:
- [ ] 3.1 `filter_dump(text, phone_time, pid)` and format 1, read by `Dump`; raw-versus-filtered cases · Test: `probe/trial/trial_read_test.py`
- [ ] 3.2 `usb-serial`, the shared serial rule, `dump`, and `sample` without `-d`; adb behind one stub point · Test: `probe/trial/trial_read_test.py`

### Phase 4: Leftovers and trace report
**Tasks**:
- [ ] 4.1 `events_dropped` fix and the three reviewer cases · Test: `probe/trial/trial_read_test.py`
- [ ] 4.2 The trace report in `inspect` (fixed words and counts only) · Test: `probe/trial/trial_read_test.py`

### Phase 5: The guide
**Tasks**:
- [ ] 5.1 Rewrite `trial.md` sections 3 and 4 and the phone rows of section 5: `qn_adb`, the settings table, no setting-changing command, the statements, the volume read, the first phone run, the fades sentence, what Hardening reads below 17 · Test: `probe/trial/trial_read_test.py` (the `trial.md` checks)

## Risks and Mitigations
| Risk | Mitigation |
|------|------------|
| The Galaxy S21 Ultra prints other forms | Unrecognised forms read Can't check yet; the first phone run reports them before the hour |
| A silent mute with no trace on One UI | Stated as unknown; Heard stays; Q4 |
| The filter hides a mute | Every Fail case runs raw and filtered; a dropped run line about a mute reads Can't check yet |
| The serial leaks | Never in a file, a reason or a summary; `usb-serial` refuses a terminal; `trial.md` forbids `set -x` |

## Open Questions
- Q1 to Q8 of [proposal](proposal.md).
