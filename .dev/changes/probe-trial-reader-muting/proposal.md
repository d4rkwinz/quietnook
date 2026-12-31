# Proposal: Read muting below Android 17 and keep the phone untouched in the trial

**Status**: draft

## Summary

Correct the M0 trial guide and its reader before anything runs on the Owner's phone (Galaxy S21 Ultra, Android 15, API 35). Hardening no longer reads "n/a" below SDK 37: it reads the mute traces that Android 15 and 16 print, and reads Can't check yet where it cannot. The audio dump is filtered as it is read, adb reaches one USB phone by a serial that is never written, no agent changes a phone setting, and a short first phone run comes first. The three files move to `probe/trial/`.

## Motivation

Today the Hardening row reads "n/a" below SDK 37, and "n/a" counts as Pass (`.dev/changes/probe-audio-service/trial_read.py:646-647`). So a run that Android silenced can read `RUN: Pass` on the Owner's phone. The oracle of PR 5 showed it: with SDK 36, a dump that shows the probe muted still reads `RUN: Pass`.

Android 15 and 16 still leave traces of a mute in `dumpsys audio`. The player line with `mutedState:`, the mute events of the playback activity log, `call: muting`, the banned uids and the refused starts are printed in the same text as on Android 17 (AOSP `android-15.0.0_r36` and `android-16.0.0_r4`, cited in [analysis](analysis.md)). The reader ignores them below 37. It also cannot read the 15 and 16 dump: the headings differ, and there is no `Current time` line.

The trial also has four other problems:
- It saves the whole system audio dump of a personal phone, which names other apps.
- It reaches the phone with `adb -d`.
- Agents change phone settings (airplane mode, Wi-Fi, Bluetooth, Do Not Disturb, volume, logcat buffers).
- Four small points of the last review have no case or fix.

## Requirements

### Problem Statement
On the Owner's Android 15 phone, a run that Android silenced can read Pass, and the trial saves other apps' data, reaches the phone without naming it, and changes phone settings by agent.

### Target Users
The Owner, who runs the trial on their phone; the dev, who reads what the first phone run teaches; the tester and the reviewer, who check the reader before any phone run.

### User Stories
1. As the Owner, I want the Hardening row to read the mute traces my phone's Android version prints, and to say Can't check yet where it cannot, so that a silenced run never reads Pass.
2. As the Owner, I want only the probe's own lines of the system audio dump to reach a file or a terminal, so that no other app's name leaves my phone.
3. As the Owner, I want every command to reach exactly one USB phone by a serial that is never written down, and never to change a setting of my phone, so that I set and restore every setting myself.
4. As the dev, I want a short first phone run that collects which trace forms this phone prints, so that I learn whether this phone leaves muting traces before the hour is spent.
5. As the reviewer, I want the four leftover points of the last review closed by cases, so that a later edit cannot lose those rules unseen.

### Success Criteria
- [ ] Below SDK 37 the Hardening row never reads "n/a" and never reads Pass without both dumps.
- [ ] At SDK 35 and 36, a readable mute trace of the run in the dump after the run reads Fail: the run player's `mutedState` other than `none`, a mute event of a run player with a source other than `none`, `call: muting` of a run player, the run's uid in `banned uids:`, a refused start of a run player, a run piid in `muted player piids due to call/ring:`, the run's uid in `faded out players piids:`, and on 16 a new `AudioHardening` line of the run that reports a step taken (on 15 a new `Focus request DENIED` line of the run's uid).
- [ ] At SDK 35 and 36, a dump in a form the reader does not recognise, a dump with no player of the run, or a dump without a readable phone time reads Can't check yet. Below SDK 35 Hardening reads Can't check yet.
- [ ] At SDK 35 and 36, a complete, unmuted pair of dumps of the right moment reads Pass.
- [ ] At SDK 37 and above, the rows of every existing case and of the real qn-probe-37 dumps are unchanged, read raw and read after the filter.
- [ ] The dump command writes only the filtered dump. It keeps no line that names another app, drops each line in a form it does not know, and reports each dropped line as a count without its text.
- [ ] Every mute trace that fails Hardening on a raw dump still fails it after the filter.
- [ ] `adb -d` appears nowhere in `trial.md` or the reader. Every phone step reaches the phone with `adb -s` and a serial read at run time. It refuses to go on unless exactly one USB phone is attached and authorised. The serial is never in a file, a report or a printed line. The emulator commands are unchanged.
- [ ] No phone step of `trial.md` holds a command that changes a setting. One table lists every setting the trial needs: the value, why it is needed, the Owner sets it by hand, and how to put it back.
- [ ] `trial.md` states that the 60-minute trial must not run below Android 17 before this change is merged, and that a Hardening row at Can't check yet means the trial is not a pass.
- [ ] `trial.md` tells the runner to read and record the media volume and to compare it with the level agreed with the Owner. Only the Owner sets the volume, by hand.
- [ ] `trial.md` has a first phone run section: what it proves, its exact duration, the volume, what the Owner does, and the trace report it collects.
- [ ] The reviewer's leftovers are closed:
  - Each of these reads Can't check yet in a case: no `track` record before W0, a second `banned uids:` heading, and the headings in the wrong order.
  - An `events_dropped` value in a sample that is not a whole number leaves Window at Can't check yet.
  - The sentence on fades is corrected.
- [ ] The 162 existing cases still pass. The case runner fails when a case is skipped, and reports named cases one by one.

### Constraints
- No app, engine, `probe/core`, CI, `.orpus/` or `.claude/` change; no new app permission (task brief).
- No agent runs a command that changes a phone setting, and nobody sets, changes or clears the phone's screen lock (task brief).
- No adb command, Gradle or emulator run while writing or checking the reader cases; at most one heavy Python run at a time (task brief).
- Public repository: no personal path, email, serial, session id or secret in files or commits; the phone is named only as "Galaxy S21 Ultra, Android 15" (task brief, `.dev/project.md` Git conventions).
- Standard-library Python, run as `python3 -I`; no reason quotes dump text — `.dev/changes/probe-audio-service/trial_read.py:1`, `:81-88`.
- Existing reader cases stay and must pass; criteria are added, none weakened (task brief).

### Open Questions
- **Q1 Move the trial files to `probe/trial/`?** The brief recommends it, and I agree: archiving `probe-audio-service` would move `trial.md`, `trial_read.py` and `trial_read_test.py`, and break `$READER` and every link to them. The design assumes the move. The old folder's links are updated, and its `criteria.json` keeps the old paths as a record of the merged contract.
  - If no: every path in the new criteria, in `trial.md` and in the links stays under `.dev/changes/probe-audio-service/`, and that change must not be archived until this one is.
- **Q2 Do Not Disturb.** The Owner agreed to it under O4 (`.dev/changes/probe-audio-service/proposal.md:67`). I recommend dropping it:
  - Airplane mode already keeps calls and messages out.
  - Do Not Disturb can itself silence media under the Owner's own Do Not Disturb rules. [Inferred]: zen mode applies an app-op restriction to playback; I did not read `ZenModeHelper` at a tag.
  - It also cannot be set back to a schedule by hand (`.dev/changes/probe-audio-service/trial.md:175`).

  Keep or drop?
  - If keep: it is a row of the settings table, set and reset by the Owner by hand, and the trial adds a step: the Owner checks that media is allowed in their Do Not Disturb settings.
- **Q3 Wi-Fi off.** Also in O4. I recommend keeping it: Wi-Fi can bring network time, which the clock rule of the sheet would then flag. Keep?
- **Q4 Spot listening during the hour.** The dump can show that Android did not mute the player in its own record, but never that sound came out of the speaker. The only way I found that needs no new app permission and no app change is the Owner's own ears: the Owner listens, without touching the phone, at minutes 20 and 40 of the window, and the reader takes two more typed answers into Heard. A read-only per-track volume from `dumpsys media.audio_flinger` might also show a mute at the mixer. Its form is not verified on any phone, and it would need its own filter, so it is not in this change. Add spot listening?
  - If yes: Heard gains `--heard-during` (yes/no, twice), with the same Fail and Can't check yet rules as the two answers of today, and new cases.
- **Q5 Owner's hand mute in the first phone run.** To learn whether this phone reports a real mute at all, the first phone run has one optional step: the Owner presses the volume keys down to 0 for 10 s and back to the agreed level, by hand. This is a hand change of the volume the Owner already sets; it is not an app-op change. Keep this step?
  - If no: the first run shows only the forms of an unmuted run, and the first real mute evidence on this phone is a Fail of the hour.
- **Q6 Two lists that are new to the reader.** The design fails Hardening at every SDK when a run piid is in `muted player piids due to call/ring:`, or the run's uid is in `faded out players piids:`. Both lists show a player Android silenced. This is stricter at SDK 37 too; on the real qn-probe-37 dumps both lists are empty, so their rows do not change. Keep at every SDK, or below 37 only?
- **Q7 The first phone run replaces the tool check of 3.1b.** It does all that 3.1b does and adds the trace report. Replace 3.1b, or keep both?
- **Q8 Archive order.** `probe-audio-service` is merged but not archived, and its spec still states "Below Android 17 a mute is not judged". This change states the opposite as new requirements, in the domain `probe-trial`. When both are archived, that old scenario must be removed from `.dev/specs/probe-audio/spec.md`. Archive `probe-audio-service` first, then this change with a REMOVED note?

## Scope

### In Scope

- Move `trial.md`, `trial_read.py` and `trial_read_test.py` to `probe/trial/` (Q1), and fix the links to them.
- Reader: a second dump form for SDK 35 and 36; no "n/a"; the two lists of Q6; the `dump` subcommand that filters as it reads; the `usb-serial` subcommand and the serial rule in `sample` and `dump`; the `events_dropped` fix; a phone-time line for dumps without `Current time`; a trace report in `inspect`.
- Cases: every new rule, the reviewer's three behaviours, the filter and serial cases, checks of `trial.md` itself; a runner that fails on a skipped case and reports named cases.
- `trial.md`: `qn_adb` in place of `adb -d`; the settings table; no setting-changing command; the statements on Android 17 and on Can't check yet; the volume read and compare; the first phone run; the fades sentence; what Hardening reads below 17, with its sources and what is unknown.
- `.dev/project.md`: `probe/trial/` and the probe-only reader-cases command.
- Name dcf83b6 in this proposal (below).

### Out of Scope

- The app, the engine, `probe/core`, CI files, `.orpus/` and `.claude/`.
- Separate change: run the reader cases in CI.
- A recorder, a microphone capture or any new app permission.
- A deliberate mute through app-ops on the phone.
- The rows other than Hardening, Window (`events_dropped`) and the volume step, which stay as written.

### The reader fix dcf83b6

Contract rev 4 of `probe-audio-service` did not list one change of the reader: commit dcf83b6 ("fix(probe): read the device record without a time") takes the export's `device` record, which the engine writes without `t`, as time 0 (`.dev/changes/probe-audio-service/trial_read.py:125-128`). Before it, Hardening read "no device record" on every real export. It turns Can't check yet into a judgement and never turns Fail into Pass (the oracle of PR 5 checked this). This change keeps it, and a case already holds it: the fixture writes the device line without `t` (`trial_read_test.py`, `run()`).

## Affected Areas

| Area | Impact |
|------|--------|
| `probe/trial/trial_read.py` (moved) | New dump form, filter, serial rule, no "n/a", leftovers |
| `probe/trial/trial_read_test.py` (moved) | New cases; runner refuses skips and reports named cases |
| `probe/trial/trial.md` (moved) | Phone steps, settings table, first phone run, statements |
| `.dev/changes/probe-audio-service/*.md`, `specs/probe-audio/spec.md` | Links point to `probe/trial/` |
| `.dev/project.md` | Key Directories and the reader-cases command |

## Dependencies

- PR 5 merged (main 8cd424f).
- For the phone run: the Owner's answers to Q2 to Q5, and Q8 and Q10 of `probe-audio-service`.

## Risks

| Risk | Mitigation |
|------|------------|
| No dump of Android 15 or of a Samsung phone exists; One UI may print other headings or forms | Any unrecognised form reads Can't check yet, never Pass. The first phone run reports which forms are there, before the hour |
| Samsung may silence the probe in a way that leaves no trace in `dumpsys audio` | Stated in `trial.md` as unknown; the Heard answers stay. Q4 adds spot listening. A silent kill or freeze still fails Survival or Continuity |
| The filter drops a line that showed a mute | Every Fail case runs on the raw dump and on the filtered dump, and must fail on both. A run line the filter does not keep and that mentions a mute, a ban or a fade reads Can't check yet |
| The serial leaks through a shell trace (`set -x`) or a bare `usb-serial` run | `usb-serial` refuses to print to a terminal; `trial.md` forbids `set -x` in the phone steps |
| The phone time of 15 and 16 comes from `date` just before the dump, not from the dump | It is taken before `dumpsys audio`, so it can only make the dump look earlier: the time rule errs to Can't check yet, never to Pass |
| A filtered dump line number differs from the raw one | Reasons name the line of the filtered file, which is the file the Owner has |

## Decision Rationale (WHY)

### Why read the AOSP traces, filter at capture, and keep the reader's rules?

**Context:** On SDK 35 "n/a" reads Pass. The traces of a mute exist on 15 and 16 in the same text as on 17. But the trial saves a raw dump that names other apps, and the reader cannot parse the 15 and 16 headings.

**Decision:** Add a second dump form (headings and logger titles of 15 and 16) to the same parser. Judge the same mute traces at every SDK from 35, and read Can't check yet below 35 or for an unrecognised form. Capture through a `dump` subcommand of the reader: it runs adb itself, keeps the dump in memory, and writes only a projection. The projection keeps the probe's lines word for word, and for other players and log lines only fixed words and numbers. Each line in a form it does not know is dropped and counted. The parser reads the projection with the same rules, so raw and filtered dumps give the same rows.

**Alternatives:**
- A filter in the shell (`dumpsys audio | python3 … filter > file`): not chosen, because a pipeline mistake can still write the raw text, and it needs a separate time read.
- A separate parser for filtered files: not chosen, because the existing 162 cases would then test a parser the phone never uses.
- `dumpsys media.audio_flinger` as a second source: not chosen now (Q4), because its form is unverified on any phone.
- Keep "n/a" and forbid the trial below 17: not chosen, because the Owner's phone is on 15.

**Trade-offs:** The reader becomes the only tool that touches the phone's dump, so it carries adb calls for `sample`, `dump` and `usb-serial`. The 15 and 16 forms rest on AOSP source alone until the first phone run shows the real form.
