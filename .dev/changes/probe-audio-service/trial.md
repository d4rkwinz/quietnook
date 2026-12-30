# Early device check and emulator smoke: probe-audio-service

Draft, revised 2026-12-30 after the critique of 062fe0e. Task 6.2 writes `trial_read.py` and fills in the exact output forms after the AVD rehearsal.

**Evidence boundary.** Everything here is engineering evidence only. The early device check is outside the Expo and native comparison (plan, rule 9): its numbers are never reported for either candidate, and they do not count for QN-01, QN-02 or an M0 threshold. Phone results are not merge criteria. Without a recorder, the check shows that audio was submitted to the built-in speaker and presented without interruption, and that the Owner heard it before and after the window. It does not show that the sound was heard throughout.

**Question it answers.** On the Owner's phone, on its built-in speaker, locked and unplugged for 60 minutes: does the probe process stay alive and in the foreground, does it keep rendering in real time, are there underruns in the app's buffer, is the app silenced by Android 17's background audio rules, and how far do the phone's boot clock and its audio clock drift? It also records drain, temperature, memory, GC and render CPU, without judging them.

**Rule for every result: an absent record is never a pass.** Each Pass below names the records that must be present. A record that is missing where the rule needs it gives Fail when the process was alive (same run ID and PID), and Can't check yet otherwise.

Names used below:

```
PKG=quietnook.internal.probe.nativeshell
ACT=$PKG/quietnook.probe.app.ProbeActivity
RCV=$PKG/quietnook.probe.engine.command.ProbeCommandReceiver
STATUS=content://$PKG.probe/status
READER=.dev/changes/probe-audio-service/trial_read.py
```

`$READER` is run with `python3 -I` from the repository root. It never writes inside the repository; every file it writes goes into `$D`.

## 1. Build the APK for the head and record its hash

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

Both `git status` lines printed nothing: the build is from the head, with no local change, and changed no tracked file. The APK's version name is `m0-` plus the first 12 characters of `$H`, which section 3.3 checks on the phone. Do not rebuild for the phone run. Set `D` to a new folder for this run and copy the APK in:

```
D=$(mktemp -d)
cp "${TMPDIR:-/tmp}/qn-probe-$H/probe.apk" "$D/probe.apk"
shasum -a 256 "$D/probe.apk"
```

The printed value must equal the SHA-256 in the evaluation of that head. Write `$H` and the value on the trial sheet. If the phone run uses another Mac, copy the file over and compare the value there. This APK is not the same file as the one CI built: each machine signs with its own debug key, and CI keeps no copy. Keep `$D` and every file collected below outside the repository.

**Before every install**, run `shasum -a 256 "$D/probe.apk"` again and compare it with the value in the evaluation. A different value stops the check.

## 2. Emulator smoke (tester, merge criteria)

A dedicated probe AVD, never an emulator someone else uses:

```
sdkmanager "system-images;android-37.0;google_apis;arm64-v8a" "emulator" "platform-tools"
avdmanager create avd -n qn-probe-37 -k "system-images;android-37.0;google_apis;arm64-v8a"
emulator -avd qn-probe-37 -no-snapshot -no-boot-anim
```

Start it with audio enabled (no `-no-audio`), wait for boot (`adb -e wait-for-device`, then `adb -e shell getprop sys.boot_completed` prints 1), and run only one emulator. `adb -e emu avd name` must print `qn-probe-37`; every emulator criterion checks this first. Then run criterion `apk-builds-for-head` once for the head, and criteria `apk-manifest-exact`, `emu-play-stop-lock-kill` and `emu-play-refused-in-background` as written in [criteria.json](criteria.json), which use that one APK, and the rehearsal of section 5. Delete the AVD afterwards if it is not kept for later changes: `avdmanager delete avd -n qn-probe-37`.

## 3. Early device check (Owner's phone)

Every command that may be missing on the phone's Android version has a fallback on the screen, given after it. When the fallback is used, write "on screen" on the sheet beside the value.

### 3.1 Before the day

- The Owner answers plan O7 (phone model, Android version) and agrees to O4 (probe app only, Do Not Disturb, airplane mode, Wi-Fi and Bluetooth off, no personal data read, uninstall and restore at the end). The Owner also agrees that the probe plays aloud on the speaker for over an hour (proposal, Q10), and says whether the model name may appear in the public PR (Q8).
- The phone has a screen lock (at least swipe) and "Power button instantly locks" on, so the keyguard locks when the screen goes off. Without a lock screen the keyguard never locks and the run cannot be read.
- The Owner turns on Developer options and USB debugging, notes whether they were on before, and accepts "Always allow from this computer" when the Mac first connects.
- **Unplug check, 2 minutes.** With the probe not yet installed: unplug the cable, press the power button, wait 2 minutes, plug it in without waking the screen, and run `adb -d shell cat /proc/uptime`. Then look at the screen: write down whether unplugging turned the screen on, and whether adb answered while the phone was locked. If adb did not answer while locked, sample B in 3.8 is taken after the Owner unlocks the phone; the window has already ended at the replug, so this is allowed.
- Mac: platform tools (`adb`), Python 3.9 or later, the APK and sheet of section 1. Keep the Mac on power, lid open and awake for the whole run, in a separate terminal: `caffeinate -dimsu`. The reader uses the Mac's `CLOCK_MONOTONIC_RAW`, which keeps counting if the Mac sleeps anyway.
- Room: phone flat on a table, away from heat and from the charger, where the Owner can hear it at the start and at the end. Charge to about 80 % (record the start value; it is not a gate for this check).

### 3.2 Record the starting state

Write each value on the trial sheet. Never save the output of `adb devices`, which holds the serial.

```
adb -d shell getprop ro.product.manufacturer
adb -d shell getprop ro.product.model
adb -d shell getprop ro.build.version.release
adb -d shell getprop ro.build.version.sdk
adb -d shell getprop ro.build.id
adb -d shell getprop ro.build.version.security_patch
adb -d shell settings get global airplane_mode_on
adb -d shell settings get global wifi_on
adb -d shell settings get global bluetooth_on
adb -d shell settings get global zen_mode
adb -d shell settings get system screen_off_timeout
adb -d shell cmd media_session volume --stream 3 --get
adb -d logcat -g
```

Fallbacks: if `cmd media_session volume` is missing, open the volume panel and write the media volume step. If a `settings get` line prints `null`, read that setting in Quick Settings.

`zen_mode` is 0 (off), 1 (priority), 2 (none) or 3 (alarms); 3.10 restores it. On Android 17 (SDK 37) also record the audio hardening lines before the probe is installed: `adb -d shell dumpsys audio | grep -c AudioHardening`. This check does not change the hardening mode.

### 3.3 Install and check the build

```
shasum -a 256 "$D/probe.apk"
adb -d uninstall $PKG
adb -d install "$D/probe.apk"
adb -d shell dumpsys package $PKG | grep -E 'versionName|targetSdk|flags='
adb -d shell am get-standby-bucket $PKG
adb -d shell cmd appops get $PKG RUN_ANY_IN_BACKGROUND
adb -d shell dumpsys deviceidle whitelist | grep -c $PKG
```

The hash must equal the line from section 1. The first `uninstall` may say the package is unknown; that is fine. Expect `versionName=m0-` plus the first 12 characters of `$H`, no `DEBUGGABLE` flag, and a whitelist count of 0. `get-standby-bucket` needs Android 9; below that, write "n/a". Do not change the standby bucket, background permission or battery optimization: they are part of what the check observes.

### 3.4 Set the trial conditions

```
adb -d shell cmd connectivity airplane-mode enable
adb -d shell svc wifi disable
adb -d shell svc bluetooth disable
adb -d shell cmd notification set_dnd priority
adb -d shell cmd media_session volume --stream 3 --set <index>
adb -d logcat -G 16M
```

Fallbacks: airplane mode, Wi-Fi, Bluetooth and Do Not Disturb (priority) in Quick Settings; media volume with the volume keys. Airplane mode can leave Wi-Fi and Bluetooth on, so read both again with the `settings get` lines of 3.2 and check they print 0. Then check `zen_mode` prints 1. Disconnect any paired Bluetooth audio device by turning it off as well.

`<index>` is about half the maximum unless the Owner chooses another comfortable level; write it down. The probe never changes the device volume itself.

### 3.5 Start and listen

```
adb -d shell am start -W -n $ACT
```

The Owner checks that the screen is on, unlocked and shows the probe. Fallback: open the probe from the launcher. Then:

```
adb -d shell am broadcast -n $RCV -a quietnook.probe.action.PLAY
```

Fallback: press Play on the screen. Wait 30 s. **The Owner confirms hearing the probe** from the speaker: write "heard before: yes" or "no". If no, stop here and find out why before the run.

### 3.6 Sample A

```
python3 -I $READER sample --adb -d --out "$D/sample-A.json"
```

The reader reads the Mac's `CLOCK_MONOTONIC_RAW` before and after `adb -d shell cat /proc/uptime`, then reads the status row with `adb -d shell content query --uri $STATUS`, and writes both, with the round trip, to the file. It prints `state`, `run_id`, `pid`, `frames_rendered` and `fgs_type`. Expect `state=playing` and `fgs_type=2`; if not, stop here.

### 3.7 Unplug, then lock

In this order, without a pause:

1. Unplug the USB cable.
2. The Owner presses the power button once. The screen goes off and the phone locks.

Leave the phone untouched, uncharged and locked for at least 62 minutes. If unplugging turned the screen on, that is fine: the window starts at the screen-off of step 2.

### 3.8 Replug, sample B, listen

Plug the cable in. Do not wake the screen.

```
python3 -I $READER sample --adb -d --out "$D/sample-B.json"
adb -d shell cmd media_session volume --stream 3 --get
```

If adb does not answer while the phone is locked (see the unplug check of 3.1), the Owner unlocks the phone and the commands run then; fallback for the volume: the volume panel. **The Owner listens again** before anything is stopped and writes "heard after: yes" or "no".

### 3.9 Collect

```
RUN=<run_id of sample A>
PID=<pid of sample A>
adb -d shell content read --uri "content://$PKG.probe/run/$RUN" > "$D/run-export.jsonl"
adb -d logcat -d --pid=$PID > "$D/logcat-probe.txt"
adb -d logcat -d -b crash | grep -c $PKG
adb -d shell dumpsys activity services $PKG | grep -E 'isForeground|foregroundServiceType'
adb -d shell dumpsys meminfo $PKG | grep -E 'TOTAL PSS|TOTAL:'
adb -d shell dumpsys battery
```

On Android 17 (SDK 37) only:

```
adb -d shell dumpsys audio > "$D/dumpsys-audio.txt"
grep -c . "$D/dumpsys-audio.txt"
grep AudioHardening "$D/dumpsys-audio.txt" | grep -c $PKG
```

Collect only the probe's own log lines: the full log of a personal phone holds other apps' data. `dumpsys-audio.txt` names other apps too: the reader counts its lines and the probe's hardening lines, and the file is deleted after the reading of section 4. Keep the other files private; report only derived numbers. `logcat --pid` needs Android 7, which minSdk 24 guarantees.

### 3.10 Stop, uninstall, restore

```
adb -d shell am broadcast -n $RCV -a quietnook.probe.action.STOP
adb -d uninstall $PKG
adb -d shell cmd connectivity airplane-mode disable
adb -d shell svc wifi enable
adb -d shell svc bluetooth enable
adb -d shell cmd notification set_dnd <mode>
adb -d shell cmd media_session volume --stream 3 --set <recorded index>
adb -d logcat -G <recorded size>
```

Skip the airplane, Wi-Fi or Bluetooth line when that setting had the same value at 3.2. `<mode>` restores the recorded `zen_mode`: 0 `off`, 1 `priority`, 2 `none`, 3 `alarms`. Fallbacks: Quick Settings and the volume keys; uninstall from the launcher. Turn USB debugging and Developer options back to their recorded state, and revoke the Mac's authorization if it was new. Check each value again with the commands of 3.2 and compare it with the sheet.

## 4. Reading the results

```
python3 -I $READER read --export "$D/run-export.jsonl" --sample-a "$D/sample-A.json" --sample-b "$D/sample-B.json" --min-window 3600 --heard-before yes --heard-after yes --volume-index <index> --crash-count <n> --sdk <sdk> [--audio-lines <n> --hardening-lines <n>]
```

The reader prints one line per result below, with its value and Pass, Fail or Can't check yet. A person reads the 10 lines, not the export.

**Window.** After sample A, P is the first `power` record with `connected=0`. The window starts at W0, the last `screen` record with `on=0` after P that is followed by no `screen on=1` before the window ends, and ends at W1, the first `screen on=1` or `power connected=1` after W0. All times come from the export.

| Result | Pass | Fail | Can't check yet |
|---|---|---|---|
| Window | W1 − W0 ≥ 3 600 s, and every `state_sample` from W0 + 10 s to W1 has `locked=1` | — | Shorter window, a sample with `locked=0`, no P or no W0 |
| Heard | Both Owner answers are yes | Either answer is no while the status said playing | An answer is missing |
| Route | A `route` record with `type=2` (built-in speaker) before W0, no `route` record with another type up to W1, and `route_type=2` in every `state_sample` of the window | — | Any other type or a missing route sample |
| Volume | `music_volume` equals the index of 3.4 in every `state_sample` of the window, and the reading at B equals it | — | Any other value, 0 included, or a missing reading |
| Survival | Sample B has the run ID and PID of sample A; every `state_sample` of the window has `foreground=1`, `fgs_type=2` and `playing=1`; crash count 0 | Another run ID or PID, a sample with `foreground=0`, another `fgs_type` or `playing=0`, a `service` record other than `foreground` in the window, or a crash | Sample A or B missing |
| Continuity | `state=playing` in samples A and B, and `frames_rendered(B) − frames_rendered(A) ≥ 0.999 × 48 000 × (elapsed_ns(B) − elapsed_ns(A)) / 10⁹` | Fewer frames, a state other than playing, a `write_short` with `written < 0` or a `loop_ended` record between A and B | Sample A or B missing |
| Underruns | Every `underrun_sample` of the window has `ok=1` and `delta=0`, and no two consecutive samples are more than 2 s apart | A `delta` above 0, or a gap above 2 s between `underrun_sample` or `state_sample` records while the PID is unchanged | A sample with `ok=0` and no Fail |
| Hardening (SDK 37 only) | The `dumpsys audio` file has lines and none of its `AudioHardening` lines names the package | One or more such lines | The file is empty or missing; below SDK 37 the line reads "n/a" |
| System clock | With d = (uptime_B − uptime_A) − (mid_B − mid_A), mid the midpoint of the Mac clock around each uptime read, and u = (rtt_A + rtt_B) / 2 + 0.02 s: \|d\| + u ≤ 1 s | \|d\| − u > 1 s | Otherwise, or a sample missing |
| Audio clock | From the first and last `timestamp` with `ok=1` in the window, at least 3 000 s apart: e = (Δframe_position / 48 000) / (Δts_ns / 10⁹) − 1, printed in ppm and as e × 3 600 s per hour; \|e × 3 600\| ≤ 1 s | \|e × 3 600\| > 1 s | Fewer than two valid timestamps 3 000 s apart |

The 0.02 s in u is the 10 ms resolution of `/proc/uptime` at each end. `/proc/uptime` counts time in suspend (`CLOCK_BOOTTIME`). `ts_ns` is the `AudioTimestamp` time, which uses `CLOCK_MONOTONIC`; while audio plays the phone does not suspend, so the two agree in the window. The Audio clock row therefore measures the audio clock against the phone's own clock; its drift against the Mac is that row plus the System clock row. The 1 s bounds borrow the proposed M0 clock threshold to read this check; they freeze nothing.

`underruns` counts underruns of the app-level `AudioTrack` buffer only (`getUnderrunCount`); glitches further down the audio path are not seen. Timestamps are read every 10 s, as Google advises 10 s to 60 s once stable; a failed read is recorded with `ok=0`.

**The run passes** only when every row passes (Hardening "n/a" below SDK 37). Any Fail fails the run. Otherwise the run is Can't check yet and may be repeated on another day.

**Recorded, not judged:** battery level and charge counter at the start and end of the window and their drop per hour; temperature rise; PSS; GC count and bytes over the window; render thread CPU over wall time; worst block time; short writes that completed; `getBufferSizeInFrames`; standby bucket; whether unplugging turned the screen on; master peak and RMS.

**What this check cannot show:** whether the sound was heard throughout (no recorder), wired or Bluetooth routes, focus loss, route loss, recovery after process death and a second device class. Those stay with later changes and the M0 matrix.

The plan's stop rule applies: if Survival, Continuity, Underruns or Hardening fail, fix the engine or report failure before the Expo shell is built. The result goes into the change 3 PR as engineering evidence.

The throwaway build that proves an Expo SDK 58 module consumes the AAR is part of the early check in the plan but is not covered by this procedure.

## 5. Rehearsal on the probe AVD (criterion `trial-rehearsed-on-avd`)

Before the phone run, the tester runs sections 3.2 to 3.10 and section 4 on the probe AVD of section 2, with these substitutions:

| Phone step | AVD step |
|---|---|
| `adb -d` | `adb -e`, after `adb -e emu avd name` prints `qn-probe-37` |
| 3.1 screen lock | If the AVD has no lock screen: `adb -e shell locksettings set-pin 1234`, and `adb -e shell locksettings clear --old 1234` at the end of 3.10 |
| 3.5 and 3.8 listening | The tester listens on the Mac's speaker and answers |
| 3.7 unplug | `adb -e emu power ac off` and `adb -e emu power status discharging` |
| 3.7 power button | `adb -e shell input keyevent KEYCODE_POWER` |
| 62 minutes | 4 minutes |
| 3.8 replug | `adb -e emu power ac on` and `adb -e emu power status charging` |
| Section 4 | `--min-window 180` |

The emulator's route type may not be 2 and its hardening state is not the phone's; those rows may read Can't check yet in the rehearsal. Every other row must print, every changed setting must be restored, and each fallback that was used is written on the sheet. The tester records the reader's 10 lines and the restore check in the evaluation.
