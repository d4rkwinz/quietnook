# Delta for Probe Trial

## ADDED Requirements

### Requirement: Hardening reads the Android 15 traces at SDK 35
The system SHALL judge Hardening at SDK 35 from the two filtered dumps, before the install and after the run. A dump SHALL be an Android 15 dump when these five headings each appear once, in this order: `Events log: Hardening enforcement`, `players:`, `banned uids:`, `Events log: playback activity as reported through PlayerBase`, and the end marker `allowed capture policies:`. Its player and event lines may be in either Android 15 form:
- the early form of AOSP `android-15.0.0_r1` to `r14` and `r24`: `deviceId:`, `appOps`, `new player` without `package:`. This is the main form; qn-probe-35 prints it.
- the late form of `r20` and `r36`: `deviceIds:`, `opPlayAudio`, `portVolume`, `opControlAudio`, `new player` with `package:`.

Early or late SHALL be read from any player line, of any process, and SHALL be information for the trace report only: it decides no row. A dump with no player line, such as a dump before the install, is an Android 15 dump of no known form.

A readable mute trace of the run in the dump after the run SHALL give Fail, before any reason to wait. Pass SHALL need:
- both dumps Android 15 dumps;
- the run player listed with `mutedState:none`;
- no mute trace of the run;
- the dump after the run of the end of the window, by its phone time;
- the typed answer `--hand-mute-seen yes`.

#### Scenario: A muted run in the early form fails
- WHEN the device record says SDK 35, and the dump after the run, in the early form, shows any of these:
  - the run player with `mutedState:streamVolume` or `mutedState:appOps`;
  - a mute event of a run player with a source other than `none`, also after a later `source:none`;
  - `call: muting` of a run player;
  - the run's uid in `banned uids:`;
  - a refused start of a run player.
- THEN Hardening reads Fail and the run reads `RUN: Fail`

#### Scenario: An unknown mute word of the run fails
- WHEN the run player's `mutedState:` or a run player's mute event `source:` holds a word that is in neither Android 15 list
- THEN Hardening reads Fail

#### Scenario: A muted run in the late form fails
- WHEN the device record says SDK 35, and the dump after the run is in the late form and shows the run player with `mutedState:opPlayAudio`
- THEN Hardening reads Fail

#### Scenario: An unmuted run in the early form passes
- WHEN the device record says SDK 35, both filtered dumps are Android 15 dumps, the dump before the install has no player line at all, the dump after the run is in the early form, lists the run player with `mutedState:none` and is of the end of the window by its phone time, no mute trace of the run is in either dump, and `--hand-mute-seen yes` is given
- THEN Hardening reads Pass

#### Scenario: A before dump with players of other processes changes nothing
- WHEN the same run is read with the dump before the install reduced from the real qn-probe-35 one, which lists two players of other processes
- THEN Hardening reads Pass

#### Scenario: A hardening line already in the dump before the install is not new
- WHEN the same refused focus request (`Focus request DENIED`) of the run's uid is in both dumps, and nothing else of the run is wrong
- THEN Hardening reads Pass

#### Scenario: An unmuted run in the late form passes
- WHEN the same holds for two dumps in the late form
- THEN Hardening reads Pass

### Requirement: Three lists and the fade-out event are read at SDK 35 only
At SDK 35 the system SHALL fail Hardening when the dump after the run shows any of these:
- a run piid in `muted player piids due to call/ring:`;
- a run piid in `faded out players piids:`;
- a run piid in `muted players (piids) awaiting device connection:`;
- a `fading out player piid:` line of a run piid.

At SDK 37 and above these lists and lines SHALL NOT be read, so the rules of SDK 37 stay as they are.

#### Scenario: A run player silenced by a call, a fade or a device wait fails at SDK 35
- WHEN the device record says SDK 35 and the dump after the run lists a run piid in one of the three lists, or holds a `fading out player piid:` line of a run piid
- THEN Hardening reads Fail

#### Scenario: The lists are not read at SDK 37
- WHEN the device record says SDK 37 and a dump lists a run piid in `muted player piids due to call/ring:`
- THEN Hardening reads what it read before this change

### Requirement: Below SDK 37 nothing reads Pass without the Android 15 evidence
The system SHALL never print "n/a" for Hardening. At SDK 35 it SHALL read Can't check yet in any of these cases:
- a dump is missing, empty, not a filtered file, or not an Android 15 dump (the five headings not each there once, in order);
- the two dumps are the same;
- the dump after the run lists no player of the run;
- the dump before the install already shows the run's pid, so the files may be swapped;
- the activity log of the dump after the run no longer holds the `new player` line of a listed run player;
- the dump after the run has no readable phone time, or was taken before the window ended;
- in the dump after the run, a `players:` line or a list line could not be read for its numbers, or the activity log does not end at `allowed capture policies:` (as after a blank line inside it);
- in a read section of the dump after the run, a dropped line of the run mentions a mute, a ban or a fade;
- a refused focus request of the run's uid is in the dump after the run and not in the dump before the install;
- the dump after the run dropped a hardening line of the run (one that names the package, the run's uid or its pid), also when the dump before the install holds the same line;
- `--hand-mute-seen` is missing or `no`.

The dump before the install is taken without the run's pid. Its lines decide no Fail and no wait, except the swapped-files check above.

At SDK 36, below SDK 35, and without a device record, Hardening SHALL read Can't check yet.

#### Scenario: No trace that could show muting cannot pass
- WHEN the device record says SDK 35 and any of the cases above holds, with no readable mute of the run
- THEN Hardening reads Can't check yet, and the run is not a pass

#### Scenario: Without the hand-mute evidence an unmuted run cannot pass
- WHEN an unmuted run at SDK 35 is read without `--hand-mute-seen`, or with `--hand-mute-seen no`
- THEN Hardening reads Can't check yet

#### Scenario: Other SDKs below 37 cannot pass
- WHEN the device record says SDK 36, 34, 29 or 24, or there is no device record, with or without dumps
- THEN Hardening reads Can't check yet, and no row value contains "n/a"

### Requirement: Android 17 behaviour is unchanged
At SDK 37 and above the system SHALL keep every rule of contract rev 4 of `probe-audio-service`, except the stricter Window rule for an unreadable `events_dropped` below, and SHALL read raw dumps as it does today. The old cases SHALL stay unchanged, except five. Two are rewritten because they assert the "n/a" rule:
- `test_good_run_below_sdk_37_reads_na_without_dumpsys` becomes `test_good_run_at_sdk_36_cannot_pass_hardening`;
- `test_sdk_28_survival_cannot_pass` is rewritten in place.

Three are rewritten in place because `sample --target device`, `adb -d` and the reader's old `adb` function are gone (contract rev 3): `test_sample_writes_its_file`, `test_failed_sample_leaves_no_file` and `test_sample_refuses_an_existing_out_before_any_adb_call` run `sample --transport 7` through their shared helper, with `adb_run` replaced by a stub, and the first asserts `-t 7` where it asserted `-d`. Every other assertion of the three stays.

#### Scenario: The old cases still pass
- WHEN the case runner runs the moved test file
- THEN every old case name except the renamed one is present, and every old case passes

### Requirement: The Android 15 dump is filtered as it is read
The system's `dump` command SHALL run `date` and `dumpsys audio` on the phone, keep their output in memory, decode it with replacement, and write only a filtered file. The rules of the filter:
- Each kept line SHALL be matched in full and rebuilt from its matched parts. A line of another process SHALL keep only its piid and u/pid.
- The run player's line SHALL keep its state and its mute words; an unknown word SHALL be written as `(unknown)`.
- Each section SHALL be followed by one blank line.
- Every other line of a read section SHALL be dropped and counted, without its text; its log time counts as text.
- A line is of the run when it names the package, or when, after its leading log time, it holds the run's pid, uid or a run piid as a whole number; in the hardening log a piid does not count. Whether it is about a mute is read without regard to case (`mut`, `ban`, `fad`).
- Lines outside the read sections SHALL only be counted in one total, and SHALL never decide a row.
- A dump that is not an Android 15 dump SHALL be written as its header and `form: unknown` only. A dump with no player line SHALL be written with `form: android15`.
- No other app's name, device name or address SHALL reach the file or the terminal.

#### Scenario: No other app's name leaks
- WHEN a dump holds `com.example.private.healthapp`, `ZaloChat`, `Jane's AirPods` or `00:11:22:33:44:55` in a player line, a `new player` line, a `package:` field, a hardening line, the banned uids list (also as `10123(com.example.private.healthapp)`), any of the three lists or a line of another app in the activity log
- THEN none of them is in the filtered file, the `dump` summary, a reason, or what `read` and `inspect` print

#### Scenario: The filter keeps every mute trace
- WHEN a dump pair built in the raw early or late form gives Hardening Fail when read raw
- THEN the same pair taken through `dump` gives Hardening Fail

#### Scenario: An unknown form is dropped and counted
- WHEN a read section holds a line in a form the filter does not know, or a line with a byte that is not UTF-8
- THEN the line is not in the file, and a `dropped:` line counts it by section, whether it is of the run, and whether it mentions a mute, a ban or a fade

#### Scenario: The raw dump is never saved
- WHEN `dump` runs, or adb fails during it, or its `--out` already exists
- THEN no file but `--out` is written, none when it fails, and an existing file is left unchanged

### Requirement: The phone is reached by one transport id
The system SHALL reach the phone, in every phone step of `trial.md` and in the reader's `pick`, `sample` and `dump`, only with `adb -t <transport id>`. `pick` SHALL take the id in the same run from `adb devices -l`, which SHALL list exactly one entry. That entry SHALL have a `usb:` field, the state `device` and a `transport_id:`, and SHALL NOT be an `emulator-*` entry. Any second entry, of any kind, SHALL stop the run. adb over Wi-Fi SHALL NOT be used, and the guide SHALL say so.

`pick` SHALL check the phone's model and SDK against the values typed in at run time, right before the first install, uninstall or run command; neither `trial.md` nor the reader holds a model code.

Right after the install, `pick --record` SHALL use the id already picked, without listing devices, check the model and SDK again, and write the start values to a new file: the probe's `lastUpdateTime` from `dumpsys package` of the probe only, `boot_count` from `settings get global`, the phone's uptime from `/proc/uptime`, and the Mac's monotonic time. The file SHALL hold no serial, no model and no other app.

The guide SHALL hold exactly one new `pick` for each replug it writes (3.8, and the replug of the first phone run). It SHALL run only after the Owner confirms that the cable is in and the phone is unlocked. That `pick --compare` SHALL make the checks of the first `pick`, and SHALL then check that it is the same phone and the same trial: the probe is installed with the recorded `lastUpdateTime`, `boot_count` is the recorded one, and the uptime has grown by the Mac's elapsed time within 5 s. Only when every check holds SHALL it print the new id.

Any mismatch, a second entry or an `unauthorized` entry SHALL stop the run, with no retry. Every other lost connection SHALL stop the run, and nothing SHALL look for another device. The serial SHALL never reach a file, a terminal or a reason. `adb -d` SHALL appear nowhere in `trial.md` or the reader. The emulator commands SHALL stay as they are.

#### Scenario: Not exactly one authorised USB phone
- WHEN `adb devices -l` lists no entry, two entries of any kind (an emulator or a Wi-Fi entry beside the phone included), one that is unauthorised or offline, one without `transport_id:`, or only an `emulator-*` entry
- THEN `pick` exits 3 with a reason that holds no serial, prints no id, and makes no other adb call

#### Scenario: The wrong phone
- WHEN the picked phone's model or SDK differs from the typed values
- THEN `pick` exits 3, prints no id, and the guide's next step does not run

#### Scenario: The same install and no restart after the replug
- WHEN `pick --compare` finds one USB phone of the typed model and SDK, the probe with the recorded `lastUpdateTime`, the recorded `boot_count`, and an uptime grown by the Mac's elapsed time within 5 s
- THEN it prints the new id and nothing else

#### Scenario: Another install, no probe or a restart after the replug
- WHEN `pick --compare` finds another `lastUpdateTime`, no probe installed, another `boot_count`, or an uptime that has not grown by the Mac's elapsed time within 5 s
- THEN it exits 3 and prints no id

#### Scenario: A lost connection stops the step
- WHEN an `adb -t` call of `pick`, `sample` or `dump` fails
- THEN it exits 3 with the step and the kind of error only, writes no file, and calls no `adb devices`

#### Scenario: The serial is never printed or written
- WHEN a serial is planted in the `adb devices -l` listing, in the stub's error text and in the exception that a failing call raises
- THEN it is in no file and no printed line of `pick`, `sample`, `dump`, `inspect` or `read`, and every adb call the reader makes for a device is `adb -t <id>` or `adb devices -l`

#### Scenario: The replug steps keep every row
- WHEN `trial.md` 3.8 and the first phone run's replug are read
- THEN their order is: plug the cable in without waking the screen; wait 5 s so that the replug is logged as W1; the Owner wakes and unlocks the phone without touching the probe screen and confirms the cable is in and the phone is unlocked; `pick --compare`; sample B; listen; the dump

### Requirement: No agent changes a phone setting
In section 3 of `trial.md`, every code-block line and every inline code span that holds `adb` as a command SHALL be a `qn_adb` command or the `qn_adb` definition; a bare `adb` there SHALL fail the case. `adb -e` SHALL stay in section 5 only. Every `qn_adb` command in section 3, in a code block or inline, SHALL start with an allowed form:
- `install` or `uninstall`;
- `logcat -d` without `-c`, or `logcat -g`;
- `shell getprop`, `shell settings get`, `shell date '+` followed by a format only, `shell cat /proc/uptime`;
- `shell dumpsys package`, `shell dumpsys activity services`, `shell dumpsys meminfo`, `shell dumpsys battery` with no further word, `shell dumpsys power`, `shell dumpsys deviceidle whitelist` with no further word;
- `shell am start`, `shell am broadcast` of PLAY or STOP, `shell am get-standby-bucket`;
- `shell cmd media_session volume --stream 3 --get`, `shell cmd appops get`;
- `shell content query`, `shell content read`.

One table SHALL list every setting the trial needs, with its value, why it is needed, the Owner as the one who sets it by hand, and how to put it back. The screen lock SHALL NOT be a row: the guide SHALL say that nobody sets, changes or clears it.

#### Scenario: A command outside the allowlist
- WHEN a `qn_adb` command in section 3 of `trial.md` starts with anything else, or holds `shell date` without a `+` format, or `logcat -d` with `-c`
- THEN the case on `trial.md` fails

#### Scenario: A bare adb in section 3
- WHEN a code-block line or an inline code span of section 3 runs `adb` directly (for example `adb shell settings put …`, `adb -s <serial> …` or `adb install` without `-t`)
- THEN the case on `trial.md` fails

#### Scenario: Every needed setting is in one table
- WHEN section 3.1 of `trial.md` is read
- THEN one table lists each setting, its value, its reason, the Owner by hand and how to put it back. Wi-Fi off and Auto Blocker are rows; Do Not Disturb and the screen lock are not.

### Requirement: The Owner listens during the hour
The system SHALL take two typed answers, `--heard-min20` and `--heard-min40` (`yes` or `no`), for listening at about minutes 20 and 40 of the window, without touching the phone. A `no` SHALL make Heard Fail at every SDK, whatever the playback status of the samples was; the old rule for `--heard-before` and `--heard-after` keeps its condition on the status. A missing answer SHALL make Heard Can't check yet below SDK 37 and SHALL change nothing at SDK 37 and above. Any other value SHALL be a usage error, exit 3.

#### Scenario: A no during the hour fails
- WHEN either answer is `no`, at SDK 35 or at SDK 37, and whether sample A and sample B say playing or not
- THEN Heard reads Fail

#### Scenario: A missing answer below 17
- WHEN the device record says SDK 35 and either answer is missing
- THEN Heard reads Can't check yet

#### Scenario: A missing answer at 17
- WHEN the device record says SDK 37 and both answers are missing
- THEN Heard reads as it did before this change

### Requirement: The guide states when the trial may run and what it shows
`trial.md` SHALL state all of these:
- Below Android 17, only a reader that has the `dump` command and never prints "n/a" may be used. A Hardening row that reads "n/a" marks the old reader, and that hour is void.
- A Hardening row at Can't check yet means the trial is not a pass.
- No dump of an Android 15 phone or a Samsung device has been read. One UI may print other forms or silence a player without a trace.
- The hand mute proves the reporting path for a volume mute only. It does not prove that Samsung has no silent path of its own.
- The runner reads and records the media volume, and compares it with the level agreed with the Owner, who sets it by hand.
- The Owner checks that no alarm or timer is due in the next 80 minutes.
- Before the hour starts, the runner checks that no emulator is running and that the machine slot covers the whole run, because a second device during the replug stops the run.
- Section 5 says how the raw Android 17 dump of the emulator is taken (`adb -e shell dumpsys audio`, saved raw, since `dump` reads the Android 15 forms only), and that this path is for the AVD rehearsal at SDK 37, not for the phone.

#### Scenario: A Can't check yet Hardening row is not a pass
- WHEN every row reads Pass except Hardening, which reads Can't check yet
- THEN the reader prints `RUN: Can't check yet` and exits 2, and `trial.md` says the trial is then not a pass

#### Scenario: The volume differs from the agreed level
- WHEN the runner reads the media volume and it differs from the agreed level
- THEN `trial.md` says the step stops until the Owner sets the level by hand and a new read matches

### Requirement: A short first phone run
`trial.md` SHALL replace the tool check of 3.1b with a first phone run of about 5 minutes of sound. It SHALL state what the run proves, its exact duration, its volume and what the Owner does, including a hand mute: the volume keys down to 0 for about 10 s and back. `inspect` SHALL print a trace report, run once on the dump after the locked span and once on the dump after the hand mute. Each report line SHALL start with `trace:`, and SHALL hold fixed words and numbers only:
- the dump form;
- each required heading found, or `headings not read` for a dump of form unknown, whose filtered file holds no heading;
- the run's players and their mute words, or that there is none;
- whether the start line of the run's player was found, and how many seconds after it the dump was taken;
- the run's mute events by source word;
- whether the run is in the banned, call/ring, faded-out or awaiting lists;
- the run's refused focus requests in the hardening log, and how many of them the dump before the install does not hold (a hardening line of the run in another form shows only in the dropped counts);
- the dropped counts;
- whether a mute of the run is seen.

The `trace:` lines, and the `dump:` summary line of a dump of form `unknown`, are the ones that may be sent to the dev. That summary line names how often each heading was found, in fixed words and numbers only.

`trial.md` SHALL say what the first phone run decides:
- `--hand-mute-seen yes` is typed only when the hand-mute report shows `run mute seen yes` with source `streamVolume`; otherwise the hour cannot give a pass.
- The hour starts only after the first phone run's report shows a recognised form, the run's player, the start line of the run's player a few minutes before the dump, and the hand mute as a mute.
- If the form is unknown, a `mute` or `unread` count is above 0, `trace: run hardening lines new` is above 0, or the `trace: dropped hardening` line has a `run` count above 0, the hour does not start; a dropped hardening line of the run stops the trial until the reader is fixed.
- Every early end, in the first phone run or in the hour, stops the probe, uninstalls it, deletes the dump files of that run folder and does 3.10 at once.

#### Scenario: The guide says when the hour may start
- WHEN the first phone run section of `trial.md` is read
- THEN it holds the rules above, in sentences the case looks for

#### Scenario: The trace report quotes nothing and judges nothing
- WHEN `inspect` runs on the files of the first phone run, with and without the hand-mute dump
- THEN it prints no result row and no RUN line; its `trace:` lines hold no dump text, no model, no run id and no serial, and report each item, including the run's `streamVolume` event after the hand mute

### Requirement: The reviewer's leftovers are held by cases
The system SHALL read Can't check yet for Hardening with no `track` record before W0, with a second `banned uids:` heading, and with the order-checked headings swapped. It SHALL leave Window at Can't check yet when `events_dropped` in a sample is missing, `null`, a bool, text or not a whole number. `trial.md` SHALL say that a fade ending in silence, logged as `volumeShaper`, is a mute.

#### Scenario: An unreadable dropped-record count
- WHEN sample A or sample B has `events_dropped` missing, `null`, `true`, `"5"` or `1.5`
- THEN Window reads Can't check yet

#### Scenario: The three Hardening leftovers
- WHEN the export has no `track` record before W0, or a dump has a second `banned uids:` heading, or its order-checked headings are swapped
- THEN Hardening reads Can't check yet

### Requirement: The trial files have a lasting place and an honest runner
The trial guide, the reader and its cases SHALL live in `probe/trial/`. The case runner SHALL fail when any case is skipped, is an expected failure or an unexpected success. Given case names, it SHALL run only those, fail on a name that does not exist, and print `TRIAL READER CASE OK <name>` for each and `TRIAL READER NAMED CASES OK <k>` when all k pass.

#### Scenario: A skipped case fails the runner
- WHEN a case is skipped or marked as an expected failure
- THEN the runner exits 1 and prints no `TRIAL READER CASES OK` line

#### Scenario: A named case that does not exist
- WHEN the runner is given a name that no case has
- THEN it exits 1 and prints no `TRIAL READER NAMED CASES OK` line
