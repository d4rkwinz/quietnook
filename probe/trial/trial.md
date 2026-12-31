# Early device check and emulator smoke: probe-audio-service

Revised 2026-12-30 after the critique of 062fe0e, the tester's review of the draft criteria, the AVD rehearsals, the review of 935a6af, the review of 6d31972, the tester's check of contract rev 2, real `dumpsys audio` files of qn-probe-37, the review of a39e7df, the tester's check of contract rev 3 and a one-time critique of b148519. Revised 2026-12-31 by probe-trial-reader-muting, before any phone run: the guide moved to `probe/trial/`; the phone is reached by its transport id (`pick`, `qn_adb`); agents run reading commands only, and one settings table set by the Owner's hand replaces the settings commands; Do Not Disturb and the logcat buffer sizes are dropped; the Owner listens twice during the hour; a first phone run with a hand mute replaces the tool check of 3.1b; and Hardening is read at SDK 35 from filtered Android 15 dumps, never as n/a. Revised again on 2026-12-31 after the review of 6219b33, before any phone run. `trial_read.py` and `trial_read_test.py` are in this folder; the output forms below are the reader's real lines.

**Evidence boundary.** Everything here is engineering evidence only. The early device check is outside the Expo and native comparison (plan, rule 9): its numbers are never reported for either candidate, and they do not count for QN-01, QN-02 or an M0 threshold. Phone results are not merge criteria. Without a recorder, the check shows that audio was submitted to the built-in speaker and presented without interruption, and that the Owner heard it before the window, at about minutes 20 and 40 of it, and after it. It does not show that the sound was heard throughout.

**Question it answers.** On the Owner's phone, on its built-in speaker, locked and unplugged for 60 minutes: does the probe process stay alive and in the foreground, does it keep rendering in real time, are there underruns in the app's buffer, is the app silenced by Android 17's background audio rules, and how far do the phone's boot clock and its audio clock drift? It also records drain, temperature, memory, GC and render CPU, without judging them.

**Rule for every result: an absent record is never a pass.** Each Pass below names the records that must be present, and how many. A record that is missing where the rule needs it gives Fail when the process was alive (same run ID and PID), and Can't check yet otherwise. Zero samples in the window is never a Pass.

**Rule for every input: nothing typed that a file can give.** The reader takes every value it judges from a file the run collected: the samples, the export, the crash logs and the two `dumpsys audio` files, before the install and after the run. The only typed inputs are the four listening answers, which record what the Owner heard, and `--hand-mute-seen`, which records what the first phone run showed (3.1b); a missing answer before or after the window gives Can't check yet, and so does a missing answer during the window below SDK 37.

Names used below:

```
PKG=quietnook.internal.probe.nativeshell
ACT=$PKG/quietnook.probe.app.ProbeActivity
RCV=$PKG/quietnook.probe.engine.command.ProbeCommandReceiver
STATUS=content://$PKG.probe/status
READER=probe/trial/trial_read.py
```

`$READER` is run with `python3 -I` from the repository root. It never writes inside the repository; every file it writes goes into `$D`.

## 1. Build the APK for the head and keep it

No APK is on GitHub (Owner decision, 2026-12-30). The phone uses the one APK the tester built for the evaluated head with criterion `apk-builds-for-head`, which ran these steps:

```
git status --porcelain -uno
H=$(git rev-parse HEAD)
(cd probe && ./gradlew --no-daemon -q :engine:assembleRelease :app:assembleRelease -Pprobe.sourceRevision="$H")
git status --porcelain -uno
mkdir -p "${TMPDIR:-/tmp}/qn-probe-$H"
cp -f probe/app/build/outputs/apk/release/app-release.apk "${TMPDIR:-/tmp}/qn-probe-$H/probe.apk"
(cd "${TMPDIR:-/tmp}/qn-probe-$H" && shasum -a 256 probe.apk > probe.apk.sha256)
```

Both `git status` lines printed nothing: the build is from the head, with no local change, and changed no tracked file. The APK's version name is `m0-` plus the first 12 characters of `$H`, which section 3.3 checks on the phone.

**Custody.** The folder `qn-probe-<head sha>` in the temp folder holds only `probe.apk` and `probe.apk.sha256`. It is the one write outside `.orpus/reports/` that the contract allows, and the evaluation does not remove it: the evaluation records its path and the SHA-256, and the lead and the Owner keep the file from then on. Every other scratch file of the evaluation goes under `.orpus/reports/` (git-ignored) and is deleted at the end.

**Right after the evaluation passes**, the lead copies both files to a lasting folder outside the repository and checks the hash there. macOS may clean the temp folder before the phone is available, so do this the same day:

```
L=<lasting folder outside the repository>/qn-probe-$H
mkdir -p "$L"
cp "${TMPDIR:-/tmp}/qn-probe-$H/probe.apk" "${TMPDIR:-/tmp}/qn-probe-$H/probe.apk.sha256" "$L/"
(cd "$L" && shasum -a 256 -c probe.apk.sha256)
cat "$L/probe.apk.sha256"
```

The check prints `probe.apk: OK`, and the value printed by `cat` must equal the SHA-256 in the evaluation of that head. Write `$H` and the value on the trial sheet. If the phone run uses another Mac, copy the folder over and run the same two lines there. This APK is not the same file as the one CI built: each machine signs with its own debug key, and CI keeps no copy.

**If the file is lost** (both the temp copy and the lasting copy), do not rebuild for the phone on your own. A new build of the same head is a new file with a new SHA-256, so it needs a new evaluation of the APK criteria first: `apk-builds-for-head`, `apk-manifest-exact`, `emu-play-stop-lock-kill` and `emu-play-refused-in-background` on the new file, recorded with its SHA-256. The phone then uses that file, kept as above.

Do not rebuild for the phone run. Set `D` to a new folder for this run, outside the repository, for the files collected below:

```
D="$L/run-1"
mkdir "$D"
```

Use `run-2` and so on for a repeated run. Keep `$D` and every file collected below outside the repository.

**Before every install**, run `(cd "$L" && shasum -a 256 -c probe.apk.sha256)` again and compare the value with the evaluation. A failed check or a different value stops the check.

## 2. Emulator smoke (tester, merge criteria)

**Preflight.** Run every command of this section in a native arm64 shell (`uname -m` prints `arm64`; under Rosetta it prints `x86_64`). Run long commands (the Gradle builds, `lock-and-verification-refuse-drift`, `engine-jvm-tests-pass`) in the background and read their output file. Install the SDK parts and create a dedicated probe AVD, never an emulator someone else uses:

```
sdkmanager --licenses
sdkmanager "platforms;android-37.0" "build-tools;37.0.0" "system-images;android-37.0;google_apis;arm64-v8a" "emulator" "platform-tools"
avdmanager create avd --force -n qn-probe-37 -d pixel_6 -k "system-images;android-37.0;google_apis;arm64-v8a" </dev/null
emulator -avd qn-probe-37 -no-snapshot -no-boot-anim -no-audio &
adb -e wait-for-device
adb -e shell getprop sys.boot_completed
```

The last line must print 1; repeat it until it does. Start the emulator with `-no-audio`, for the criteria and the rehearsal alike, so the Mac plays nothing (the probe still renders and writes, and the AVD's sink drains without a host device), and run only one emulator; note its PID and stop only that process at the end (`adb -e emu kill`). `adb -e emu avd name` must print `qn-probe-37`; every emulator criterion checks this first.

**Let the AVD settle after boot.** A cold boot keeps the guest busy for a while (package optimisation, first-boot jobs), and on 2026-12-30 one run of `emu-play-stop-lock-kill` started right after boot failed without output. After `sys.boot_completed` prints 1, wait at least 60 s, then until `adb -e shell getprop init.svc.bootanim` prints `stopped` or nothing (with `-no-boot-anim` the service never starts and the property stays empty; on 2026-12-30 a wait for `stopped` alone ran its full 5 minutes) and the first field of `adb -e shell cat /proc/loadavg` is below the guest's CPU count (`adb -e shell nproc`), checking every 10 s for up to 5 minutes. On the Mac, `top -l 2 -n 0 | grep 'CPU usage'` should show at least 35 % idle. Write the three values on the sheet. The load threshold is a starting value, not yet measured against a failing run.

**Preflight before each emulator criterion.** `adb -e shell dumpsys battery` must show `AC powered: true`; if it does not, run `adb -e emu power ac on` and `adb -e emu power status charging` and check again. The lifecycle criterion turns AC off and expects a `power connected=0` record, so an AVD that starts on battery fails it. A manual step that turned AC off and did not restore it failed one run that way, and on 2026-12-30 a cold boot of qn-probe-37 with `-no-snapshot` came up with `AC powered: false` by itself, so the check is needed after every boot.

**When a criterion fails without output.** In `emu-play-stop-lock-kill` only the export rules print a line; every other check (the AVD name and SDK, install, the state, frame, `fgs_type`, run ID and PID checks after Play, Stop, the second Play and the 60 s locked span, the frame-rate check, the content read, the invalid-ID loop, the new run ID, `prev_exit` and the crash count) fails silently. Rerun it once with a trace, from the repository root, and keep the trace under `.orpus/reports/` until the evaluation is written:

```
h=$(git rev-parse HEAD | cut -c1-12)
python3 -I -c 'import json,subprocess,sys;c=json.load(open(".dev/changes/probe-audio-service/criteria.json"));c=c["criteria"] if isinstance(c,dict) else c;r=next(x for x in c if x["id"]==sys.argv[1])["verify"]["run"];sys.exit(subprocess.run(["bash","-x","-c",r],stderr=open(sys.argv[2],"w")).returncode)' emu-play-stop-lock-kill ".orpus/reports/trace-$h.txt"
```

The last `[ … ]` or command in the trace before the exit is the check that failed. The trace holds run IDs and PIDs of the emulator only; delete it with the other scratch files.

The AVD has no screen PIN. On the 37.0 google_apis image the swipe lock screen starts disabled (`adb -e shell locksettings get-disabled` prints `true`), so the keyguard does not lock when the screen goes off; the rehearsal turns it on for its run and back off after (section 5, row 3.1). Never set a PIN on it outside the test PIN fallback of section 5. Each emulator criterion wakes the screen and dismisses the keyguard before it starts the Activity, and again in its cleanup:

```
adb -e shell input keyevent KEYCODE_WAKEUP && adb -e shell wm dismiss-keyguard && sleep 1
```

Then run criterion `apk-builds-for-head` once for the head, and criteria `apk-manifest-exact`, `emu-play-stop-lock-kill` and `emu-play-refused-in-background` as written in [criteria.json](../../.dev/changes/probe-audio-service/criteria.json), which use that one APK, and the rehearsal of section 5. Their scratch folders are `.orpus/reports/<criterion id>-<head12>`, deleted at the end of each; they only read the APK folder, never write into it or remove it. Delete the AVD afterwards if it is not kept for later changes: `avdmanager delete avd -n qn-probe-37`.

## 3. Early device check (Owner's phone)

**Read this first.** (Added on 2026-12-31 by probe-trial-reader-muting, before any phone run.)

- Below Android 17, use only a reader that has the `dump` command and never prints n/a. A Hardening row that reads `n/a` marks the old reader: that hour is void.
- A Hardening row at Can't check yet makes `RUN: Can't check yet`: the trial is then not a pass, whatever the other rows say.
- No dump of an Android 15 phone or of a Samsung device has been read yet. The early form comes from the qn-probe-35 AVD and AOSP, the late form from AOSP only. One UI may print other forms, or silence a player without a trace.
- The hand mute of the first phone run (3.1b) proves the reporting path for a volume mute only. It does not prove that Samsung has no silent path of its own.
- The typed inputs are the four listening answers and `--hand-mute-seen` (section 4).

Every command that may be missing on the phone's Android version has a fallback on the screen, given after it. When the fallback is used, write "on screen" on the sheet beside the value.

**Reaching the phone.** Every phone command of this section goes through `qn_adb`, which reaches the one phone by the transport id that `pick` read in the same run. Set these names in the terminal of the run, after the names at the top of this file:

```
QN_MODEL='<the model as the phone reports it, typed at run time>'; QN_SDK='<its SDK level, typed at run time>'
qn_adb() { [ -n "$QN_T" ] || { echo "stop: no phone picked" >&2; return 1; }; adb -t "$QN_T" "$@"; }
```

In the same terminal, set `L` to the lasting folder of section 1 and `D` to the run folder of this hour (`"$L/run-1"`, or the next unused `run-<n>` for a repeated run, made with `mkdir`), and run every command from the repository root, where `$READER` points. Section 1 may have set them on another day, in another terminal.

- `pick` runs right before the first install, uninstall or run command, in 3.1b. It prints the transport id, and nothing else, only when the device list holds exactly one entry: the authorised phone on USB, with a transport id. A second entry of any kind (an emulator, a Wi-Fi entry, another phone), an unauthorised entry or no entry stops it. It then checks that the phone reports the typed model and SDK. Otherwise it prints no id, exits 3 and names only the step and the kind of error. `QN_T` is then empty, and `qn_adb` refuses to run.
- Right after each install (3.1b and 3.3), `pick --record` uses the id already picked, without listing devices, checks the model and SDK again, and writes the start values to a new file: the probe's install time, the boot count, the phone's uptime and the Mac's time.
- The id changes when the cable is replugged. The guide holds exactly one `pick --compare` for each replug it writes: 3.8, and the replug of 3.1b. It runs only after the Owner confirms that the cable is in and the phone is unlocked. It makes the checks of the first `pick`, then checks that it is the same install and that the phone did not restart: the same install time, the same boot count, and an uptime that grew with the Mac's time within 5 s. Any mismatch stops the run. No other step reads a new id. If the cable was unplugged between 3.1b and 3.3, start again at 3.1b.
- A step whose command fails because the connection is lost stops the run. Nobody retries it, and nobody looks for another device. The run then starts again or ends early (Ending early, below). If `QN_T` is empty or the connection was lost, start again at 3.1b.
- adb over Wi-Fi is not used. Wireless debugging stays off, and a Wi-Fi entry in the device list stops `pick`.
- Nobody prints or saves the device list: it holds the phone's serial. `pick` reads it in memory, and no file or printed line holds the serial.
- Agents run reading commands only. Every `qn_adb` command of this section starts with one of these forms, and with nothing else:
  - `install` or `uninstall`;
  - `logcat -d` without `-c`, or `logcat -g`;
  - `shell getprop`, `shell settings get`, `shell date` with a `+` format and no other argument, `shell cat /proc/uptime`;
  - `shell dumpsys package`, `shell dumpsys activity services`, `shell dumpsys meminfo`, `shell dumpsys battery` with no further word, `shell dumpsys power`, `shell dumpsys deviceidle whitelist` with no further word;
  - `shell am start`, `shell am broadcast` of the PLAY or STOP action, `shell am get-standby-bucket`;
  - `shell cmd media_session volume --stream 3 --get`, `shell cmd appops get`;
  - `shell content query`, `shell content read`.

  Only the Owner changes a setting of the phone, by hand (3.1).

**A `grep` that finds no line.** A `grep` that finds no line exits 1. In this section that is not a failed command, in 3.1b and in the hour: an empty crash file (`crash-before.txt`, `crash-after.txt`) when `crash buffer read` was printed, and a count of 0 (the `ps` check of 3.4, the whitelist count of 3.3) are fine.

**Ending early.** One rule holds for every early end, in 3.1b and in the hour: a stop of a step, a stop by the Owner, a gate of 3.1b that the hour does not pass, or a dump of 3.1b, or the dump before the install, of a form the reader does not know. When the trial ends early and is not started again at once (3.1b from its step 1, or 3.3 in the next run folder as in 3.5; if `QN_T` is empty or the connection was lost, start again at 3.1b):

1. The Owner presses Stop on the probe's screen.
2. The probe is uninstalled: `qn_adb uninstall $PKG`, or from the launcher when `qn_adb` cannot reach the phone (`QN_T` empty or the cable replugged).
3. For 3.1b the first-run folder is deleted, with the guard of its restart line: `[ -n "$L" ] && rm -rf "$L/first-run"`. For the hour the dump files of the run folder are deleted: `[ -n "$D" ] && rm -f "$D"/dumpsys-audio*.txt`. Nothing is removed when the name is not set.
4. The Owner does 3.10 now: every row of the table of 3.1 back to its recorded value, then USB debugging and Developer options, as written there.

Steps that do not apply are skipped, also after step 5 of 3.1b; without `qn_adb` the Owner reads the settings on the screen. With no install, there is nothing to stop or uninstall.

### 3.1 Before the day

- The phone runs Android 10 (SDK 29) or later. Below that, `fgs_type` cannot be read, so Survival cannot pass and the reader says so; do not run the trial on such a phone. The Owner answers plan O7 (phone model, Android version) and agrees that the probe plays aloud on the speaker for over an hour (proposal, Q10). Q8 of probe-audio-service is answered: on 2026-12-31 the Owner allowed that the public PR names the phone as "Galaxy S21 Ultra, Android 15"; Atlas passed the Owner's answer to the lead. No model code, serial or build number of the phone may appear in the PR or in the repository.
- **Settings.** One table lists every setting the trial needs. The Owner writes the value of each row on the sheet before changing it (the recorded value), sets it by hand, and puts it back by hand after the run. No agent and no command changes a setting of the phone.

  | Setting | Value for the trial | Why it is needed | Who sets it | How to put it back |
  |---|---|---|---|---|
  | Developer options, USB debugging | on | adb reaches the phone | the Owner, by hand | the Owner, to the recorded state; revoke the Mac's authorisation if it was new, before turning Developer options off |
  | Power button instantly locks | on | the keyguard locks at the power press, so W0 is found | the Owner, by hand | the Owner, to the recorded value |
  | Airplane mode | on | no call can mute the player, and no network can set the clock or zone | the Owner, by hand | the Owner, to the recorded value |
  | Bluetooth | off | a Bluetooth audio device would take the route | the Owner, by hand | the Owner, to the recorded value |
  | Wi-Fi | off | network time could move the clock | the Owner, by hand | the Owner, to the recorded value |
  | Media volume | the level agreed with the Owner | the Owner must hear it, and Volume needs v > 0 | the Owner, by hand, with the volume keys | the Owner, to the recorded index |
  | Auto Blocker (Samsung) | off, only if USB debugging is greyed out or the install is blocked | it blocks USB commands and app installs from outside the store | the Owner, by hand | the Owner, back on |

- The screen lock is not a setting of the trial. Nobody sets, changes or clears it. The phone must already have one (at least swipe); without one the keyguard never locks and the trial does not run. The test PIN of section 5 is for the AVD qn-probe-37 only.
- Dropped: **Do Not Disturb**. Airplane mode keeps calls and messages out, and Do Not Disturb could itself silence media. `zen_mode` is only read (3.2) and written on the sheet. A value other than 0 means the Owner's own Do Not Disturb is on; the Owner then checks that it lets media play before Play, or Heard can read Fail.
- Dropped: **the logcat buffer sizes**. The crash baseline is taken right before the install, a crash changes the PID and fails Survival on its own, and changing a buffer size writes a lasting setting.
- The Owner checks that no alarm or timer is due in the next 80 minutes: it would turn the screen on and end the window early.
- **Time zone.** If the phone's time zone changed since the phone was last started, the Owner restarts the phone before the first phone run. Android's audio log keeps the zone it had when the phone started, while `dump` reads the phone's clock in the current zone, so the dump time rule of section 4 would be off by the change. The `trace: run player start found, dump <n> s after it` line of 3.1b shows such an offset: n below 0, or hours.
- The Owner's agreement covers this final table: the lead shows the Owner this table and takes the agreement before the first run, and without it nothing runs on the phone. O4 alone does not cover it. (Plan O4 named Do Not Disturb, which is dropped.) The lead writes the agreement on the sheet.
- The Owner turns on Developer options and USB debugging, and accepts "Always allow from this computer" when the Mac first connects.
- **Unplug check, 2 minutes.** With the probe not yet installed: unplug the cable, press the power button, wait 2 minutes, plug the cable in without waking the screen, and wait 5 s. Then look at the screen and write down whether unplugging turned the screen on. This check runs no command on the phone.
- Mac: platform tools, Python 3.9 or later, the APK in its lasting folder and the sheet of section 1. Keep the Mac on power, lid open and awake for the whole run, in a separate terminal: `caffeinate -dimsu`. The reader uses the Mac's `CLOCK_MONOTONIC_RAW`, which keeps counting if the Mac sleeps anyway.
- Room: phone flat on a table, away from heat and from the charger, where the Owner can hear it at the start and at the end. Charge to about 80 % (record the start value; it is not a gate for this check).

### 3.1b First phone run, about 5 minutes of sound, not the trial

On the day, before 3.2, a short run on the Owner's phone shows what the reader can read there. It judges nothing, never prints a RUN line, and never counts as the trial. It replaces the tool check of the reader before probe-trial-reader-muting. What it proves:

- that the reader can read every file of this phone, and which Android 15 form it prints;
- whether the run's player and its `new player` line appear in the dump;
- whether a short locked, unplugged span leaves a mute trace;
- with the Owner's hand mute, whether this phone reports a volume mute of the run.

**Duration:** about 5 minutes of sound: 30 s to sample A, 180 s locked and unplugged, the replug, the hand mute, then Stop.

**Volume:** the level agreed with the Owner. The runner reads it before Play and after the hand mute.

**What the Owner does:** turns on Developer options and USB debugging; checks the screen lock and "Power button instantly locks"; sets the volume by hand; presses Play on the probe's screen if `am start` cannot show the probe; unplugs, presses power and replugs when told; does the hand mute; after the run, puts only the media volume back to its recorded index. USB debugging, Developer options and "Power button instantly locks" stay on until 3.10: 3.3 needs the same connection, and the hour needs the power button to lock. When the trial ends early, 3.10 is done at once (Ending early, at the top of section 3). Airplane mode and the rest of the table are not needed for this run.

Run these steps in order. First run the `ps` check of 3.4, which must print 0: a second device stops `pick`. Unlock the phone, so that `am start` shows the probe.

**If a step stops**, nothing more runs in this attempt. A step stops when a command fails (except the first `uninstall`, which may fail because the probe is not installed, as in 3.3, a `grep` that finds no line, as the top of section 3 says, and a command whose fallback on the screen is then used, as the top of section 3 gives it), when `pick` prints no id (`QN_T` is then empty and `qn_adb` refuses to run), or when the Owner stops. A `sample` or `dump` that failed while the phone stayed connected may first be run again with the same command: it left no file (3.6). The dump before the install is the exception: it is never run again on its own, since the rest of step 1 may already have installed the probe and pressed Play; start again from step 1. Otherwise: if the connection was lost, plug the cable in and let the Owner unlock the phone; if the probe still plays, the Owner presses Stop on its screen; if the stop came during the hand mute, the Owner sets the agreed volume again by hand. Then clear this attempt's folder with `[ -n "$L" ] && rm -rf "$L/first-run"` (only the first run's files; nothing is removed when `L` is not set) and start again from step 1: its `pick` sets `QN_T` anew, and its `uninstall` removes the probe. If 3.1b is not started again at once, the trial ends early (Ending early, at the top of section 3).

1. Install, `pick --record`, Play, and 30 s to sample A:

   ```
   T="$L/first-run"; mkdir -p "$T"
   QN_T=$(python3 -I "$READER" pick --model "$QN_MODEL" --sdk "$QN_SDK")
   qn_adb logcat -d -b crash > /dev/null && echo crash buffer read
   qn_adb uninstall $PKG
   qn_adb logcat -d -b crash | grep -F "$PKG" > "$T/crash-before.txt"
   python3 -I "$READER" dump --transport "$QN_T" --out "$T/dumpsys-audio-before.txt"
   (cd "$L" && qn_adb install probe.apk)
   QN_T=$(python3 -I "$READER" pick --model "$QN_MODEL" --sdk "$QN_SDK" --transport "$QN_T" --record "$T/pick-start.json")
   qn_adb shell cmd media_session volume --stream 3 --get
   qn_adb shell am start -W -n $ACT
   qn_adb shell am broadcast -n $RCV -a quietnook.probe.action.PLAY
   sleep 30
   python3 -I "$READER" sample --transport "$QN_T" --out "$T/sample-A.json"
   qn_adb shell dumpsys power | grep -oE 'mWakefulness=[A-Za-z]+'
   ```

2. Unplug the cable, wait 5 s, and the Owner presses the power button once: 180 s locked and unplugged.
3. The replug, in the order of 3.8:
   1. Plug the cable in without waking the screen.
   2. Wait 5 s, so that the probe logs the replug as W1.
   3. The Owner wakes and unlocks the phone without touching the probe screen, and confirms that the cable is in and the phone is unlocked.
   4. `pick --compare`, the first command below.
   5. Sample B.
   6. The Owner listens and says whether the probe is heard.
   7. The dump after the locked span.

   ```
   QN_T=$(python3 -I "$READER" pick --model "$QN_MODEL" --sdk "$QN_SDK" --compare "$T/pick-start.json")
   python3 -I "$READER" sample --transport "$QN_T" --out "$T/sample-B.json"
   PID=<pid printed for sample A>
   python3 -I "$READER" dump --transport "$QN_T" --pid "$PID" --out "$T/dumpsys-audio.txt"
   ```

4. The hand mute: the Owner, with the phone unlocked, presses volume down to 0, holds 0 for 10 s, and presses volume up to the agreed level again. Wait 10 s, then take the hand-mute dump and read the volume:

   ```
   python3 -I "$READER" dump --transport "$QN_T" --pid "$PID" --out "$T/dumpsys-audio-hand-mute.txt"
   qn_adb shell cmd media_session volume --stream 3 --get
   ```

5. Collect, Stop and uninstall:

   ```
   RUN=<run_id printed for sample A>
   qn_adb shell content read --uri "content://$PKG.probe/run/$RUN" > "$T/run-export.jsonl"
   qn_adb logcat -d -b crash > /dev/null && echo crash buffer read
   qn_adb logcat -d -b crash | grep -F "$PKG" > "$T/crash-after.txt"
   qn_adb shell am broadcast -n $RCV -a quietnook.probe.action.STOP
   qn_adb uninstall $PKG
   ```

**What it collects:** the export, the two samples, the two crash files and the three filtered dumps. Then `inspect` runs twice, with the dump after the locked span and with the hand-mute dump as `--dumpsys-audio`:

```
python3 -I "$READER" inspect --export "$T/run-export.jsonl" --sample-a "$T/sample-A.json" --sample-b "$T/sample-B.json" --crash-before "$T/crash-before.txt" --crash-after "$T/crash-after.txt" --dumpsys-audio-before "$T/dumpsys-audio-before.txt" --dumpsys-audio "$T/dumpsys-audio.txt"
python3 -I "$READER" inspect --export "$T/run-export.jsonl" --sample-a "$T/sample-A.json" --sample-b "$T/sample-B.json" --crash-before "$T/crash-before.txt" --crash-after "$T/crash-after.txt" --dumpsys-audio-before "$T/dumpsys-audio-before.txt" --dumpsys-audio "$T/dumpsys-audio-hand-mute.txt"
```

`inspect` prints `TOOL CHECK ONLY: this is not the trial and judges nothing`, one line per file (`readable, …` or `cannot read: <reason>`), and then the trace report. Its export line holds the number of records and the SDK only: no run id, maker or model. The trace report is one `trace:` line per item, in fixed words and numbers only:

- `trace: dump before|after readable|cannot read`;
- `trace: form early|late|android15|unknown`, the form of the dump given as `--dumpsys-audio`;
- `trace: heading <name> found`, for each required heading (hardening, players, banned, activity, end), or `trace: headings not read` when that dump cannot be read;
- `trace: run player piid <n> state <w> muted <words>`, or `trace: run player none`;
- `trace: run player start found, dump <n> s after it`, `trace: run player start found, dump time not read`, or `trace: run player start not found`: whether the activity log holds the `new player` line of the run's player, and how many seconds after it the dump was taken, by the phone's clock;
- `trace: run mute event source <word> <count>`, or `trace: run mute event none`;
- `trace: run in banned|call/ring|faded out|awaiting yes|no`;
- `trace: run hardening lines <n>`, the refused focus requests of the run's uid, and `trace: run hardening lines new <n>`, those of them that the dump before the install does not hold; a hardening line of the run in another form shows only as the `run` count of the `trace: dropped hardening` line;
- `trace: dropped <section> <n> run <k> mute <m> unread <u>`, and `trace: dropped outside <n>`;
- `trace: run mute seen yes|no`.

Only the `trace:` lines may be sent to the dev, and one more kind of line: when `dump` prints `form unknown`, the runner keeps that `dump:` summary line and may send it to the dev with the `trace:` lines. It names how often each heading was found and, when the five required headings are each there once, whether their order is wrong, in fixed words and numbers only, never text of the dump. The files stay on the Owner's Mac. `inspect` exits 0 when every file is readable, 2 otherwise, and 3, with no list, on a value it cannot handle (as `read`, section 4); it never prints a result row or a RUN line.

**What it decides.**

- Type `--hand-mute-seen yes` only when the hand-mute report shows `run mute seen yes` with source `streamVolume`. Otherwise the hour cannot give a pass.
- The hour starts only after the first phone run's report shows a recognised form (`early`, `late`, or `android15` for the dump before the install), the run's player, the start line of the run's player (`trace: run player start found, dump <n> s after it`, with n a few minutes for the dump after the locked span: never below 0 and never hours, which would mean a changed time zone, 3.1), and the hand mute as a mute.
- When the hour does not start and 3.1b is not run again at once, the trial ends early (Ending early, at the top of section 3).

The form of the dump before the install is on the summary line that `dump` printed for it.

If the form is unknown, a `mute` or `unread` count of a `trace: dropped` line is above 0, `trace: run hardening lines new` is above 0, or the `trace: dropped hardening` line has a `run` count above 0, the hour does not start, and the trial ends early (Ending early, at the top of section 3). The dev reads the counts and the `dump:` summary line of the unknown dump. For an unknown form, a `mute` or `unread` count, or a `run` count in the `trace: dropped hardening` line, the reader is fixed first, in a later change. For `trace: run hardening lines new` above 0, the reader knows the line, a refused focus request of the run: the dev looks at the probe and the phone before another first run. A `run` count above 0 in the `trace: dropped hardening` line, in either report, is a hardening line of the run in a form the reader does not know: it stops us until the reader is fixed. Such a line can stay in the phone's hardening log, so a later hour could also read Can't check yet (section 4). In the `trace: dropped activity` line only, a `run` count above 0 with `mute 0` is normal: on qn-probe-35 both dumps after the run dropped two lines of the run from the activity log, its port and format updates, which report no mute; section 4 names such a line among its known limits. (Corrected on 2026-12-31 after the qn-probe-35 run of this section.) Before deleting the folder, write on the sheet the `--hand-mute-seen` answer decided above, the form of each of the three dumps and the `trace: run player start` line of each report: section 4 takes the answer from the sheet. Then delete the folder:

```
rm -rf "$T"
```

`inspect` has no `--min-window`, and `read` refuses a `--min-window` below 3 600 s for a phone (section 4), so this short run can never be read as a trial: read with the default, its Window row reads Can't check yet for a window of a few minutes, and so does its RUN line.

### 3.2 Record the starting state

Write each value on the trial sheet. These are the recorded values: read them before the Owner changes any setting in 3.4.

```
qn_adb shell getprop ro.product.manufacturer
qn_adb shell getprop ro.product.model
qn_adb shell getprop ro.build.version.release
qn_adb shell getprop ro.build.version.sdk
qn_adb shell getprop ro.build.id
qn_adb shell getprop ro.build.version.security_patch
qn_adb shell settings get global airplane_mode_on
qn_adb shell settings get global wifi_on
qn_adb shell settings get global bluetooth_on
qn_adb shell settings get global zen_mode
qn_adb shell settings get system screen_off_timeout
qn_adb shell cmd media_session volume --stream 3 --get
qn_adb shell date '+%s'; date +%s
qn_adb shell getprop persist.sys.timezone
```

The `date` line prints the phone's clock and then the Mac's clock, in whole seconds since 1970; the last line prints the phone's time zone, such as `Asia/Ho_Chi_Minh`. Write all three: section 4 uses them (the clock rule of the sheet). Fallback for the zone: Settings, Date and time. Fallbacks: if `cmd media_session volume` is missing, open the volume panel and write the media volume step. If a `settings get` line prints `null`, read that setting in Quick Settings. `zen_mode` is 0 (off), 1 (priority), 2 (none) or 3 (alarms); it is only read (3.1).

### 3.3 Install and check the build

The phone is still plugged in since the replug of 3.1b, so `QN_T` is the id that its `pick --compare` printed.

```
(cd "$L" && shasum -a 256 -c probe.apk.sha256)
qn_adb uninstall $PKG
qn_adb logcat -d -b crash > /dev/null && echo crash buffer read
qn_adb logcat -d -b crash | grep -F "$PKG" > "$D/crash-before.txt"
python3 -I "$READER" dump --transport "$QN_T" --out "$D/dumpsys-audio-before.txt"
(cd "$L" && qn_adb install probe.apk)
QN_T=$(python3 -I "$READER" pick --model "$QN_MODEL" --sdk "$QN_SDK" --transport "$QN_T" --record "$D/pick-start.json")
qn_adb shell dumpsys package $PKG | grep -E 'versionName|targetSdk|flags='
qn_adb shell am get-standby-bucket $PKG
qn_adb shell cmd appops get $PKG RUN_ANY_IN_BACKGROUND
qn_adb shell dumpsys deviceidle whitelist | grep -c $PKG
```

The hash check must print `probe.apk: OK` with the value of section 1. `crash-before.txt` is the crash baseline: the crash buffer lines that name the probe before this install (usually none, so the file may be empty). The uninstall comes first, so that a stale install killed by it logs its lines before the baselines are taken. `dump` runs `date` and `dumpsys audio` on the phone, keeps both in memory, and writes only the filtered file (section 4); the raw dump is never saved. It prints one summary line with the form and the kept and dropped counts per section. `dumpsys-audio-before.txt` is the hardening baseline; it is deleted after the reading. If its form is `unknown`, keep the `dump:` summary line, which may be sent to the dev (3.1b), and stop before the hour: the reader cannot read this phone's dumps (3.1b should have shown it); the trial ends early (Ending early, at the top of section 3). If another command of 3.3 fails, do not run it again on its own: start 3.3 again in the next run folder, as in 3.5, or end early. If `QN_T` is empty or the connection was lost, start again at 3.1b. The first `uninstall` may fail because the probe is not installed (on qn-probe-35 it printed `Failure [DELETE_FAILED_INTERNAL_ERROR]`); that is fine, here and in 3.1b. Expect `versionName=m0-` plus the first 12 characters of `$H`, no `DEBUGGABLE` flag, and a whitelist count of 0. Do not change the standby bucket, background permission or battery optimization: they are part of what the check observes.

### 3.4 Set the trial conditions

The Owner sets every row of the table of 3.1 by hand. Fallbacks for all of them: Quick Settings and the volume keys. Do not change the phone's clock, date or time zone until 3.10; airplane mode keeps the network from setting them. Disconnect any paired Bluetooth audio device by turning it off as well. Then the runner reads them:

```
qn_adb shell settings get global airplane_mode_on
qn_adb shell settings get global wifi_on
qn_adb shell settings get global bluetooth_on
qn_adb shell settings get global zen_mode
qn_adb shell cmd media_session volume --stream 3 --get
```

Airplane mode must print 1, and Wi-Fi and Bluetooth 0: airplane mode can leave Wi-Fi and Bluetooth on. **Volume.** The runner reads the media volume, writes the index on the sheet and compares it with the level agreed with the Owner. If they differ, the step stops until the Owner sets the level by hand with the volume keys and a new read matches; the step goes on only when they are equal. The reader does not take the level from the sheet: it reads the media volume from the export (section 4). The probe never changes the device volume itself.

**Before the hour starts**, the runner checks that no emulator is running and that the machine slot covers the whole run, about 80 minutes from here to 3.10, because a second device during the replug stops the run at `pick --compare`. On the Mac, `ps -axo comm= | grep -cE 'qemu-system|/emulator$'` must print 0. The Owner also checks again that no alarm or timer is due in the next 80 minutes. If a check of this section cannot be met now, the trial ends early (Ending early, at the top of section 3).

### 3.5 Start and listen

```
qn_adb shell am start -W -n $ACT
```

The Owner checks that the screen is on, unlocked and shows the probe. Fallback: open the probe from the launcher. Then:

```
qn_adb shell am broadcast -n $RCV -a quietnook.probe.action.PLAY
```

Fallback: press Play on the screen. Wait 30 s. **The Owner confirms hearing the probe** from the speaker: write "heard before: yes" or "no". If no, stop here and find out why before the run. Then delete the dump file of this run folder (`[ -n "$D" ] && rm -f "$D"/dumpsys-audio*.txt`: it holds the numbers of the Owner's other players, and section 4 never reaches an abandoned folder), set `D` to the next run folder (section 1: `run-2`, and so on), make it with `mkdir "$D"`, and start again at 3.3, with the uninstall and new baselines, so that the run gets a new process: Hardening counts every player of the run's process from its first Play, so a mute before the window, such as a volume of 0 raised by hand, would otherwise fail the hour. If the hour is not started again at once, the trial ends early (Ending early, at the top of section 3).

### 3.6 Sample A

```
python3 -I "$READER" sample --transport "$QN_T" --out "$D/sample-A.json"
qn_adb shell cmd media_session volume --stream 3 --get
```

`--transport` makes the reader reach the phone by its transport id; `--target emulator` is for the AVD only (section 5). The reader reads the Mac's `CLOCK_MONOTONIC_RAW` before and after the uptime read, then reads the status row of `$STATUS`, and writes the sample file of section 4. It prints `state`, `run_id`, `pid`, `frames_rendered` and `fgs_type`. Expect `state=playing` and `fgs_type=2`; if not, stop here: start again at 3.3 in the next run folder, as in 3.5, or end early (Ending early, at the top of section 3). `sample` refuses an `--out` file that already exists, before any adb call, and writes its file only when both reads succeeded; a failed `sample` leaves no file and names only the step and the kind of error. To retry, run the same command again. The volume read must still print the agreed level; if not, stop here, as above.

### 3.7 Unplug, then lock

Just before step 1, check that the screen is still on and shows the probe: `qn_adb shell dumpsys power | grep -oE 'mWakefulness=[A-Za-z]+'` prints `mWakefulness=Awake` (the `[A-Za-z]+` leaves out the numeric `mWakefulness=1` line that Android 17 also prints). With a short screen timeout (3.2 recorded `screen_off_timeout`) the screen may already be off; then the power press of step 2 would turn it on, and the run is wasted. If it went off, wake and unlock the phone, check that the probe still plays, and check again.

In this order:

1. Unplug the USB cable.
2. Wait 5 s. The Owner looks at the phone: the screen is on and shows the probe. If the screen is off (the screen timeout can end during these seconds), the Owner wakes and unlocks the phone and sees the probe.
3. The Owner presses the power button once. The screen goes off and the phone locks.

The 5 s wait matters: the window starts at the last screen-off after the unplug record, and Android sends the unplug and screen-off broadcasts separately, so a power press right after unplugging may be recorded first, and the hour then reads "no screen off after unplugging". If unplugging turned the screen on, or the screen went off and was woken in step 2, that is fine: the last screen-off counts. Leave the phone untouched, uncharged and locked for at least 62 minutes.

**Listening during the hour.** At about minutes 20 and 40 of the window the Owner listens without touching the phone, and the runner writes "heard min20: yes" or "no" and "heard min40: yes" or "no" on the sheet.

### 3.8 Replug, sample B, listen

In this order:

1. Plug the cable in without waking the screen.
2. Wait 5 s, so that the probe logs the replug as W1: sample B must come after that record.
3. The Owner wakes and unlocks the phone without touching the probe screen, and confirms that the cable is in and the phone is unlocked.
4. `pick --compare`, the first command below.
5. Sample B.
6. **The Owner listens again** before anything is stopped and writes "heard after: yes" or "no".
7. The dump, the first command of 3.9.

```
QN_T=$(python3 -I "$READER" pick --model "$QN_MODEL" --sdk "$QN_SDK" --compare "$D/pick-start.json")
python3 -I "$READER" sample --transport "$QN_T" --out "$D/sample-B.json"
```

The window ends at W1, the first screen-on or replug after W0, and the reader counts window samples only up to W1, so the unlock after step 2 changes no row. Only a wake before the cable is in would move W1 to the screen-on, which shortens the window by those seconds. If `pick --compare` prints no id, the run stops: a second device, another install, a restart or the wrong phone. The trial then ends early (Ending early, at the top of section 3), with the probe stopped and uninstalled on the phone's screen. Sample B must be taken after the replug, never before: the reader checks that it is later than sample A and, in the same run, at or after W1.

### 3.9 Collect

While the probe still plays (before the Stop of 3.10):

```
RUN=<run_id printed by 3.6>
PID=<pid printed by 3.6>
python3 -I "$READER" dump --transport "$QN_T" --pid "$PID" --out "$D/dumpsys-audio.txt"
qn_adb shell date '+%s'; date +%s
qn_adb shell getprop persist.sys.timezone
qn_adb shell content read --uri "content://$PKG.probe/run/$RUN" > "$D/run-export.jsonl"
qn_adb logcat -d --pid=$PID > "$D/logcat-probe.txt"
qn_adb logcat -d -b crash > /dev/null && echo crash buffer read
qn_adb logcat -d -b crash | grep -F "$PKG" > "$D/crash-after.txt"
qn_adb shell dumpsys activity services $PKG | grep -E 'isForeground|foregroundServiceType'
qn_adb shell dumpsys meminfo $PKG | grep -E 'TOTAL PSS|TOTAL:'
qn_adb shell dumpsys battery
```

Write both clocks and the time zone again, as in 3.2. Last, still before the Stop of 3.10, check that the collected files can be read, so that a cut file does not cost the hour:

```
python3 -I "$READER" inspect --export "$D/run-export.jsonl" --sample-a "$D/sample-A.json" --sample-b "$D/sample-B.json" --crash-before "$D/crash-before.txt" --crash-after "$D/crash-after.txt" --dumpsys-audio-before "$D/dumpsys-audio-before.txt" --dumpsys-audio "$D/dumpsys-audio.txt"
```

It prints and exits as in 3.1b. If the line of the export or the crash file after the run reads `cannot read`, take that file again with its command above while the probe still plays, and run `inspect` again. The dump after the run may be taken again too, while the probe still plays, but only when its line reads `cannot read`, its `dump:` summary or `trace: form` line says `unknown`, or the trace report shows `trace: run player none`; never because of what Hardening would read. Before a retake for `run player none`, compare `PID` with the pid printed for sample A in 3.6. If it was mistyped, set it again, delete `logcat-probe.txt` (it then holds another process's lines) and take that file again with its command above, then retake the dump. If a retake with the right `PID` still shows `run player none`, take no more: go on to section 4, which reads Hardening Can't check yet. Take at most two retakes in all. Each retake goes into a new file: `dumpsys-audio-2.txt`, then `dumpsys-audio-3.txt` and so on, with the `dump` command above and that name (`dump` refuses a file that exists). Then run `inspect` again with the new file as `--dumpsys-audio`. The earlier file stays in `$D` under its own name; only the newest file goes to `inspect` and to `read` (section 4), and the sheet names it. Sample A and sample B, the crash baseline and the dump before the install cannot be taken again. If one of them reads `cannot read`, go on, and section 4 will say what it means. Copy only the `trace:` lines, the `cannot read` reasons and, for a dump of form `unknown`, its `dump:` summary line to the dev.

The reader checks that the export's header names the run of sample A, so a typing error in `RUN` cannot pass. Collect only the probe's own log lines: the full log of a personal phone holds other apps' data. `echo crash buffer read` must print, here and in 3.3: when the read fails, the crash file is empty and reads as 0 lines, which would pass that part of Survival. Here, take the file again; in 3.3 a failed read is a failed command of 3.3. The filtered dumps hold only the probe's lines and the numbers of other players, never another app's name; section 4 still deletes them right after the reading. Keep the other files private; report only derived numbers. `logcat --pid` needs Android 7, which minSdk 24 guarantees.

### 3.10 Stop, uninstall, restore

```
qn_adb shell am broadcast -n $RCV -a quietnook.probe.action.STOP
qn_adb uninstall $PKG
```

Fallbacks: Stop on the probe's screen; uninstall from the launcher. Then the Owner puts each row of the table of 3.1 back by hand to its recorded value, and the runner checks each value again with the commands of 3.2 and compares it with the sheet.

Last, after the final command on the phone: the Owner turns USB debugging and Developer options back to their recorded state, revokes the Mac's authorization if it was new (Developer options, "Revoke USB debugging authorizations", before turning Developer options off), and checks in Settings that Developer options shows the recorded state. Write the result on the sheet.

## 4. Reading the results

```
python3 -I $READER read --export "$D/run-export.jsonl" --sample-a "$D/sample-A.json" --sample-b "$D/sample-B.json" --crash-before "$D/crash-before.txt" --crash-after "$D/crash-after.txt" --dumpsys-audio-before "$D/dumpsys-audio-before.txt" --dumpsys-audio "$D/dumpsys-audio.txt" --heard-before <yes|no> --heard-after <yes|no> --heard-min20 <yes|no> --heard-min40 <yes|no> --hand-mute-seen <yes|no>
```

`read` takes both dump arguments at SDK 35 and at SDK 37 or above: at SDK 35 the two filtered files that `dump` wrote, at SDK 37 the raw dumps of section 5. Write the Owner's answers as `--heard-before`, `--heard-after`, `--heard-min20` and `--heard-min40` (`yes` or `no`), and `--hand-mute-seen` as 3.1b decides it: replace each `<yes|no>` with the answer on the sheet. The line as printed here is refused by the shell, which reads `<` and `|` as a redirect and a pipe and stops at the last `>` with a syntax error before it runs anything, so no answer is typed without looking. When 3.9 took the dump after the run again, give the newest file as `--dumpsys-audio`. If a typing error gives Can't check yet, correct it and read again. Only when the 11 lines are written down, any line that a reason names has been looked at (Inputs, below), and the result is final, delete every `dumpsys audio` file of the run, retakes included, which hold the numbers of the Owner's other players:

```
[ -n "$D" ] && rm -f "$D"/dumpsys-audio*.txt
```

**Inputs.**

- A sample file is one JSON object: `{"target": "device" (`sample --transport`) or "emulator" (`sample --target emulator`), "mac_before_ns": …, "uptime_s": …, "mac_after_ns": …, "status": {the status row}}`. `mac_before_ns` and `mac_after_ns` are the Mac's `CLOCK_MONOTONIC_RAW` around the `/proc/uptime` read, and `status` holds every column of the status row (blueprint, Status row).
- The SDK comes from the export's `device` record. The media volume comes from the export's `state_sample` records. The crash counts are the lines of the two crash files. Hardening comes from the two `dumpsys audio` files, before the install and after the run (below): at SDK 35 the filtered files of `dump`, at SDK 37 or above raw dumps.
- `events_dropped` must be a whole number in sample A and in sample B. A sample where it is missing, `null`, `true` or `false`, or not a whole number, leaves Window at Can't check yet, at every SDK. (Added on 2026-12-31, before any phone run, by probe-trial-reader-muting.)
- `--min-window` is 3 600 s by default. A lower value is accepted only on the emulator, proven as below; otherwise the reader stops with exit 3 and no RUN line.
- **The emulator is proven by the run, not by typing.** The emulator rules (a `--min-window` below 3 600 s, and the Continuity correction below) apply only when both sample files say `"target": "emulator"` and the export's own `device` record names an Android emulator image: `manufacturer` exactly `Google` and `model` exactly `sdk_gphone_x86`, `sdk_gphone_arm64`, `sdk_gphone64_x86_64`, `sdk_gphone64_arm64` or another `sdk_gphone(64)?_(arm64|x86_64|x86)`. qn-probe-37 writes `Google` and `sdk_gphone64_arm64`. A phone reached with `adb -e` (for example over TCP/IP) or a typed `--target emulator` is not enough, and a missing or unclear `device` record counts as a phone. (Added on 2026-12-30, before any phone run, after the review of 935a6af.)
- **Sample B closes the window.** Sample B's `elapsed_ns` must be later than sample A's, and, when sample B has the run ID and PID of sample A and a window was found, its `run_elapsed_ns` must be at or after W1. Otherwise Continuity, Volume and System clock cannot read Pass: a Pass becomes Can't check yet with the reason, and a Fail stays Fail. Sample A's file given twice, or a sample B taken before the replug, therefore cannot pass. (Added on 2026-12-30, before any phone run, after the review of 935a6af.)
- **A form the reader does not know is never read as an answer.** A file in a form the reader does not know (a missing or doubled heading, a player line or a mute line it cannot parse, a banned uids list it cannot parse, a hardening line of the run in an unknown form, a dump after the run without a readable `Current time`) gives Can't check yet with "cannot read" and the reason, never Pass. It is never a Fail by itself; a readable mute of the run in the same dump still fails Hardening (the order, below). A hardening line of another app in an unknown form is not read: an unknown hardening line is the run's when it holds the package or the run's uid as a whole number, in any notation (`(10231)`, `uid:10231`, `u/pid:10231/…`), and a longer number that contains the uid does not count. (Added on 2026-12-30, before any phone run, after the review of 6d31972; the banned uids list and `Current time` after the review of a39e7df; the uid in any notation after a one-time critique of b148519.)
- **No text of a dump is printed.** No reason of `read` or `inspect` quotes a line of a dump or of the export. A reason about a dump gives only the file, the section, the line number and the kind of problem; a reason about the export may name the value of one of its fixed fields, such as the service state `destroyed` or a route type number, which the probe writes from a fixed list. Every line that `read` or `inspect` prints has its control characters replaced by `?`. A value that `read` or `inspect` cannot handle (such as `Infinity` in a sample) stops it with exit 3, no RUN line and only the kind of error; nothing is printed before it. `sample` is not bound by these: its error names the value of the probe's status row it could not read. The Owner can print a dump line on the Mac (`sed -n '<n>p' "$D/dumpsys-audio.txt"`; the reader counts lines as `sed` does, ending each at a line feed only) and decide what to share. (Added on 2026-12-30, before any phone run, after the review of a39e7df; no quoted text at all after a one-time critique of b148519.)
- **Dropped records.** When sample A, sample B or an `events_dropped` record of the export counts a dropped record, a missing `screen`, `power`, `route` or `loop_ended` record would prove nothing, so Window reads Can't check yet, even without coverage. (Added on 2026-12-30, before any phone run, after the review of 6d31972.)
- An argument that names a file the reader cannot read gives Can't check yet for each row that needs it. A missing `--heard-before` or `--heard-after` gives Heard Can't check yet; so does a missing `--heard-min20` or `--heard-min40` below SDK 37.

**Same run.** The export's header `run_id` must equal sample A's `run_id`. When it does not, the reader prints "export is of another run", and no row that reads the export can pass: Window, Route, Volume, Underruns, Hardening and Audio clock read Can't check yet; Survival and Continuity read Fail when the samples alone show it, and Can't check yet otherwise.

**Window.** Times in the export are `t`, ns since run start; a sample's time is its `run_elapsed_ns`. After sample A, P is the first `power` record with `connected=0`. The window starts at W0, the last `screen` record with `on=0` after P that is followed by no `screen on=1` before the window ends, and ends at W1, the first `screen on=1` or `power connected=1` after W0.

**Coverage.** Let N be 99 % of the whole seconds from W0 + 10 s to W1, rounded up: N = ⌈0.99 × floor(W1 − W0 − 10 s)⌉, at least 1. (Changed on 2026-12-30, before any phone run, from floor(W1 − W0 − 10 s) − 2, which left only two samples of slack in an hour and caught nothing that the cumulative frame and underrun counts and the 2 s gap rule do not already catch.) The window from W0 + 10 s to W1 must hold at least N `state_sample` records and at least N `underrun_sample` records; for each kind, the first must lie within 2 s after W0 + 10 s and the last within 2 s before W1. Without coverage, each row that reads window samples (Window, Route, Volume, Survival, Underruns) reads Fail when sample B has the run ID and PID of sample A, and Can't check yet otherwise, except Window, which reads Can't check yet when a record was dropped (above); Survival and Underruns still read Fail then. "Every sample of the window" below always means: coverage holds, and every such sample. The 2 s gap rule of Underruns stays as it is, with no tolerance, and it makes the 99 % slack almost inert: one lost sample normally leaves a gap just above 2 s (the samples are about 1 s apart with some jitter), so Underruns fails. Only a lost sample whose neighbours are both less than 1 s away from it slips through, and the edge rule (first and last sample within 2 s of the window ends) still stops a loss at either end.

The reader prints one line per result below, with its value and Pass, Fail or Can't check yet, then an eleventh line `RUN: Pass`, `RUN: Fail` or `RUN: Can't check yet`, and exits 0, 1 or 2 to match. A person reads these 11 lines, not the export.

Output form: each row line is the row name with a colon, the result, then the value, for example `Window:       Pass             W1-W0 3700.0 s (minimum 3600 s), 3690 state samples, 0 unlocked` or `Hardening:    Can't check yet  not judged at SDK 36: only SDK 35 and SDK 37 or later are read`. When the export cannot be used, one line comes before the rows: `export is of another run`, `export is missing or not readable`, or `sample A is missing: the export's run cannot be checked`. A usage error, including a refused `--min-window`, prints its reason on standard error and exits 3 with no rows and no RUN line. The AVD rehearsal (section 5) records the reader's real lines.

| Result | Pass | Fail | Can't check yet |
|---|---|---|---|
| Window | W1 − W0 ≥ the minimum window, every `state_sample` of the window has `locked=1`, and no record was dropped | No coverage while sample B has A's run ID and PID | Shorter window, a sample with `locked=0`, no `power` record P, no W0 or no W1, or a dropped record (above) |
| Heard | Every Owner answer given is yes, and none is missing that the reader needs | `--heard-before` or `--heard-after` no while the status said playing; `--heard-min20` or `--heard-min40` no, at every SDK, whatever the status said | `--heard-before` or `--heard-after` missing; below SDK 37, `--heard-min20` or `--heard-min40` missing. The value then adds the two answers during the window |
| Route | A `route` record with `type=2` (built-in speaker) before W0, no `route` record with another type up to W1, and `route_type=2` in every `state_sample` of the window | No coverage while sample B has A's run ID and PID | Any other type, or no `route` record before W0 |
| Volume | v, the `music_volume` of the last `state_sample` before W0, is above 0; every `state_sample` of the window has `music_volume` = v; and so does the first `state_sample` at or after sample B's time. Every `render_stats` record of the window has `peak_mdb` at or above −60 000 (−60 dBFS), and no two of them, or a window edge (W0 + 10 s, W1) and the nearest one, are more than 10 s apart | A `render_stats` peak below −60 dBFS (the engine rendered silence), or `render_stats` more than 10 s apart, or no coverage, while sample B has A's run ID and PID | v is 0 or missing, any other value in the window, or no `state_sample` at or after sample B; `render_stats` missing while the PID changed |
| Survival | Sample B has the run ID and PID of sample A; every `state_sample` of the window has `foreground=1`, `fgs_type=2` and `playing=1`; `crash-after.txt` has as many lines as `crash-before.txt`; the `device` record says SDK 29 or above | Another run ID or PID, a sample with `foreground=0`, another `fgs_type` (not judged below SDK 29) or `playing=0`, a `service` record other than `foreground` in the window, another number of crash lines after than before (more or fewer), or no coverage while sample B has A's run ID and PID | Sample A or B missing, a crash file missing, no `device` record, or SDK below 29: the reader then also prints "the trial needs Android 10 (SDK 29) or later" |
| Continuity | `state=playing` in samples A and B, and `frames_rendered(B) − frames_rendered(A) ≥ 0.999 × 48 000 × (elapsed_ns(B) − elapsed_ns(A)) / 10⁹` | Fewer frames, a state other than playing, a `write_short` with `written < 0` or a `loop_ended` record between A and B | Sample A or B missing |
| Underruns | Every `underrun_sample` of the window has `ok=1` and `delta=0`, no two consecutive `underrun_sample` or `state_sample` records are more than 2 s apart, and the status rows' `underruns(B) − underruns(A)` is 0 | A `delta` above 0, `underruns(B) − underruns(A)` other than 0 (a rise covers the lock and the replug, which the window's samples from W0 + 10 s do not; a fall means the count was reset), a gap above 2 s while the PID is unchanged, or no coverage while sample B has A's run ID and PID | A sample with `ok=0`, or a status `underruns` of −1 or missing, and no Fail |
| Hardening | The `device` record says SDK 37 or above; both `dumpsys audio` files are complete and of their moment, as below; no mute of the run is in them; and nothing of the run was pushed out of the two logs. At SDK 35, the rules of *At SDK 35* below, with `--hand-mute-seen yes` | A mute of the run, as below, in the dump after the run, even when another reason to wait is present | SDK 37 or above with either file missing, empty, incomplete, in a form the reader does not know, identical to the other, or not of its moment (including a dump after the run taken before W1, or no window to place it in); a full log that may have lost lines of the run; or no `device` record; each without a readable mute of the run, except the cases of the order below. SDK 36 and below SDK 35 always: "not judged at SDK n" |
| System clock | With d = (uptime_B − uptime_A) − (mid_B − mid_A), mid the midpoint of `mac_before_ns` and `mac_after_ns` of each sample, rtt = `mac_after_ns` − `mac_before_ns`, and u = (rtt_A + rtt_B) / 2 plus 0.02 s (10 ms resolution at each end): \|d\| + u ≤ 1 s | \|d\| − u > 1 s | Otherwise, or a sample missing |
| Audio clock | From the first and last `timestamp` with `ok=1` in the window, at least 3 000 s apart: e = (Δframe_position / 48 000) / (Δts_ns / 10⁹) − 1, printed in ppm and as e × 3 600 s per hour; \|e × 3 600\| ≤ 1 s | \|e × 3 600\| > 1 s | Fewer than two valid timestamps 3 000 s apart |

**Continuity on the emulator only.** The Continuity row above is the phone rule and the only rule for any sample with `"target": "device"`. When the run is proven to be on the emulator (both sample files say `"target": "emulator"` and the export's `device` record names an emulator image, as above; the same guard as a `--min-window` below 3 600 s), the expected rate is 48 000 × (1 + e) frames per second instead of 48 000, with e = (Δframe_position / 48 000) / (Δts_ns / 10⁹) − 1 from the first and last `timestamp` with `ok=1` in the window, at least 180 s apart, and only when |e| ≤ 0.5 %. The 0.999 factor stays. A stall lowers e as well as the frame count, so the correction is trusted only when Underruns reads Pass in the same run; otherwise, or without two such timestamps, or with |e| above 0.5 %, the uncorrected rule applies. A corrected row prints e and says "corrected for the emulator's audio clock". This rule was added after the first AVD rehearsal (section 5): the AVD's audio sink drained about 0.18 % slower than its boot clock, with no underrun, so 48 000 frames per second of boot time was the wrong yardstick there.

**The order: a readable mute first.** A mute of the run that the reader can read is a Fail even when another reason to wait is present (a line it cannot read, no readable `Current time`, a full log, a lost player start, a dump of the wrong moment). Only a pair that cannot be read at all reads Can't check yet before a mute is looked for: a file missing, empty, cut short, not UTF-8 text or incomplete, the two files identical, an unknown line under `players:`, or a banned uids list the reader cannot read. (Stated on 2026-12-30 after a one-time critique of b148519; the reader has worked this way since a39e7df.)

**What Hardening reads.** Read in real `dumpsys audio` files of qn-probe-37 (Android 17, API 37, 2026-12-30) and in `AudioService.java`, `PlaybackActivityMonitor.java`, `AudioPlaybackConfiguration.java` and `HardeningEnforcer.java` of AOSP `android-17.0.0_r2`. (Rewritten on 2026-12-30, before any phone run, after the review of 6d31972; the head reviewed then looked for `Audio routes:`, which no Android 17 dump prints.)

- *Both files.* On SDK 37 or above both dumps are required. Without a readable dump before the install, Hardening reads Can't check yet, even when the dump after the run holds a mute line of the probe: the reader cannot tell a new line from an old one. Rev 1 read only the dump after the run, and failed such a line.
- *Complete.* A complete dump holds, once each, the lines `## Hardening enforcement` (the hardening log), `# Native state caching` (near the end of the dump), `players:`, `banned uids:` and `### Playback activity`, with `## Hardening enforcement` before `# Native state caching`, and no `DUMP TIMEOUT`. The reader checks the order of those two only. The banned uids follow `banned uids:` on its line or on the next lines, up to the next heading, and hold only numbers.
- *Of its moment.* The two files must differ. The dump after the run (3.9, taken before Stop) must list the run's own player under `players:`: a line `AudioPlaybackConfiguration piid:<n> … u/pid:<uid>/<pid of sample A> …`. The dump before the install must show nothing of that PID. So the dump after the run given twice, the dump before given twice, or the two swapped, read Can't check yet, never Pass. Identical files read Can't check yet always, even when they show a mute: the reader stops before it looks for one. The dump after the run must also be of the end of the window: from the `new player` line of the run's listed player (the latest, if several) to the dump's `Current time` line, both in the phone's local time, at least as long as from the export's last `track` record before W0 to W1, less 2 s (`Current time` has whole seconds). Otherwise, or without exactly one `Current time` line the reader can read (`Current time: <day> <month> <date> <hh:mm:ss> <zone> <year>`), or without a window, Hardening reads Can't check yet, unless a readable mute fails it first: a dump taken earlier in the same run cannot show a later mute. The rule subtracts two local times, so it needs a steady clock: 3.4 forbids a change of the clock, date or time zone, and 3.2 and 3.9 write the phone's clock beside the Mac's, and the zone. **The clock rule of the sheet** (a rule of the sheet, not of the reader; rule 17 of the contract, stricter): If the phone's clock minus the Mac's moved by more than 5 s between 3.2 and 3.9, or the time zone changed, a Hardening Pass is written as Can't check yet and the run cannot be a Pass; a Fail of any row stays a Fail. The files hold no steady clock the reader could check this against. Within an hour a phone in airplane mode drifts far less than a second, and each `date` line reads both clocks within about a second, so 5 s leaves room for both; a dump up to 7 s early (these 5 s and the 2 s of the rule) can still pass. A zone change also prints old log lines with other times, so they look new: a Hardening Fail after a zone change may be false, and it stays a Fail; the run is then repeated. (The 5 s and the Fail kept as a Fail: 2026-12-30, after the critique of b148519.) On the real lock-run files of 2026-12-30 the dump came 239.3 s after the player's start and W1 237.4 s after the track. (Added on 2026-12-30, before any phone run, after the review of a39e7df.)
- *The run.* The run's players are those with sample A's PID under `players:` and in the `new player piid:<n> uid/pid:<uid>/<pid>` lines of the playback activity log; the run's uid comes from the same lines.
- *Mutes judged (Fail).*
  - A hardening line in the dump after the run that is not, word for word, in the dump before the install, that names the package or the run's uid, and that reports a step Android took: `AudioHardening background playback muted for`, `AudioHardening volume control for api <n> ignored for` or `AudioHardening focus request for req <n> ignored for`. Each line carries its time to the millisecond, so a line of an earlier install is in both dumps and is not counted. This is a relaxation of the rule of the head reviewed at 935a6af (any line naming the package failed): a line from before the install no longer fails.
  - The run's player under `players:` with `mutedState:` other than `none`.
  - In the playback activity log, for a run player: `player piid:<n> event:muted updated source:` with any source other than `none` (`masterMute`, `streamVolume`, `streamMute`, `opPlayAudio`, `clientVolume`, `volumeShaper`, `portVolume`, `opControlAudio`), `call: muting piid:<n>`, or `banning uid:<run uid>`.
  - The run's uid in the `banned uids:` list. Android pauses the players of a banned uid; it logs `banning uid:` only in its debug builds, so on a normal phone the reader sees a ban in this list, and in the refused start below when a run player tries to start. (Added on 2026-12-30, before any phone run, after the review of a39e7df.)
  - In the playback activity log, `not starting piid:<n>, is banned` for a run player: Android refused its start because its uid is banned. A line of a piid that no player line of either dump ties to an app may still be the run's when the piid is above every piid of the dump before the install (Android numbers players upwards): it reads Can't check yet. Such a line of another app's player, or of an untied piid at or below those of the dump before, is not read. (Added on 2026-12-30, before any phone run, after the critique of b148519.)
  - These catch a mute of a live process that writes no hardening line: on qn-probe-37, `cmd appops set … PLAY_AUDIO ignore` muted the playing probe (`source:opPlayAudio`, `mutedState:opPlayAudio`) with an empty hardening log.
- *Not judged, and why.* `source:none` and `call: unmuting` are unmutes (the start of every player logs `source:none`). `AudioHardening … would be muted for` and `would be ignored for` report a step Android did not take, so they are counted in the value but do not fail; no real `would be` line of the probe has been captured, and the cases use lines built from the source forms, marked as such. Ducking and unducking lower the volume without muting; a fade that ends in silence and is logged as `volumeShaper` is a mute. The Volume row judges the engine's own level, and the device volume is `music_volume`. (Corrected on 2026-12-31, before any phone run, by probe-trial-reader-muting; it said that fades lower the volume without muting.) Lines of other apps are not read.
- *Known limit: PID reuse.* The reader ties a player to the run by sample A's PID only. If a process of another app held that PID after the dump before the install, and a mute of its player is still in the playback activity log, Hardening reads a false Fail. Android hands out PIDs in turn, so that needs the PID counter to wrap within those minutes; a run that fails this way is repeated. The reader does not also match the `package:` of the `new player` line. (Accepted on 2026-12-30.)
- *Below SDK 37, except SDK 35.* At SDK 36, below SDK 35, or without a `device` record, the row reads Can't check yet ("not judged at SDK n: only SDK 35 and SDK 37 or later are read", or "no device record"). It never reads "n/a", and Can't check yet is never a Pass. Before probe-trial-reader-muting the reader printed "n/a" below SDK 37 and took it as a Pass; a Hardening row that reads `n/a` marks that old reader, and that hour is void. (Changed on 2026-12-31, before any phone run.)
- *At SDK 35.* (Added on 2026-12-31, before any phone run, by probe-trial-reader-muting.) Read in the `dumpsys audio` files of the qn-probe-35 AVD (Android 15, API 35, 2026-12-31) and in AOSP `PlaybackActivityMonitor.java`, `AudioPlaybackConfiguration.java`, `FadeOutManager.java` and `HardeningEnforcer.java` at the tags `android-15.0.0_r1` (the early form) and `android-15.0.0_r36` (the late form). No dump of an Android 15 phone or of a Samsung device has been read yet: the early form comes from the qn-probe-35 AVD and AOSP, the late form from AOSP only. One UI may print other forms, or silence a player without a trace.
  - *The files.* `dump` (3.3, 3.9) runs `date` and `dumpsys audio` on the phone and writes one filtered file: the line `QN filtered dumpsys audio 1`, the phone time, the form, the dropped counts per section, and then only the probe's lines, rebuilt from their parts, and the numbers of other players. The raw dump is never saved. A raw dump is of the Android 15 form when `Events log: Hardening enforcement`, `  players:`, `  banned uids:`, `Events log: playback activity as reported through PlayerBase` and `  allowed capture policies:` are each there once, in this order, and the three optional lists lie between `players:` and the activity log; otherwise, or with `## Hardening enforcement` (the Android 17 form) or `DUMP TIMEOUT`, the form is `unknown` and only the header is written. The form is `early` when the player lines print `deviceId:`, `late` when they print `deviceIds:[…]`, and `android15` when there is no player line (a dump before the install). A hardening line in another form is dropped and counted like any other dropped line: nothing of it is written, not even its log time. It counts as the run's when it names the package, the run's uid or its pid (not a piid: the hardening log names apps, not players).
  - *The traces, each with its file, and the form that prints it.*
    - The player line under `players:`, `AudioPlaybackConfiguration piid:<n> … u/pid:<uid>/<pid> state:<s> … mutedState:<words>`: `AudioPlaybackConfiguration.java`, `toString()`, both forms. The mute words: `none`, `master`, `streamVolume`, `streamMute`, `appOps`, `clientVolume`, `volumeShaper` in the early form (r1); `opPlayAudio` in place of `appOps`, and also `portVolume` and `opControlAudio`, in the late form (r36).
    - `new player piid:<n> uid/pid:<uid>/<pid>` and `player piid:<n> event:muted updated source:<words>`: `PlaybackActivityMonitor.java`, the playback activity log, both forms. The source words are `masterMute` and the words of the player line, `appOps` in the early form and `opPlayAudio` in the late form. On qn-probe-35 a normal start logs no `source:` line; the first one comes with the first mute.
    - `call: muting piid:<n> uid:<uid>`, `not starting piid:<n>, is banned` and `banning uid:<uid>`: `PlaybackActivityMonitor.java`, the playback activity log, both forms. `banning uid:` is logged only in debug builds.
    - `fading out player piid:<n> uid/pid:<uid>/<pid> …`: `PlaybackActivityMonitor.java` (`EVENT_TYPE_FADE_OUT`), the playback activity log, both forms.
    - `banned uids:`, `muted player piids due to call/ring:` and `muted players (piids) awaiting device connection:`, with their numbers on the heading line: `PlaybackActivityMonitor.java`, `dump()`, both forms.
    - `faded out players piids:`, a line `uid:<uid> piids:…` per faded app: `FadeOutManager.java`, `FadedOutApp.dump()`, both forms.
    - `Focus request DENIED for uid:<uid> …` in `Events log: Hardening enforcement`: `HardeningEnforcer.java`, both forms. Android 15 logs there only refused focus requests, so there is no full-log rule at SDK 35, and a refused focus request is not a Fail.
  - *Fail*, read in the dump after the run before any reason to wait: the run player's `mutedState` other than `none`; a mute event of a run piid with a source other than `none`, also when a later event reads `none`; `call: muting` of a run piid; the run's uid in `banned uids:`, or `banning uid:` of it; `not starting piid:<n>, is banned` of a run piid; a run piid in the call/ring, faded-out or awaiting lists; `fading out player` of a run piid. A mute word that is in neither list is written as `(unknown)` and fails too.
  - *Can't check yet*, without such a mute: either dump missing, not a filtered file, or of form `unknown`; the two files the same; no run player under `players:` of the dump after the run; the dump before the install shows the run's PID (swapped files); the activity log of the dump after the run no longer holds the `new player` line of a listed run player; a player line, a list line or an activity log line of the dump after the run that `dump` could not read (`unread` above 0; the activity log counts one unread line when its section does not end at `allowed capture policies:`, as after a blank line inside it); a dropped line of the run about a mute (holding `mut`, `ban` or `fad`); a `Focus request DENIED` line of the run's uid that the dump before the install does not hold; any dropped hardening line of the run, such as `AudioHardening background playback muted for` or `AudioHardening volume control for api <n> ignored for` naming the package, also when the dump before the install holds the same line, because nothing of a dropped line is kept to tell it from an old one; the phone time of the dump after the run missing, or that dump taken before the window ended, by the time rule above with the phone time in place of `Current time`; and `--hand-mute-seen` missing or `no`. The dump before the install decides nothing else: its counts are information only.
  - *Pass*: none of the above, and `--hand-mute-seen yes`. A Hardening row at Can't check yet makes `RUN: Can't check yet`: the trial is then not a pass, whatever the other rows say.
  - *Known limits at SDK 35.* (Accepted on 2026-12-31 after the review of 47b4238; the third kind named after the review of 101dcb1, the fourth after the tester's check of da34e46.) Four kinds of line can hold a mute of the run that the reader does not see, so Hardening could read Pass while the run was muted. First, the hardening log ends at its first blank line: a line after a blank line inside that log is not read (AOSP prints no such blank line on Android 15). Second, a line that writes the run's uid in the `u0a<n>` form (`u0a207` for uid 10207) is not tied to the run, in the hardening log or in the activity log; no Android 15 line of these logs is known to use that form. Third, a line of the run in the activity log that holds none of `mut`, `ban` or `fad`, such as `silencing background player piid:<n> uid:<n>` for the run's player (an example made up for the test; no Android 15 line of this kind is known), is dropped and counted with `mute 0`, which the gate of 3.1b calls normal there. Fourth, a hardening line that names only the run's piid, without the package, the run's uid or its pid, is not counted as the run's, because the hardening log names apps, not players; no Android 15 line of this kind is known. Hardening is therefore not the only proof of sound. The samples are no second proof: Volume, Continuity and Underruns judge the probe's own output, which goes on when Android mutes the player. Only the Owner's listening at the start, at about minutes 20 and 40 and at the end (Heard) can show such a mute. If the Owner did not hear the probe at one of the four checks, the run is not a pass, whatever Hardening reads; report that to the dev with the `trace:` lines of 3.9.
  - *What the hand mute proves.* The hand mute of the first phone run proves the reporting path for a volume mute only: that this phone writes the run's `streamVolume` trace when its volume goes to 0. It does not prove that Samsung has no silent path of its own. On qn-probe-35, volume 0 gave `mutedState:streamVolume` and a `source:streamVolume` event; `cmd appops set … PLAY_AUDIO ignore` gave `appOps` in both.
- *Pushed out.* The hardening log keeps its last 50 lines and the playback activity log its last 100 events, oldest out first. When the hardening log of the dump after the run holds 50 lines and shares none with the dump before the install, lines of the run may have been pushed out: Can't check yet. When the playback activity log no longer holds the `new player` line of a run player listed under `players:`, its events may have been pushed out: Can't check yet. While it holds that line, no later event of that player was pushed out. In both cases a readable mute of the run still fails (the order, above).

**The silence floor.** `render_stats` prints the peak of each second of rendered audio in milli-dBFS, and −200 000 for digital silence. The trial preset, rendered by the core `Mixer` on the JVM (2026-12-30, 1 800 one-second intervals, as `RenderLoop` measures them), peaks between −37.2 and −35.5 dBFS in every second, the first one included. The floor of −60 dBFS is about 23 dB below the quietest of those seconds, so it fails only an engine that renders silence or nearly so, never the preset at its own level. The floor judges the engine's output before the device volume; the device volume is the `music_volume` of the same row. (Added on 2026-12-30, before any phone run, after the review of 935a6af.)

`/proc/uptime` has 10 ms resolution, so each uptime reading can be off by up to 0.01 s; the two ends give the 0.02 s in u. `/proc/uptime` counts time in suspend (`CLOCK_BOOTTIME`). `ts_ns` is the `AudioTimestamp` time, which uses `CLOCK_MONOTONIC`; while audio plays the phone does not suspend, so the two agree in the window. The Audio clock row therefore measures the audio clock against the phone's own clock; its drift against the Mac is that row plus the System clock row. The 1 s bounds borrow the proposed M0 clock threshold to read this check; they freeze nothing.

`underruns` counts underruns of the app-level `AudioTrack` buffer only (`getUnderrunCount`); glitches further down the audio path are not seen. Timestamps are read every 10 s, as Google advises 10 s to 60 s once stable; a failed read is recorded with `ok=0`.

**The run passes** only when every row passes: `RUN: Pass`, exit 0. A Hardening row at Can't check yet makes `RUN: Can't check yet`: the trial is then not a pass, whatever the other rows say. Any Fail fails the run: `RUN: Fail`, exit 1. Otherwise the run is `RUN: Can't check yet`, exit 2, and may be repeated on another day.

**Proven before the run.** Criterion `trial-reader-cases` runs `trial_read_test.py`, whose cases (in memory, except the `sample`, `inspect` and exit-code cases, which write temporary files) cover a good run, killed, restarted, stalled, silent, disturbed and logger-dead runs, an export of another run, missing answers, a missing `dumpsys audio` file on SDK 37, and clock and audio clock values inside, outside and on the edge of their bounds; the 99 % coverage rule (exactly N passes, N − 1 fails); the emulator Continuity correction and each of its guards, including a phone record or a missing record with samples typed emulator; sample B that is sample A's file, taken before the unplug or inside the window; a failed or repeated `sample`; underruns around the lock; digital silence; incomplete or old `dumpsys audio` files; a phone below Android 10; real qn-probe-37 dumps reduced to the probe's own lines (normal play Pass, a live mute with no hardening line Fail, the hardening line at force-stop Fail, the dump after Stop Can't check yet); the two dumps given twice or swapped; `would be` lines; a line with only the run's uid; forms the reader does not know; a full hardening log and a playback activity log without the run player's start; a falling underrun count; dropped records; fewer crash lines after; the first or last 30 s of the window missing; a dump taken early in the same run, a dump time on the edge, a missing or unreadable `Current time` or start time, and a dump of January after a start in December; the banned uids list; a mute of a run player that is no longer listed and a uid line of a run whose player is gone; dropped records in sample A; no text of a dump in any reason, with a name without a dot, a Bluetooth device name and a MAC address in the hardening log, under `players:`, in the banned uids list and in the playback activity log; a dump that is not UTF-8 text; the run's uid in other notations and a longer number holding it; the latest start of the run's players, the last `track` record before W0, a `track` record after W0, two `Current time` lines and a dump before the install listing the run's PID; a refused start (`not starting piid:<n>, is banned`) of the run's player, of another app's player, of an untied piid above or at most those of the dump before, in another form, and beside an untied one; the exact line number of each reason about a dump line, as `sed` counts it; a private name on the `banned uids:` heading line and on a run player line without a mute state; a dump before the install with only a `new player` line of the run's PID; `Infinity` in a sample (exit 3) and a lone surrogate in a sample's state (exit 3, nothing printed); a value with a line break never starting a line; and the `inspect` tool check, which reports what leaves Hardening at Can't check yet: at least 25 cases, each asserting the row results this section states. The test exits non-zero on any failed case and prints `TRIAL READER CASES OK <n>` only when all n pass. Break 7 of `named-tests-catch-breaks` shows that the cases can fail: a reader copy that passes every row, skips the run ID check or skips the zero-sample rule makes the test fail. Criterion `trial-reader-cases` names more breaks, each of which must also make the test fail: the correction without the device-record guard, the sample B rule removed, coverage at 90 %, the edge rule removed, and the Hardening rules of contract rev 4. The test file holds its fixtures, the real dumps included, so a copy of the two files is complete. Since probe-trial-reader-muting (2026-12-31) the cases also cover Hardening at SDK 35 in the early and late forms, `dump`, `pick` and `sample` with adb replaced by a stub, Heard during the window, the trace report of the first phone run, and this guide itself; after the review of 6219b33 also, at SDK 35, a hardening line of the run in another form, with and without a uid or a log time and also when the dump before the install holds it, a hardening line of another app that holds the run's piid as a number, an activity line that names only the package, a blank line inside the activity log, two identical filtered files and a missing call/ring or awaiting list, the start line of the run's player in the trace report, every rule option of `read` given through the command line, every stop of `pick` and `sample` on a value that cannot be read, and Ctrl-C; the runner fails on a skipped case, an expected failure or an unexpected success, and runs named cases with `TRIAL READER NAMED CASES OK <k>`.

**Recorded, not judged:** battery level and charge counter at the start and end of the window and their drop per hour; temperature rise; PSS; GC count and bytes over the window; render thread CPU share, the sum of `cpu_ns` over the sum of `wall_ns` of the window's `render_stats` records, printed as a percentage of one core (a value, not a pass rule); worst block time; short writes that completed; `getBufferSizeInFrames`; standby bucket; whether unplugging turned the screen on; master RMS, and the master peak beyond the silence floor of the Volume row; the volume index the Owner chose.

**What this check cannot show:** whether the sound was heard throughout (no recorder), wired or Bluetooth routes, focus loss, route loss, recovery after process death and a second device class. Those stay with later changes and the M0 matrix.

The plan's stop rule applies: if Survival, Continuity, Underruns or Hardening fail, fix the engine or report failure before the Expo shell is built. The result goes into the change 3 PR as engineering evidence.

The throwaway build that proves an Expo SDK 58 module consumes the AAR is part of the early check in the plan but is not covered by this procedure.

## 5. Rehearsal on the probe AVD (criterion `trial-rehearsed-on-avd`)

**Device check, the first step of the rehearsal.** Right before the first `adb -e` command, and again after each emulator restart, `adb devices -l` must show exactly one entry that has no `usb:` field, and its serial must be `emulator-<port>`; do not save that output, which holds serials; then `adb -s emulator-<port> emu avd name` must print `qn-probe-37`. If any of these fails, stop and run nothing. Run no command with the USB flag `-d`, no `adb tcpip`, `adb connect`, `adb pair` or `adb kill-server` during the rehearsal, and give every command that is not in this file `-s emulator-<port>`.

Before the phone run, the tester runs sections 3.2 to 3.10 and section 4 on the probe AVD of section 2, with the APK recorded by `apk-builds-for-head` for the head (its temp folder stands in for `$L`), and with these substitutions:

| Phone step | AVD step |
|---|---|
| `D="$L/run-1"` | `h=$(git rev-parse HEAD \| cut -c1-12); D=.orpus/reports/rehearsal-$h; mkdir -p "$D"` (git-ignored; emulator data holds no personal data), and `rm -rf "$D"` at the end |
| Emulator start (section 2) | As in section 2, with `-no-audio`, after the settle step and the AC preflight |
| `qn_adb` | `adb -e`, after the device check above. `pick` is not run on the AVD: it refuses an emulator. The raw Android 17 dump of the emulator is taken with `adb -e shell dumpsys audio > "$D/dumpsys-audio.txt"` in 3.9, and the same into `"$D/dumpsys-audio-before.txt"` in 3.3, as before probe-trial-reader-muting, because `dump` reads the Android 15 forms only. This path is for the AVD rehearsal at SDK 37, not the phone: the phone at SDK 35 always uses `dump` |
| `sample --transport "$QN_T"` | `sample --target emulator` |
| 3.1 settings table, 3.4 | The tester changes no setting of the AVD for the table: it runs the read commands of 3.4 with `adb -e`, writes what they print on the sheet, and checks only that the media volume is above 0. The AVD has no calls, no Bluetooth device and no network time to keep out |
| 3.1 screen lock | The AVD's swipe lock screen. On the 37.0 google_apis image it starts disabled (`adb -e shell locksettings get-disabled` prints `true`), so the keyguard never locks and Window cannot pass: record the value, run `adb -e shell locksettings set-disabled false` before 3.2, and set the recorded value back after 3.10. Wake and dismiss the keyguard (section 2) before 3.5 and before the uninstall of 3.10. **Check after 3.7:** 15 s after the power key, `adb -e shell content read --uri "content://$PKG.probe/run/$RUN" \| grep '"k":"state_sample"' \| tail -n 10 \| grep -c '"locked":1'` must print 10 (`RUN` from sample A). Confirmed on 2026-12-30 on a fresh boot with `-no-audio`: `set-disabled false`, then `KEYCODE_SLEEP`, showed the keyguard and 10 of 10 samples with `locked=1`; no PIN was needed. **Fallback, on qn-probe-37 only, never on a phone:** if the check prints less than 10, wake and dismiss, run `adb -e shell locksettings set-pin 1357`, press the power key again and repeat the check; after 3.10 wake the AVD, run `adb -e shell locksettings clear --old 1357`, and check that `adb -e shell locksettings verify` prints `Lock credential verified successfully` with no PIN given, which shows that no PIN is left. The fallback has not been needed so far and has not been run |
| 3.1 Developer options, 3.10 revoke | Not needed: the AVD has adb on |
| 3.5, 3.7 and 3.8 listening | An agent cannot listen: see below |
| 3.7 unplug | `adb -e emu power ac off` and `adb -e emu power status discharging`. Before 3.5, `adb -e shell dumpsys battery` must show `AC powered: true`; if not, run `adb -e emu power ac on` and `adb -e emu power status charging` first. An AVD that is already off AC sends no disconnect broadcast, so the export has no `power` record P and the window cannot be found |
| 3.2 and 3.9 clocks | `adb -e shell date +%s; date +%s` and `adb -e shell getprop persist.sys.timezone`. Write both clocks and the zone, and apply the clock rule of the sheet (section 4) before judging the rows, as on the phone. These two `adb -e` lines have not yet been run on qn-probe-37: the rehearsal runs them first and records what they print |
| 3.7 wait 5 s and look | `sleep 5`, then `adb -e shell dumpsys power \| grep -oE 'mWakefulness=[A-Za-z]+'` must print `mWakefulness=Awake` (on qn-probe-37, 2026-12-31, `grep -E 'mWakefulness='` printed that line and a second one, `mWakefulness=1`). If it prints `Asleep` or `Dozing`, run `adb -e shell input keyevent KEYCODE_WAKEUP` and `adb -e shell wm dismiss-keyguard`, check `Awake` again, then go on to the power key. This branch has not yet been run on qn-probe-37 |
| 3.7 power button | `adb -e shell input keyevent KEYCODE_POWER` (or `KEYCODE_SLEEP`, which always turns the screen off) |
| 62 minutes | 250 s, timed from the power key of 3.7 to the replug of 3.8. The reader's floor stays `--min-window 180`, the span the Continuity correction needs between two timestamps; 250 s leaves room for it inside W0 + 10 s to W1 |
| 3.8 replug | `adb -e emu power ac on` and `adb -e emu power status charging`, then `sleep 5` before sample B. On qn-probe-37, 2026-12-31, a sample B taken right after these two commands came 0.3 s before the probe's replug record, and Volume, Continuity and System clock read Can't check yet |
| Section 4 | Add `--min-window 180`. Each `dumpsys audio` file is the raw dump of the `qn_adb` row above; the AVD reports SDK 37 |

**Listening answers are typed test inputs.** An agent tester cannot listen. The tester runs the reader three times on the same files: with `--heard-before yes --heard-after yes` (Heard must read Pass), with `--heard-before yes --heard-after no` (Heard must read Fail), and with both left out (Heard must read Can't check yet). The evaluation says: answers typed without listening; Heard exercises the reader only; audibility is the Owner's on the phone.

Window, Route, Volume, Survival, Continuity, Underruns, Hardening and System clock must read Pass, and Heard must read as the typed answers say. Audio clock is the one row that cannot pass on the AVD: a 250 s window cannot hold two timestamps 3 000 s apart, so it reads Can't check yet, and the rehearsal's RUN line reads `RUN: Can't check yet` with exit 2; that is expected. Each of the eight rows has read Pass on qn-probe-37: Continuity in the second rehearsal below, with the correction, and the other seven on 2026-12-30 in a short fresh run read by this head's reader (a 218 s window, `-no-audio`, Hardening on real dumps). That short run read Continuity Fail (0.26 s short, e −699 ppm). It skipped the settle step of section 2; Play came 65 s after `sys.boot_completed` and 10 s after the install, and the whole deficit lies in the first 40 s after Play, where the render loop ran at 32 000 to 53 000 frames per second (the tester's per-interval means: 43 915 in 0 to 20 s, 46 921 in 20 to 40 s, 47 940 after). Sample A came 22 s after Play, inside that stretch. So the cause may be the app's first seconds (dexopt, JIT) as much as the guest's boot, and that the settle step prevents it is not proven. The 30 s wait of 3.5 stays as written: the rehearsal takes sample A after it, and a Continuity Fail is reported with its per-second deficit, not rerun. Every row and the RUN line must print, every changed setting must be restored, and each fallback that was used is written on the sheet.

Observed on qn-probe-37, 2026-12-30, engineering evidence only:
- `cmd media_session volume --set` left the media index unchanged on the AVD. The volume-key fallback works; the first key press only opens the volume panel.
- The AVD's audio clock ran slow: the `timestamp` records gave −1 975 ppm with `-no-audio` and −1 771 ppm with emulator audio on, both with 0 underruns. Continuity needed 0.999 of 48 000 frames per second, so the first rehearsal's Continuity read Fail whether or not emulator audio was on (run 3: 12 025 440 frames over 251.0 s against 12 036 679). The track's writes block on a sink that drains about 0.18 % slow; the render thread is not the cause. That failure is why the emulator-only Continuity rule of section 4 was added afterwards; the phone rule did not change. The Owner's phone, whose audio clock the Audio clock row measures, is not judged by this.
- A second rehearsal on fresh data, after the rule was written, with `-no-audio`: Continuity read Pass with e −804 ppm (11 820 960 frames over 246.4 s against 11 805 407 corrected), Underruns Pass with 232 samples and a largest gap of 1.0 s; spoil (b) still read Continuity Fail with the correction applied, and spoil (a), with Underruns at Fail, got no correction. That run skipped row 3.1, so the keyguard never locked and Window read Can't check yet; it is not a full rehearsal.
- Real `dumpsys audio` files, 2026-12-30, fresh boot with `-no-audio`: every dump held `## Hardening enforcement` and `# Native state caching` and none held `Audio routes:`; the playing probe was listed as `u/pid:10231/<pid> state:started … mutedState:none`; its player was gone 5 s after Stop; `cmd appops set … PLAY_AUDIO ignore` muted the live probe with no hardening line (`source:opPlayAudio`); `am force-stop` of the probe playing in the background logged `AudioHardening background playback muted for quietnook.internal.probe.nativeshell (10231), level: partial, reason: 6, usage: USAGE_MEDIA`. The cases hold these dumps, reduced to the probe's own lines.
- The same boot first ran the emulator criteria. Each `am force-stop` of `emu-play-stop-lock-kill` logs one `AudioHardening background playback ... muted` line for the package as the killed process is torn down, and `dumpsys audio` keeps it, so a rehearsal on that boot reads Hardening Fail from lines older than its own install (the sheet's "AudioHardening lines before install" shows them). Rehearse on a fresh boot, or before the criteria. Since the review of 935a6af the reader counts only lines that are not in the dump taken before the install (section 4), so these old lines no longer give a false Fail.
- A short dev run on 2026-12-31 (not the rehearsal, a 254 s window, the APK of 079ab92), with the settle step in full: the load fell below the 4 CPUs 2 min 14 s after boot, and Play came 2 min 22 s after boot. Every second of the first 60 s after Play rendered 48 000 frames, the audio clock read 0 ppm, and Continuity counted 12 544 800 frames against 12 529 982 needed. The device check, the clock and zone lines (both differences 0 s, zone unchanged), the dump before the install, the lock check (10 of 10 samples locked), the 5 s wait and screen check, `inspect` before the Stop (exit 0) and the restore ran as written. Sample B, taken at once after the replug, came 0.3 s before the replug record, so Volume, Continuity and System clock read Can't check yet; row 3.8 now waits 5 s.

The tester then makes three spoiled copies in `$D`, with the exact commands in the criterion, and runs the reader on each with the same other arguments: (a) the `state_sample` and `underrun_sample` records of 30 s of the window removed: Survival or Underruns must read Fail; (b) sample B's `frames_rendered` lowered by just over 1 % of the frames between A and B: Continuity must read Fail; (c) every `route` record and `route_type` field removed: Route must read Can't check yet. No spoiled copy may print Pass for its spoiled row or `RUN: Pass`. Spoil (b) edits the sample file format of section 4 (`status.frames_rendered`); a change to that format changes spoil (b) in the same commit. The tester records the reader's 11 lines and exit codes, and the restore check, in the evaluation, then removes `$D`.
