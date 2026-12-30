# Early device check and emulator smoke: probe-audio-service

Draft, 2026-12-30. Task 6.2 fills in the exact output forms after the emulator run.

**Evidence boundary.** Everything here is engineering evidence only. The early device check is outside the Expo and native comparison (plan, rule 9): its numbers are never reported for either candidate, and they do not count for QN-01, QN-02 or an M0 threshold. Phone results are not merge criteria.

**Question it answers.** On the Owner's phone, on speaker, locked and unplugged for 60 minutes: does the probe process survive, are there new underruns, and how far does the phone's elapsed clock drift from the Mac's? It also records drain, temperature, memory, GC and render CPU, without judging them.

Names used below:

```
PKG=quietnook.internal.probe.nativeshell
ACT=$PKG/quietnook.probe.app.ProbeActivity
RCV=$PKG/quietnook.probe.engine.command.ProbeCommandReceiver
STATUS=content://$PKG.probe/status
EXPORT=content://$PKG.probe/run/<run id of sample A>
```

## 1. Get the APK without building

From a checkout of the PR head, with `gh` signed in:

```
H=$(git rev-parse HEAD)
D="${TMPDIR:-/tmp}/qn-probe-$H"
gh run download --name "probe-android-$H" --dir "$D"
(cd "$D" && shasum -a 256 -c SHA256SUMS)
```

Record the SHA-256 lines of the APK, the AAR and the core JAR. Keep `$D` and every file collected below outside the repository.

## 2. Emulator smoke (tester, merge criteria)

A dedicated probe AVD, never an emulator someone else uses:

```
sdkmanager "system-images;android-37.0;google_apis;arm64-v8a" "emulator" "platform-tools"
avdmanager create avd -n qn-probe-37 -k "system-images;android-37.0;google_apis;arm64-v8a"
emulator -avd qn-probe-37 -no-snapshot -no-boot-anim
```

Start it with audio enabled (no `-no-audio`), wait for boot (`adb -e wait-for-device` and `adb -e shell getprop sys.boot_completed` = 1), and run only one emulator. Then run criteria `emu-play-locked-smoke` and `emu-play-refused-in-background` as written in [criteria.json](criteria.json). Delete the AVD afterwards if it is not kept for later changes: `avdmanager delete avd -n qn-probe-37`.

## 3. Early device check (Owner's phone)

### 3.1 Before the day

- The Owner answers plan O7 (phone model, Android version) and agrees to O4 (probe apps only, Do Not Disturb, airplane mode, no personal data read, uninstall and restore at the end).
- The Owner turns on Developer options and USB debugging, and notes whether they were on before, so they can be restored.
- Mac: platform tools (`adb`), Python 3, the artifact of section 1. Keep the Mac awake for the whole run in a separate terminal: `caffeinate -dimsu`.
- Room: nobody listening, phone flat on a table, away from heat and from the charger. Charge to about 80 % (record the start value; it is not a gate for this check).

### 3.2 Record the starting state

Run each command and write the value on the trial sheet. Never save the output of `adb devices`, which holds the serial.

```
adb -d shell getprop ro.product.manufacturer
adb -d shell getprop ro.product.model
adb -d shell getprop ro.build.version.release
adb -d shell getprop ro.build.version.sdk
adb -d shell getprop ro.build.id
adb -d shell getprop ro.build.version.security_patch
adb -d shell settings get global airplane_mode_on
adb -d shell settings get global zen_mode
adb -d shell cmd media_session volume --stream 3 --get
adb -d logcat -g
```

On Android 17 (SDK 37) also record the audio hardening mode: `adb -d shell dumpsys audio | grep -i hardening`. This check does not change it. If `cmd media_session volume` is missing on the phone, read the media volume step on screen and write it down.

### 3.3 Install and check the build

```
adb -d uninstall $PKG
adb -d install "$D/probe-app-release.apk"
adb -d shell dumpsys package $PKG | grep -E 'versionName|targetSdk|flags='
adb -d shell am get-standby-bucket $PKG
adb -d shell cmd appops get $PKG RUN_ANY_IN_BACKGROUND
adb -d shell dumpsys deviceidle whitelist | grep -c $PKG
```

The first `uninstall` may say the package is unknown; that is fine. Expect `versionName=m0-` plus the first 12 characters of the head SHA, no `DEBUGGABLE` flag, and a whitelist count of 0. Do not change the standby bucket, background permission or battery optimization: they are part of what the check observes.

### 3.4 Set the trial conditions

```
adb -d shell cmd connectivity airplane-mode enable
adb -d shell cmd notification set_dnd priority
adb -d shell cmd media_session volume --stream 3 --set <index>
adb -d logcat -G 16M
```

`<index>` is about half the maximum unless the Owner chooses another comfortable level; write it down. The probe never changes the device volume itself.

### 3.5 Start

```
adb -d shell am start -W -n $ACT
```

The Owner checks that the screen is on, unlocked and shows the probe. Then:

```
adb -d shell am broadcast -n $RCV -a quietnook.probe.action.PLAY
```

Wait 30 s. Check `state=playing` and a rising `frames_rendered` in two status reads, and that the service is in the foreground: `adb -d shell dumpsys activity services $PKG | grep isForeground`.

### 3.6 Clock sample A

```
python3 -I -c 'import subprocess,sys,time;t0=time.monotonic_ns();o=subprocess.run(["adb","-d","shell","content","query","--uri",sys.argv[1]],capture_output=True,text=True).stdout;t1=time.monotonic_ns();print(t0,t1,(t1-t0)//1000000,o.strip())' "$STATUS"
```

Record `t0`, `t1`, the round trip in ms and the row (`run_id`, `pid`, `elapsed_ns`, `frames_rendered`, `underruns`). Repeat until the round trip is below 100 ms, at most five tries.

### 3.7 Lock and unplug

```
adb -d shell input keyevent KEYCODE_SLEEP
adb -d shell dumpsys power | grep mWakefulness
python3 -I -c 'import time;print(time.monotonic_ns())'
```

Expect `Asleep` or `Dozing`. Unplug the USB cable at once and write down the printed time. Leave the phone untouched, uncharged and locked for at least 62 minutes.

### 3.8 Replug and clock sample B

Plug the cable in, do not wake the screen, and take clock sample B with the command of 3.6 (up to five tries below 100 ms).

### 3.9 Collect

```
adb -d shell content read --uri "$EXPORT" > "$D/run-export.jsonl"
adb -d logcat -d --pid=<pid> > "$D/logcat-probe.txt"
adb -d logcat -d -b crash | grep -c $PKG
adb -d shell dumpsys activity services $PKG | grep isForeground
adb -d shell dumpsys meminfo $PKG | grep -E 'TOTAL PSS|TOTAL:'
adb -d shell dumpsys battery
```

`<pid>` is the PID of sample A. Collect only the probe's own log lines: the full log of a personal phone holds other apps' data. Keep these files private; report only derived numbers.

### 3.10 Stop, uninstall, restore

```
adb -d shell am broadcast -n $RCV -a quietnook.probe.action.STOP
adb -d uninstall $PKG
adb -d shell cmd connectivity airplane-mode disable
adb -d shell cmd notification set_dnd off
adb -d shell cmd media_session volume --stream 3 --set <recorded index>
adb -d logcat -G <recorded size>
```

Skip the airplane or Do Not Disturb line when that setting was already on at 3.2. Turn USB debugging and Developer options back to their recorded state. Check each value again with the commands of 3.2.

## 4. Reading the results

The locked window runs from the `screen` record with `on=false` after sample A to the `power` record with `connected=true` after the unplug. All times come from the export.

| Result | Pass | Fail | Can't check yet |
|---|---|---|---|
| Run valid | — | — | The locked and unplugged window is under 60 min; the screen turned on, the charger was connected or a call or other sound came during the window; playback was started while the screen was off; the export cannot be read |
| Survival | Sample B has the run ID and PID of sample A; the log has no `service` record with `destroyed` or `background` and no new `prev_exit` during the window; the crash count of 3.9 is 0 | Another run ID or PID, a `destroyed` or `background` service record, or a crash | Run not valid |
| Underruns | Every `underrun_sample` in the window has `delta` 0, and samples cover at least 99 % of its seconds | Any `delta` above 0 in the window | Samples cover less than 99 % of the window; run not valid |
| Clock drift | With round trips below 100 ms at A and B, `drift = (elapsed_ns(B) - elapsed_ns(A)) - (mid(B) - mid(A))`, where `mid = (t0 + t1) / 2`; the absolute drift is at most 1 s | Absolute drift above 1 s with valid round trips | No sample below 100 ms in five tries at A or B; run not valid |

The 1 s bound borrows the proposed M0 clock threshold to read this check; it freezes nothing.

**Recorded, not judged:** battery level and charge counter at start and end of the window and their drop per hour; temperature rise; PSS; GC count and bytes over the window; render thread CPU over wall time; worst block time; short writes; `AudioTrack` frame position against `elapsed_ns` (the audio clock rate); standby bucket; hardening mode on Android 17; master peak and RMS.

**What this check cannot show:** output on a capture (no recorder), wired or Bluetooth routes, focus loss, route loss, recovery after process death and a second device class. Those stay with later changes and the M0 matrix.

The plan's stop rule applies: if survival or underruns fail, fix the engine or report failure before the Expo shell is built. The result goes into the change 3 PR as engineering evidence.

The throwaway build that proves an Expo SDK 58 module consumes the AAR is part of the early check in the plan but is not covered by this procedure.
