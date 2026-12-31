# Delta for Probe Trial

## ADDED Requirements

### Requirement: Hardening reads the mute traces of Android 15 and 16
The trial reader SHALL judge Hardening at SDK 35 and 36 from the filtered dumps before the install and after the run, in the form that AOSP `android-15.0.0_r36` and `android-16.0.0_r4` print. A readable mute trace of the run SHALL give Fail. A form the reader does not recognise, a dump without a player of the run, or a dump without a readable phone time SHALL give Can't check yet. Below SDK 35, or without a device record, Hardening SHALL give Can't check yet. Hardening SHALL never read "n/a" and SHALL never read Pass without both dumps.

#### Scenario: A muted run at SDK 35 fails
- WHEN the export's device record says SDK 35, and the dump after the run shows the run player with `mutedState:` other than `none`, a mute event of a run player with a source other than `none`, `call: muting` of a run player, the run's uid in `banned uids:`, a refused start of a run player, or a new `Focus request DENIED for uid:` line of the run's uid
- THEN Hardening reads Fail and the run reads `RUN: Fail`

#### Scenario: A new background mute line at SDK 36 fails
- WHEN the device record says SDK 36 and the dump after the run holds a new `AudioHardening background playback muted for` line that names the package or the run's uid
- THEN Hardening reads Fail

#### Scenario: No trace that could show muting at SDK 35 cannot pass
- WHEN the device record says SDK 35, and a dump is missing, in neither known form, has its headings out of order, lists no player of the run, has no readable phone time, or has a dropped line under `players:`
- THEN Hardening reads Can't check yet, and the run is not a pass

#### Scenario: An unmuted run at SDK 35 passes
- WHEN the device record says SDK 35, both filtered dumps are complete in the Android 15 form, the dump after the run lists the run player with `mutedState:none` and is of the end of the window, and no mute trace of the run is in either
- THEN Hardening reads Pass

#### Scenario: No SDK reads n/a
- WHEN the device record says any SDK from 24 to 36 and no dump is given
- THEN Hardening reads Can't check yet, and its value does not contain "n/a"

### Requirement: Players silenced by a call or a fade fail
At SDK 35 and 36, the reader SHALL fail Hardening when a run piid is listed in `muted player piids due to call/ring:` or the run's uid is listed in `faded out players piids:` in the dump after the run. Whether this also holds at SDK 37 and above is open (proposal, Q6).

#### Scenario: A run player muted for a call fails
- WHEN the device record says SDK 35 or 36 and the dump after the run lists a run piid in `muted player piids due to call/ring:`
- THEN Hardening reads Fail

#### Scenario: A faded-out run fails
- WHEN the device record says SDK 35 or 36 and the dump after the run lists the run's uid in `faded out players piids:`
- THEN Hardening reads Fail

### Requirement: Android 17 behaviour is unchanged
At SDK 37 and above, the reader SHALL give the same row results as before this change, for every existing case and for the real qn-probe-37 dumps, whether a dump is read raw or after the filter.

#### Scenario: The real dumps read the same raw and filtered
- WHEN each real qn-probe-37 pair of the cases (normal play, live mute, force-stop, after Stop) is read raw and after the filter
- THEN Window, Hardening and the RUN line are the same for both and equal those the cases stated before this change

### Requirement: The system audio dump is filtered as it is read
The reader's `dump` command SHALL run `dumpsys audio` on the phone, keep its output in memory, and write only a filtered file. It SHALL keep the probe's own lines and, for other players and log lines, only fixed words and numbers. It SHALL drop every line in a form it does not know, and report it as a count without its text. No other app's name SHALL reach the file or the terminal. The reader SHALL treat a dropped line under `players:`, or a dropped line of the run that mentions a mute, a ban or a fade, as Can't check yet.

#### Scenario: No other app's name leaks
- WHEN a dump holds `com.example.private.healthapp`, `ZaloChat`, `Jane's AirPods` or `00:11:22:33:44:55` on any line, under any section, in a known or an unknown form
- THEN none of them is in the filtered file, in the `dump` summary, or in what `read` or `inspect` prints

#### Scenario: The filter keeps every mute trace
- WHEN a raw dump pair gives Hardening Fail
- THEN the same pair after the filter gives Hardening Fail

#### Scenario: An unknown form is dropped and counted
- WHEN a section of the dump holds a line in a form the filter does not know
- THEN the line is not in the file, and a `dropped:` line counts it by section, whether it is of the run, and whether it mentions a mute

#### Scenario: The raw dump is never saved
- WHEN `dump` runs, or adb fails during it, or its `--out` already exists
- THEN it writes no file other than its `--out`, writes none when it fails, and leaves an existing file unchanged

### Requirement: One USB phone by a serial never written
Every phone step of `trial.md`, and the reader's `sample` and `dump`, SHALL reach the phone with `adb -s` and a serial read from `adb devices -l` at run time. They SHALL refuse to go on unless exactly one USB device is attached and authorised. The serial SHALL never be written to a file, a report or a printed line. `adb -d` SHALL appear nowhere in `trial.md` or the reader. The emulator commands SHALL stay as they are.

#### Scenario: Not exactly one USB phone
- WHEN `adb devices -l` lists no USB device, two, or one that is unauthorised or offline
- THEN `usb-serial`, `sample` and `dump` exit 3 with a reason that holds no serial, make no other adb call, and write no file

#### Scenario: The serial is never printed or written
- WHEN `sample`, `dump`, `inspect` and `read` run with one USB phone whose serial is planted in the listing
- THEN the serial is in no file they write and in no line they print, and `usb-serial` refuses to print to a terminal

#### Scenario: No adb -d is left
- WHEN `trial.md` and the reader are searched
- THEN `adb -d` is in neither, and every `adb` of the phone steps goes through `qn_adb`

### Requirement: No agent changes a phone setting
The phone steps of `trial.md` SHALL hold only commands that read settings. One table SHALL list every setting the trial needs, with its value, why it is needed, that the Owner sets it by hand, and how to put it back. Nobody SHALL set, change or clear the phone's screen lock.

#### Scenario: No setting-changing command in the phone steps
- WHEN the code blocks of section 3 of `trial.md` are searched for `settings put`, `svc `, `cmd connectivity`, `set_dnd`, `--set`, `logcat -G`, `locksettings`, `cmd appops set`, `setprop`, `pm grant`, `pm revoke`, `cmd power`, `input keyevent`, `wm dismiss-keyguard` and `deviceidle whitelist +`
- THEN none is found

#### Scenario: Every needed setting is in one table
- WHEN `trial.md` section 3.1 is read
- THEN one table lists each setting with its value, its reason, the Owner as the one who sets it by hand, and how to put it back, and names each dropped setting with why

### Requirement: The guide states when the trial may run and what Can't check yet means
`trial.md` SHALL state that the 60-minute trial must not run below Android 17 before this change is merged; that a Hardening row at Can't check yet means the trial is not a pass; that no Android 15 or Samsung dump has been read yet; and that One UI may print other forms or silence a player without a trace. It SHALL tell the runner to read and record the media volume and compare it with the level agreed with the Owner, and the Owner sets it by hand.

#### Scenario: A Can't check yet Hardening row is not a pass
- WHEN every row reads Pass except Hardening, which reads Can't check yet
- THEN the reader prints `RUN: Can't check yet` and exits 2, and `trial.md` says the trial is then not a pass

#### Scenario: The volume differs from the agreed level
- WHEN the runner reads the media volume in 3.2 or after sample A and it differs from the agreed level
- THEN `trial.md` says the step stops until the Owner sets the level by hand and a new read matches

### Requirement: A short first phone run
`trial.md` SHALL have a first phone run section, of about 5 minutes of sound, that states what it proves, its exact duration, its volume and what the Owner does. It SHALL collect, through `inspect`, a trace report of fixed words and counts only: the dump form, the headings found or missing, the run's players and their mute state words, the run's mute events by source word, whether the run is in the banned, call/ring or faded-out lists, the run's hardening lines by kind, and the dropped counts. It SHALL judge nothing and SHALL use no app-op change.

#### Scenario: The trace report judges nothing and quotes nothing
- WHEN `inspect` runs on the files of the first phone run
- THEN it prints no result row and no RUN line, no text of a dump and no serial, and reports each item of the trace report

### Requirement: The reviewer's leftovers are held by cases
The reader SHALL read Can't check yet for Hardening with no `track` record before W0, with a second `banned uids:` heading, and with the required headings in the wrong order. It SHALL leave Window at Can't check yet when `events_dropped` in a sample is missing, `null`, a bool or not a whole number. `trial.md` SHALL say that a fade ending in silence and logged as `volumeShaper` is a mute.

#### Scenario: An unreadable dropped-record count
- WHEN sample A or sample B has `events_dropped` missing, `null`, `true`, `"5"` or `1.5`
- THEN Window reads Can't check yet

#### Scenario: The three Hardening leftovers
- WHEN the export has no `track` record before W0, or a dump has a second `banned uids:` heading, or its two order-checked headings are swapped
- THEN Hardening reads Can't check yet

### Requirement: The trial files have a lasting place and an honest runner
The trial guide, the reader and its cases SHALL live together outside `.dev/changes/`, so that archiving a change does not move them (`probe/trial/` by the design; proposal, Q1). The case runner SHALL fail when any case is skipped. Given case names, it SHALL run only those, fail on a name that does not exist, and print `TRIAL READER CASE OK <name>` for each and `TRIAL READER NAMED CASES OK <k>` when all k pass. The 162 existing cases SHALL still pass.

#### Scenario: A skipped case fails the runner
- WHEN a case is marked skipped
- THEN the runner exits 1 and prints no `TRIAL READER CASES OK` line

#### Scenario: A named case that does not exist
- WHEN the runner is given a name that no case has
- THEN it exits 1 and prints no `TRIAL READER NAMED CASES OK` line
