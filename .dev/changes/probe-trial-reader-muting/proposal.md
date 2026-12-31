# Proposal: Read muting below Android 17 and keep the phone untouched in the trial

**Status**: approved

## Summary

Correct the M0 trial guide and its reader before anything runs on the Owner's phone (Galaxy S21 Ultra, Android 15, API 35). At SDK 35 Hardening reads the mute traces that Android 15 prints, in its early and its late form, and needs the Owner's evidence from a hand mute for a Pass; every other SDK below 37 reads Can't check yet, and nothing reads "n/a". The audio dump is filtered as it is read. adb reaches one checked USB phone by its transport id. No agent changes a phone setting. The Owner listens twice during the hour. A short first phone run replaces the tool check. The three files move to `probe/trial/`.

Revised 2026-12-31 after the oracle's and the tester's reviews of f92abbc, the lead's decisions on Q1 to Q8 with scope cuts, and one capture on the API 35 AVD qn-probe-35 ([analysis](analysis.md)).

## Motivation

Today the Hardening row reads "n/a" below SDK 37, and "n/a" counts as Pass (`.dev/changes/probe-audio-service/trial_read.py:646-647`). So a run that Android silenced can read `RUN: Pass` on the Owner's phone. The oracle of PR 5 showed it at SDK 36, and on the real qn-probe-35 files today's reader prints `Hardening: Pass  n/a (SDK 35)`.

Android 15 still leaves traces of a mute in `dumpsys audio`:
- the run player's `mutedState:`;
- the mute events of the playback activity log;
- `call: muting`;
- the banned uids and the refused starts;
- three lists of silenced players;
- the `fading out player` line.

On qn-probe-35 a volume mute and an app-op mute both showed in the player line and in the activity log. The reader ignores all of this below 37, and cannot read an Android 15 dump: the headings differ, there is no `Current time` line, and Android 15 has two forms of the player and event lines.

The trial also has four other problems:
- It saves the whole system audio dump of a personal phone, which names other apps.
- It reaches the phone with `adb -d`.
- Agents change phone settings (airplane mode, Wi-Fi, Bluetooth, Do Not Disturb, volume, logcat buffers).
- Four small points of the last review have no case or fix.

## Requirements

### Problem Statement
On the Owner's Android 15 phone, a run that Android silenced can read Pass. The trial saves other apps' data, reaches the phone without naming it, and changes phone settings by agent.

### Target Users
- The Owner, who runs the trial on their phone.
- The dev, who reads what the first phone run teaches.
- The tester and the reviewer, who check the reader before any phone run.

### User Stories
1. As the Owner, I want the Hardening row to read the mute traces my phone's Android 15 prints, and to say Can't check yet where it cannot, so that a silenced run never reads Pass.
2. As the Owner, I want only the probe's own lines and the numbers of other players to reach a file, so that no other app's name leaves my phone.
3. As the Owner, I want every command to reach only the phone I named at run time, and never to change a setting of my phone, so that I set and restore every setting myself.
4. As the Owner, I want to listen twice during the hour without touching the phone, so that a silence the dump does not show can still fail the run.
5. As the dev, I want a short first phone run with a hand mute that reports which trace forms this phone prints, so that I learn whether this phone reports a mute before the hour is spent.
6. As the reviewer, I want the four leftover points of the last review closed by cases, so that a later edit cannot lose those rules unseen.

### Success Criteria
- [ ] Below SDK 37 the Hardening row never reads "n/a". At SDK 36, below 35 and without a device record it reads Can't check yet.
- [ ] At SDK 35, in the early and the late Android 15 form, any readable mute trace of the run in the dump after the run reads Fail:
  - the run player's `mutedState` other than `none`, or a word in neither list;
  - a mute event of a run piid with a source other than `none`;
  - `call: muting` of a run piid;
  - the run's uid banned;
  - a refused start;
  - a run piid in the call/ring, faded-out or awaiting list;
  - `fading out player` of a run piid.
- [ ] At SDK 35 a dump is an Android 15 dump by its five headings alone; early or late is read from any player line and decides no row, so a before dump with no player line pairs with any after dump. A dump that is not an Android 15 dump, a missing dump, swapped files, a dump with no run player, a run start pushed out of the activity log, a dump without a readable phone time or taken too early, an unread player or list line, a dropped run line about a mute, a refused focus request of the run that the dump before the install does not hold, any dropped hardening line of the run, and a missing or `no` `--hand-mute-seen` each read Can't check yet.
- [ ] At SDK 35, a complete, unmuted pair of dumps of the right moment, with `--hand-mute-seen yes`, reads Pass, first in the early form, then in the late form.
- [ ] At SDK 37 and above every old case passes unchanged, except two that assert the "n/a" rule and three `sample` cases that used `--target device`, which are rewritten. The three lists are not read there.
- [ ] `dump` writes only the filtered dump, with each kept line rebuilt from its matched parts. No other app's name, device name or address reaches the file or the terminal. Every unknown line is dropped and counted, and every SDK 35 mute that fails on the full dump also fails after the filter.
- [ ] Every phone step uses `adb -t` with an id `pick` read in the same run when `adb devices -l` lists only the one authorised USB phone, after checking its model and SDK against typed values. After each written replug, one `pick --compare` also checks the same install and no restart against values recorded after the install; any mismatch, a second device or `unauthorized` stops the run. No adb over Wi-Fi. The serial is in no file, no printed line and no reason. `adb -d` appears nowhere.
- [ ] Every `qn_adb` command in section 3 of `trial.md` is on the allowlist. One table lists every setting, set and restored by the Owner by hand.
- [ ] Heard takes two answers for minutes 20 and 40. A `no` reads Fail at every SDK, whatever the playback status was; a missing answer reads Can't check yet below 37 and changes nothing at 37.
- [ ] `trial.md` states the version condition, what Can't check yet means, what is unknown about Android 15 and Samsung, what the hand mute proves, the volume read and compare, and the alarm check.
- [ ] `trial.md` has a first phone run section in place of 3.1b, with its trace report run on two dumps. It says to type `--hand-mute-seen yes` only when the hand-mute report shows `run mute seen yes` with source `streamVolume`, that otherwise the hour cannot give a pass, and that the hour starts only after that report shows a recognised form, the run's player and the hand mute as a mute.
- [ ] In section 3 of `trial.md` every adb command is a `qn_adb` command or its definition; `shell date` is allowed only with a `+` format and `logcat -d` only without `-c`. Before the hour, the runner checks that no emulator runs and that the machine slot covers the run. Section 5 says how the raw Android 17 dump of the emulator is taken.
- [ ] The reviewer's leftovers are closed by cases and the fades sentence is corrected.
- [ ] The runner fails when a case is skipped, is an expected failure or an unexpected success, and reports named cases one by one.

### Constraints
- No app, engine, `probe/core`, CI, `.orpus/` or `.claude/` change; no new app permission (task brief).
- No agent runs a command that changes a phone setting, and nobody sets, changes or clears the phone's screen lock (task brief).
- No adb command, Gradle or emulator run while writing or checking the reader cases; at most one heavy Python run at a time (task brief).
- Public repository: no personal path, email, serial, session id or secret in files or commits. The phone is named only as "Galaxy S21 Ultra, Android 15", and neither the guide nor the reader holds a model code (task brief, `.dev/project.md` Git conventions).
- Standard-library Python, run as `python3 -I`; no reason quotes dump text — `.dev/changes/probe-audio-service/trial_read.py:1`, `:81-88`.
- Existing reader cases stay and pass; criteria are added, none weakened (task brief).

### Decisions (lead, 2026-12-31)
The Owner-facing ones (Q2 to Q5) still need the Owner's confirmation, with date and source, before the phone run (AGENTS.md).
- **Q1:** the files move to `probe/trial/`.
- **Q2:** Do Not Disturb is dropped. `zen_mode` is only read.
- **Q3:** Wi-Fi off stays, set by the Owner's hand.
- **Q4:** spot listening at about minutes 20 and 40, as two typed answers (`--heard-min20`, `--heard-min40`). `no` is Fail at every SDK. A missing answer is Can't check yet below SDK 37 and changes nothing at 37.
- **Q5:** the hand mute in the first phone run stays.
- **Q6:** the call/ring, faded-out and awaiting lists are judged at SDK 35 only. The rules of SDK 37 stay as they are.
- **Q7:** the first phone run replaces 3.1b.
- **Q8:** `probe-audio-service` is archived later, in the process PR, not here. That PR also fixes the command path at old `trial.md:91` and removes the old scenario "Below Android 17 a mute is not judged".
- **Replug pick (Atlas, with the lead):** exactly one new `pick` per replug the guide writes, only after the Owner confirms that the cable is in and the phone is unlocked, with the first pick's checks plus the same install (`lastUpdateTime`) and no restart (`boot_count`, uptime), recorded after the install. Any mismatch, a second device or `unauthorized` stops the run with no retry. The replug order is: plug in without waking the screen, wait 5 s, the Owner unlocks and confirms, `pick --compare`, sample B, listen, the dump. The unlock comes after W1, so it changes no row.

Scope cuts:
- SDK 35 only below 37.
- The filter knows the Android 15 forms only; Android 17 dumps stay raw.
- No Fail rule for `Focus request DENIED` and no full-log wait at SDK 35.
- No `--dumpsys-audio-mute`: `inspect` runs twice.
- No repetition of the 43 old breaks.

### Open Questions
- **Which Android 15 base does the phone use?** One UI 7 may sit on AP3A, AP4A or BP1A. The Owner can read it in Settings, About phone, Software information, Build number, without adb. The reader accepts both AOSP forms; a third form reads Can't check yet.
- **Owner's confirmation** of Q2 to Q5 and of the final settings table (O4 named Do Not Disturb).

## Scope

### In Scope
- Move `trial.md`, `trial_read.py` and `trial_read_test.py` to `probe/trial/`; fix the links, and the link to `criteria.json` at old `trial.md:102`.
- Reader:
  - the Android 15 forms at SDK 35;
  - no "n/a";
  - the three lists and the fade line at SDK 35;
  - `--hand-mute-seen`;
  - Heard at minutes 20 and 40;
  - `pick`, `dump`, `sample --transport`;
  - the `events_dropped` fix;
  - the trace report in `inspect`.
- Cases: every new rule, the five rewritten old cases, the filter and transport cases, checks of `trial.md` itself, and a stricter runner.
- `trial.md`: `qn_adb` by transport id; the allowlist; the settings table; the statements; the volume read and compare; the alarm check; spot listening; the first phone run; the fades sentence; what Hardening reads at SDK 35, with its sources.
- `.dev/project.md`: `probe/trial/` and the probe-only reader-cases command.

### Out of Scope
- The app, the engine, `probe/core`, CI files, `.orpus/` and `.claude/`.
- Separate change: run the reader cases in CI.
- A filter for Android 17 dumps; judging SDK 36 or below 35.
- A recorder, a microphone capture or any new app permission.
- A deliberate app-op mute on the phone.
- Archiving `probe-audio-service` (Q8).

### The reader fix dcf83b6
Contract rev 4 of `probe-audio-service` did not list one change of the reader. Commit dcf83b6 ("fix(probe): read the device record without a time") takes the export's `device` record, which the engine writes without `t`, as time 0 (`.dev/changes/probe-audio-service/trial_read.py:125-128`). Before it, Hardening read "no device record" on every real export. It turns Can't check yet into a judgement and never turns Fail into Pass (the oracle of PR 5 checked this). This change keeps it. A case already holds it: the fixture writes the device line without `t` (`trial_read_test.py`, `run()`).

## Affected Areas

| Area | Impact |
|------|--------|
| `probe/trial/trial_read.py` (moved) | Android 15 forms, filter, transport id, no "n/a", Heard, hand-mute evidence, leftovers |
| `probe/trial/trial_read_test.py` (moved) | Five old cases rewritten; new cases; a stricter runner |
| `probe/trial/trial.md` (moved) | Phone steps, allowlist, settings table, first phone run, statements |
| `.dev/changes/probe-audio-service/*.md`, `specs/probe-audio/spec.md` | Links point to `probe/trial/` |
| `.dev/project.md` | Key Directories and the reader-cases command |

## Dependencies
- PR 5 merged (main 8cd424f).
- For the phone run: the Owner's confirmation of Q2 to Q5 and of the final settings table, and Q10 of `probe-audio-service`. Q8 of `probe-audio-service` was answered on 2026-12-31 (trial.md 3.1).

## Risks

| Risk | Mitigation |
|------|------------|
| No dump of an Android 15 phone or a Samsung device has been read; One UI may print a third form | Any other form reads Can't check yet, never Pass. The first phone run reports the form before the hour |
| Samsung may silence the probe with no trace in `dumpsys audio` | Stated in `trial.md` as unknown. Heard at four moments. A kill or freeze still fails Survival or Continuity |
| The mute reporter does not work on this phone, so `mutedState` stays `none` | No Pass without `--hand-mute-seen yes`, which the hand mute of the first phone run must show |
| The filter drops a line that showed a mute | Every SDK 35 Fail fixture also fails after `dump`. An unread player line, or a dropped run line about a mute, reads Can't check yet |
| A replug gives a new transport id | One `pick --compare` per written replug, after the Owner confirms the cable and the unlock, with the model, SDK, install time, boot count and uptime checks; any mismatch or other failure stops the run |
| The phone time comes from `date` just before the dump | It can only make the dump look earlier, so the time rule errs to Can't check yet, never to Pass |

## Decision Rationale (WHY)

### Why read the Android 15 traces, filter at capture, and need the hand-mute evidence?

**Context:** On SDK 35, "n/a" reads Pass. Android 15 prints the traces of a mute, in two forms, in a dump that names other apps.

**Decision:**
- Judge SDK 35 from a filtered dump in either Android 15 form, with the same mute traces as at 37 plus the three lists and the fade line.
- Capture through `dump`, which runs adb itself, keeps the dump in memory and writes only lines rebuilt from their matched parts.
- Require `--hand-mute-seen yes` for a Pass, typed from the first phone run.
- Read every other SDK below 37 as Can't check yet.

**Alternatives:**
- A filter in a shell pipeline: not chosen; a pipeline mistake can still write the raw text.
- One parser for raw and filtered Android 15 text: not chosen; at SDK 35 the trial never makes a raw file, and a separate reader for format 1 keeps the SDK 37 code untouched.
- Pass only with an `event:muted updated source:` line of the run in the hour's own dump (oracle B2): not chosen. On qn-probe-35 a normal start logs no such line, so every healthy hour would read Can't check yet. The hand mute shows the same reporter at work, on this phone, before the hour.
- A filter for Android 17 too: cut; the phone is SDK 35 and the AVD dumps hold no personal data.
- `dumpsys media.audio_flinger` as a second source: not chosen; its form is unverified on any phone.

**Trade-offs:** The reader becomes the only tool that touches the phone's dump. The late form rests on AOSP source alone, and the early form on AOSP and one AVD, until the first phone run shows the phone's own form.

### Why a transport id and an allowlist?

**Context:** A serial leaks through adb's own errors and Python's exception text. A denylist of setting commands always misses one.

**Decision:** `adb -t <id>`, with the id read by `pick` in the same run from the one authorised USB phone, and the model and SDK checked against typed values. adb's errors then name the id, not the serial. Agents may run only commands on an allowlist.

**Alternatives:** `adb -s` with a terminal refusal and a `set -x` ban (f92abbc): dropped as weaker and longer.

**Trade-offs:** A replug gives a new id, so `pick --compare` runs once after each written replug and checks, against values recorded after the install, that it is the same phone, the same install and no restart.
