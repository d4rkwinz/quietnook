# Tasks: probe-trial-reader-muting

## Progress: [0/10]

## 1. Move and runner

- [ ] 1.1 `git mv` `trial.md`, `trial_read.py` and `trial_read_test.py` from `.dev/changes/probe-audio-service/` to `probe/trial/` (Q1); set `READER=probe/trial/trial_read.py` and the cases path in `trial.md`; point the links of `.dev/changes/probe-audio-service/{proposal,blueprint,tasks,design}.md` and `specs/probe-audio/spec.md` to `../../../probe/trial/`; add `probe/trial/` and `python3 -I probe/trial/trial_read_test.py` (probe-only) to `.dev/project.md` · Test: `node .github/scripts/check-links.cjs` and `python3 -I probe/trial/trial_read_test.py` (162 cases)
- [ ] 1.2 Runner in `probe/trial/trial_read_test.py`: exit 1 with no OK line when a case is skipped; with case names as arguments run only those, fail on an unknown name, print `TRIAL READER CASE OK <name>` per case and `TRIAL READER NAMED CASES OK <k>` · Test: `probe/trial/trial_read_test.py` (`test_runner_refuses_a_skipped_case`, `test_runner_refuses_an_unknown_name`)

## 2. Hardening below Android 17

- [ ] 2.1 `probe/trial/trial_read.py`: form B in `Dump` (the headings of 15 and 16, their order, `Events log: playback activity as reported through PlayerBase`, the `phone time` line), the full hardening log at 20 lines on SDK 35 and 50 on 36 and above, no "n/a", Can't check yet below SDK 35 and without a device record; synthetic form B fixtures built from the AOSP forms and marked as such · Test: `probe/trial/trial_read_test.py`
- [ ] 2.2 `probe/trial/trial_read.py`: the 15 line `Focus request DENIED for uid:` of the run as a mute; the run piid in `muted player piids due to call/ring:` and the run uid in `faded out players piids:` as mutes at SDK 35 and 36 (at 37 and above per Q6) · Test: `probe/trial/trial_read_test.py`

## 3. Filter and serial

- [ ] 3.1 `probe/trial/trial_read.py`: `filter_dump` and the filtered format 1 (blueprint), read by `Dump` with the same rules; a dropped `players:` line, or a dropped run line about a mute, reads Can't check yet; every existing Hardening case and real-dump case also run filtered with the same rows · Test: `probe/trial/trial_read_test.py`
- [ ] 3.2 `probe/trial/trial_read.py`: one serial rule (`adb devices -l`, exactly one `usb:` line, state `device`), the `usb-serial` subcommand that refuses a terminal, `dump` (date and `dumpsys audio` into memory, filtered file only, mode `x`), `sample` without `-d`; every adb call behind one function the cases replace with a stub · Test: `probe/trial/trial_read_test.py`

## 4. Leftovers and trace report

- [ ] 4.1 `probe/trial/trial_read.py`: `events_dropped` that is not a whole number counts as a drop; cases for no `track` before W0, a second `banned uids:` heading, swapped headings (form A and B) and the unreadable `events_dropped` in A and in B · Test: `probe/trial/trial_read_test.py`
- [ ] 4.2 `probe/trial/trial_read.py`: the trace report in `inspect` and `--dumpsys-audio-mute`, fixed words and counts only · Test: `probe/trial/trial_read_test.py`

## 5. The guide

- [ ] 5.1 `probe/trial/trial.md` sections 3 and 4: `qn_adb` everywhere in place of `adb -d`, the settings table with the dropped settings and why, only read commands, the statements (no 60-minute trial below 17 before this merge, Can't check yet is not a pass, Android 15 and Samsung unknown), the volume read and compare, `dump` in 3.3 and 3.9, both dump arguments at every SDK, *Below SDK 37* in "What Hardening reads" with its AOSP citations, the reviewer's sentence on fades, dated revision notes · Test: `probe/trial/trial_read_test.py` (the `trial.md` checks)
- [ ] 5.2 `probe/trial/trial.md`: the first phone run section (3.1b, Q7) as the blueprint states it, and section 5's row `qn_adb` → `adb -e`; the emulator commands unchanged · Test: `probe/trial/trial_read_test.py` (`test_first_phone_run_section_is_complete`, the `trial.md` checks)

---

## Notes

- Q1 to Q8 of `proposal.md` are open. Q2 to Q7 change only rows of the settings table, a step of the first phone run, or which SDKs Q6 covers; they do not change the order of the tasks.
- No task runs adb, Gradle or an emulator. The first phone run is the Owner's, after the merge.
- The draft criteria are in `criteria.json` of this folder; the contract is proposed only after the proposal is approved.
