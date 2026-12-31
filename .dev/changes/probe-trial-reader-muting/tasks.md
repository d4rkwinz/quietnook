# Tasks: probe-trial-reader-muting

## Progress: [11/11]

## 1. Move and runner

- [x] 1.1 `git mv` `trial.md`, `trial_read.py` and `trial_read_test.py` from `.dev/changes/probe-audio-service/` to `probe/trial/` (Q1). Set `READER=probe/trial/trial_read.py` and the cases path in `trial.md`, and fix its link to `criteria.json` (old line 102). Point the links of `.dev/changes/probe-audio-service/{proposal,blueprint,tasks,design}.md` and `specs/probe-audio/spec.md` to `../../../probe/trial/`; leave its `criteria.json` and the command path at old `trial.md:91` to the archive PR (Q8). Add `probe/trial/` and `python3 -I probe/trial/trial_read_test.py` (probe-only) to `.dev/project.md` · Test: `node .github/scripts/check-links.cjs` and `python3 -I probe/trial/trial_read_test.py` (162 cases)
- [x] 1.2 Runner in `probe/trial/trial_read_test.py`: exit 1 with no OK line on a skipped case, an expected failure or an unexpected success; with case names as arguments run only those, fail on an unknown name, print `TRIAL READER CASE OK <name>` per case and `TRIAL READER NAMED CASES OK <k>` · Test: `probe/trial/trial_read_test.py` (criterion `runner`)

## 2. Hardening at SDK 35

- [x] 2.1 `probe/trial/trial_read.py`: read format 1 (blueprint) in a new class beside `Dump`; an Android 15 dump by its five headings alone, early or late from any player line as information only; the SDK 35 Fail and Can't check yet rules, the early form first, with the dump before the install deciding only the swapped-files check; Can't check yet at SDK 36, below 35 and without a device record, never "n/a". Rename `test_good_run_below_sdk_37_reads_na_without_dumpsys` to `test_good_run_at_sdk_36_cannot_pass_hardening`, and rewrite `test_sdk_28_survival_cannot_pass` in place to expect Hardening Can't check yet. Early fixtures reduced from the qn-probe-35 dumps, with other apps' names removed; the main before dump has no player line; late fixtures synthetic from `android-15.0.0_r36`, marked as such · Test: criteria `sdk35-muted-run-fails`, `sdk35-cannot-pass`, `sdk35-unmuted-run-passes`, `sdk37-unchanged`
- [x] 2.2 `probe/trial/trial_read.py`: `--hand-mute-seen yes|no` (Pass at SDK 35 needs `yes`; not read at 37); `--heard-min20` and `--heard-min40` in Heard; the old line 11 rule of the guide on typed inputs · Test: criteria `heard-during`, `sdk35-cannot-pass`

## 3. Filter and transport

- [x] 3.1 `probe/trial/trial_read.py`: `filter_dump(text, phone_time, pid)` for the Android 15 forms, every kept line rebuilt from its matched parts, one blank line per section, the `dropped:` counts with the run's numbers read after the log time, lines outside the read sections counted only, `form: android15` and `form: unknown`; `dump --transport --out [--pid]` with mode `x` and nothing written on failure · Test: criteria `filter-leaks-no-other-app`, `filter-keeps-mutes-and-fails-closed`
- [x] 3.2 `probe/trial/trial_read.py`: `adb_run` as the one adb entry, decoding with replacement; `pick --model --sdk` with exactly one entry; `pick --record` of the start values (`lastUpdateTime`, `boot_count`, uptime, the Mac's time) and `pick --compare` after a replug; `sample --transport`; reasons with the step and the kind of error only · Test: criterion `phone-by-transport-id`. The three old `sample` cases and their `sample_main` helper are rewritten in place from `--target device` to `--transport 7` with `adb_run` stubbed, since `-d` is gone (contract rev 3)

## 4. Leftovers and trace report

- [x] 4.1 `probe/trial/trial_read.py`: `events_dropped` that is not a whole number leaves Window at Can't check yet; cases for no `track` before W0, a second `banned uids:` heading, and swapped headings in both forms · Test: criterion `reviewer-leftovers`
- [x] 4.2 `probe/trial/trial_read.py`: the trace report in `inspect`, `trace:` lines only, no maker, model or run id · Test: criterion `first-phone-run-report`

## 5. The guide

- [x] 5.1 `probe/trial/trial.md` section 3: `pick` and `qn_adb` by transport id; `pick --record` after the install; 3.8 in the order replug, wait 5 s, the Owner unlocks and confirms, `pick --compare`, sample B, listen, the dump; the 3.1 unplug check without the adb-while-locked question; no adb over Wi-Fi; before the hour starts, check that no emulator is running and that the machine slot covers the whole run, because a second device during the replug stops the run (lead, 2026-12-31); no bare `adb` in section 3, only `qn_adb` and its definition; only allowed commands, with `shell date` only with a `+` format and `logcat -d` without `-c`; the settings table with Wi-Fi and Auto Blocker rows, the screen lock sentence, the dropped settings with why, `zen_mode` read only, the alarm check, the Owner's consent; the volume read and compare; spot listening at minutes 20 and 40; `dump` in 3.3 and 3.9 · Test: criteria `guide-phone-steps`, `guide-statements`
- [x] 5.2 `probe/trial/trial.md` section 3.1b: the first phone run in place of the tool check (Q7), with the hand mute, `pick --record` after the install, the replug in the order of 3.8 with `pick --compare`, and `inspect` run twice; what it decides: type `--hand-mute-seen yes` only when the hand-mute report shows `run mute seen yes` with source `streamVolume`, otherwise the hour cannot give a pass, and the hour starts only after the report shows a recognised form, the run's player and the hand mute as a mute · Test: criterion `first-phone-run-report`
- [x] 5.3 `probe/trial/trial.md` sections 4 and 5: the statements; *At SDK 35* in "What Hardening reads", with AOSP file and tag per trace; the fades sentence; the `read` line with all arguments; the `qn_adb` → `adb -e` row; one line in section 5 on taking the raw Android 17 dump of the emulator with `adb -e shell dumpsys audio`, for the AVD rehearsal only; dated revision notes; emulator commands unchanged · Test: criteria `guide-statements`, `reviewer-leftovers`, `trial-guide-judged`

---

## Notes

- The lead decided Q1 to Q8 on 2026-12-31. Atlas allowed one `pick --compare` per written replug on 2026-12-31, and the lead accepted the replug order the same day. The Owner still confirms Q2 to Q5 and the final settings table before the phone run.
- No task runs adb, Gradle or an emulator. The first phone run is the Owner's, after the merge.
- The draft criteria are in `criteria.json` of this folder; the contract is proposed only after the proposal is approved.
