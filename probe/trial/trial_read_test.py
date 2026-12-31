"""In-memory cases for trial_read.py (trial.md section 4). Standard library only.

Run with: python3 -I probe/trial/trial_read_test.py
It loads the reader from its own folder, so a copy of both files tests the copy. It prints
TRIAL READER CASES OK <n> only when all n cases pass, and exits non-zero otherwise.
With case names as arguments it runs only those, prints TRIAL READER CASE OK <name> for each
and TRIAL READER NAMED CASES OK <k> at the end, and exits non-zero on a name it does not know.
A skipped case, an expected failure or an unexpected success fails the run in both modes.
"""

import contextlib
import copy
import importlib.util
import io
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True  # leave no __pycache__ beside the reader
_spec = importlib.util.spec_from_file_location("trial_read", pathlib.Path(__file__).with_name("trial_read.py"))
tr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tr)

P, F, C = "Pass", "Fail", "Can't check yet"
ROWS = ["Window", "Heard", "Route", "Volume", "Survival", "Continuity", "Underruns", "Hardening", "System clock", "Audio clock"]
PKG = "quietnook.internal.probe.nativeshell"
RUN_A = "0123456789abcdef0123456789abcdef"
RUN_X = "fedcba9876543210fedcba9876543210"
PID_A = 4242
S = 10**9
RATE = 48000
BOOT = 5000  # elapsedRealtime in seconds at run start
MAC0 = 10**12  # the Mac's CLOCK_MONOTONIC_RAW at run start, ns

# The good run, in seconds since run start: Play at 1, sample A at 100, unplug (P) at 110,
# screen off (W0) at 112, replug (W1) at 3812, sample B at 3830.
T_A, T_P, T_W0, T_W1, T_B = 100, 110, 112, 3812, 3830


def frames_at(t):
    return RATE * (t - 1)


PHONE = ("Maker", "Phone 9")
AVD = ("Google", "sdk_gphone64_arm64")  # what qn-probe-37 wrote in its device record


def run(w0=T_W0, w1=T_W1, t_b=T_B, sdk=37, volume=7, route=2, ts_ppm=0.0, end=None, device=PHONE, peak=-12000, p=T_P):
    """The records of one run (dicts, header first): one state, one underrun and one render_stats
    record per second, a timestamp and a device sample every 10 s."""
    end = t_b + 5 if end is None else end
    recs = [
        {"schema": "quietnook.probe.export/1", "run_id": RUN_A, "shell": "native", "engine": "m0", "source": "test"},
        # As the engine writes it: the device record is the second line and has no "t".
        {"k": "device", "manufacturer": device[0], "model": device[1], "release": "17", "sdk": sdk, "build_id": "X", "security_patch": "2026-12-01"},
        {"k": "run_start", "t": 1000},
        {"k": "screen", "t": 2000, "on": 1, "locked": 0},
        {"k": "power", "t": 3000, "connected": 1},
        {"k": "service", "t": S // 2, "state": "created", "fgs_type": 0},
        {"k": "play", "t": S, "intent_id": 1},
        {"k": "route", "t": S + 1000, "type": route},
        {"k": "track", "t": S + 2000, "buffer_frames": 9600, "sample_rate": RATE},
        {"k": "service", "t": S + S // 2, "state": "foreground", "fgs_type": 2},
        {"k": "power", "t": p * S, "connected": 0},
        {"k": "screen", "t": w0 * S, "on": 0, "locked": 1},
        {"k": "power", "t": w1 * S, "connected": 1},
    ]
    for t in range(2, end):
        tn = t * S + 300_000_000
        locked = 1 if w0 < t + 0.3 < w1 else 0
        recs.append({"k": "state_sample", "t": tn, "foreground": 1, "fgs_type": 2, "locked": locked, "music_volume": volume, "route_type": route, "playing": 1})
        recs.append({"k": "underrun_sample", "t": tn + 1000, "ok": 1, "count": 0, "delta": 0})
        recs.append({"k": "render_stats", "t": t * S + 700_000_000, "frames": frames_at(t), "cpu_ns": 1000, "wall_ns": S, "worst_block_ns": 1000, "peak_mdb": peak, "rms_mdb": peak - 6000, "active_buses": 1, "buses_started": 1})
        if t % 10 == 0:
            fp = frames_at(t)
            ts = int((t - 1) * S / (1 + ts_ppm / 1e6)) + S
            recs.append({"k": "timestamp", "t": tn + 2000, "ok": 1, "frame_position": fp, "ts_ns": ts})
            recs.append({"k": "device_sample", "t": tn + 3000, "battery_pct": 80, "charge_uah": 3000000, "temp_dc": 300, "plugged": 0, "pss_kb": 40000, "gc_count": 1, "gc_bytes": 100})
    recs.sort(key=lambda r: r.get("t", -1))
    return recs


RUN_UID = 10231


def player(piid, uid=RUN_UID, pid=PID_A, muted="none"):
    return ("  AudioPlaybackConfiguration piid:%d deviceIds:[2] type:android.media.AudioTrack u/pid:%d/%d state:started attr:AudioAttributes: "
            "usage=USAGE_MEDIA content=CONTENT_TYPE_MUSIC flags=0xA00(FLAG_DEEP_BUFFER+FLAG_MUTE_HAPTIC)  tags= bundle=null sessionId:9 mutedState:%s  "
            "FormatInfo{isSpatialized=false, channelMask=0x1, sampleRate=48000}" % (piid, uid, pid, muted))


def started(piid, uid=RUN_UID, pid=PID_A, at="12-30 20:23:59:845"):
    return (at + " new player piid:%d uid/pid:%d/%d package:%s type:android.media.AudioTrack attr:AudioAttributes: "
            "usage=USAGE_MEDIA content=CONTENT_TYPE_MUSIC flags=0xA00  tags= bundle=null session:97" % (piid, uid, pid, PKG))


# The dump after the run is taken after sample B (3 830 s after Play): 3 830 s after the player's
# start at 20:23:59.845. The bound is W1 - track - 2 s = 3 809 s, so 21:27:29 is the earliest that passes.
NOW = "Wed Dec 30 21:27:50 GMT+07:00 2026"


def dump(*hardening, players=None, activity=None, banned="", now=NOW):
    """A synthetic Android 17 `dumpsys audio` in the form of the real ones: Current time, the players,
    the banned uids, the playback activity log, the hardening log and both headings. By default the
    run's player 103 plays unmuted and the activity log holds its start."""
    players = [player(103)] if players is None else list(players)
    activity = [started(103), "12-30 20:24:00:077 player piid:103 event:muted updated source:none "] if activity is None else list(activity)
    head = ["AudioService Dumpsys"] + (["Current time: " + now] if now is not None else []) + ["", "# Stream activity", "## PlaybackActivityMonitor", "  players:"]
    return "\n".join(head + players + ["", "  banned uids:", banned, "", "### Playback activity"] + activity
                     + ["", "## RecordActivityMonitor", "  mHardeningOverride=0", "## Hardening enforcement"] + list(hardening)
                     + ["", "## MediaFocusControl", "", "# Native state caching", "Supported System Usages", ""])


BEFORE = dump(players=[], activity=[], now="Wed Dec 30 20:23:00 GMT+07:00 2026")
# Real `dumpsys audio` files of qn-probe-37 (Android 17, API 37), 2026-12-30, reduced to the Current time
# line, every heading, the banned uids list and, in the players, playback activity and hardening
# sections, the probe's own lines (pid 3165, uid 10231). No line of another app is kept. d0: before
# the install; d1: playing, locked; d2: 5 s after Stop; d3: playing with appops PLAY_AUDIO ignore;
# d4: after am force-stop in the background.
REAL_DUMPS = {
    "d0-before-install": """
Current time: Wed Dec 30 20:23:43 GMT+07:00 2026

# IPC

## Native audioserver lifecycle events

## AudioHandler

# Stream activity

## PlaybackActivityMonitor

  players:


  banned uids:

### Playback activity

## RecordActivityMonitor

### Recording Activity

## Hardening enforcement

## MediaFocusControl

# Routing

## AudioDeviceBroker

## Audio mode: 

## Routing events

### Phone state changes

### Device connections

### Force Uses

# Volume state

## Volume events

### Volume changes

### Mute commands

## Absolute Vol

## SoundDoseHelper

## Loudness alignment

# Misc state

## Tracked uids

# Audio Policies

## Dynamic policy events

# SoundEffects

# Spatial audio

## Spatial audio events

# Flags

# Native state caching
""",
    "d1-playing-locked": """
Current time: Wed Dec 30 20:25:23 GMT+07:00 2026

# IPC

## Native audioserver lifecycle events

## AudioHandler

# Stream activity

## PlaybackActivityMonitor

  players:
  AudioPlaybackConfiguration piid:103 deviceIds:[2] type:android.media.AudioTrack u/pid:10231/3165 state:started attr:AudioAttributes: usage=USAGE_MEDIA content=CONTENT_TYPE_MUSIC flags=0xA00(FLAG_DEEP_BUFFER+FLAG_MUTE_HAPTIC)  tags= bundle=null sessionId:97 mutedState:none  FormatInfo{isSpatialized=false, channelMask=0x1, sampleRate=48000}


  banned uids:

### Playback activity
12-30 20:23:59:845 new player piid:103 uid/pid:10231/3165 package:quietnook.internal.probe.nativeshell type:android.media.AudioTrack attr:AudioAttributes: usage=USAGE_MEDIA content=CONTENT_TYPE_MUSIC flags=0xA00(FLAG_DEEP_BUFFER+FLAG_MUTE_HAPTIC)  tags= bundle=null session:97
12-30 20:23:59:853 port updated portId:[15] mapped to player piid:103
12-30 20:23:59:853 player piid:103 event:started
12-30 20:24:00:077 player piid:103 format update:FormatInfo{isSpatialized=false, channelMask=0x1, sampleRate=48000}
12-30 20:24:00:077 player piid:103 event:muted updated source:none 
12-30 20:24:00:297 player piid:103 event:device updated deviceIds:[2]

## RecordActivityMonitor

### Recording Activity

## Hardening enforcement

## MediaFocusControl

# Routing

## AudioDeviceBroker

## Audio mode: 

## Routing events

### Phone state changes

### Device connections

### Force Uses

# Volume state

## Volume events

### Volume changes

### Mute commands

## Absolute Vol

## SoundDoseHelper

## Loudness alignment

# Misc state

## Tracked uids

# Audio Policies

## Dynamic policy events

# SoundEffects

# Spatial audio

## Spatial audio events

# Flags

# Native state caching
""",
    "d2-after-stop": """
Current time: Wed Dec 30 20:25:33 GMT+07:00 2026

# IPC

## Native audioserver lifecycle events

## AudioHandler

# Stream activity

## PlaybackActivityMonitor

  players:


  banned uids:

### Playback activity
12-30 20:23:59:845 new player piid:103 uid/pid:10231/3165 package:quietnook.internal.probe.nativeshell type:android.media.AudioTrack attr:AudioAttributes: usage=USAGE_MEDIA content=CONTENT_TYPE_MUSIC flags=0xA00(FLAG_DEEP_BUFFER+FLAG_MUTE_HAPTIC)  tags= bundle=null session:97
12-30 20:23:59:853 port updated portId:[15] mapped to player piid:103
12-30 20:23:59:853 player piid:103 event:started
12-30 20:24:00:077 player piid:103 format update:FormatInfo{isSpatialized=false, channelMask=0x1, sampleRate=48000}
12-30 20:24:00:077 player piid:103 event:muted updated source:none 
12-30 20:24:00:297 player piid:103 event:device updated deviceIds:[2]
12-30 20:25:28:158 player piid:103 event:paused
12-30 20:25:28:169 player piid:103 event:stopped
12-30 20:25:28:170 player piid:103 event:stopped
12-30 20:25:28:170 releasing player piid:103, uid:10231

## RecordActivityMonitor

### Recording Activity

## Hardening enforcement

## MediaFocusControl

# Routing

## AudioDeviceBroker

## Audio mode: 

## Routing events

### Phone state changes

### Device connections

### Force Uses

# Volume state

## Volume events

### Volume changes

### Mute commands

## Absolute Vol

## SoundDoseHelper

## Loudness alignment

# Misc state

## Tracked uids

# Audio Policies

## Dynamic policy events

# SoundEffects

# Spatial audio

## Spatial audio events

# Flags

# Native state caching
""",
    "d3-appops-muted": """
Current time: Wed Dec 30 20:25:55 GMT+07:00 2026

# IPC

## Native audioserver lifecycle events

## AudioHandler

# Stream activity

## PlaybackActivityMonitor

  players:
  AudioPlaybackConfiguration piid:127 deviceIds:[2] type:android.media.AudioTrack u/pid:10231/3165 state:started attr:AudioAttributes: usage=USAGE_MEDIA content=CONTENT_TYPE_MUSIC flags=0xA00(FLAG_DEEP_BUFFER+FLAG_MUTE_HAPTIC)  tags= bundle=null sessionId:121 mutedState:opPlayAudio  FormatInfo{isSpatialized=false, channelMask=0x1, sampleRate=48000}


  banned uids:

### Playback activity
12-30 20:23:59:845 new player piid:103 uid/pid:10231/3165 package:quietnook.internal.probe.nativeshell type:android.media.AudioTrack attr:AudioAttributes: usage=USAGE_MEDIA content=CONTENT_TYPE_MUSIC flags=0xA00(FLAG_DEEP_BUFFER+FLAG_MUTE_HAPTIC)  tags= bundle=null session:97
12-30 20:23:59:853 port updated portId:[15] mapped to player piid:103
12-30 20:23:59:853 player piid:103 event:started
12-30 20:24:00:077 player piid:103 format update:FormatInfo{isSpatialized=false, channelMask=0x1, sampleRate=48000}
12-30 20:24:00:077 player piid:103 event:muted updated source:none 
12-30 20:24:00:297 player piid:103 event:device updated deviceIds:[2]
12-30 20:25:28:158 player piid:103 event:paused
12-30 20:25:28:169 player piid:103 event:stopped
12-30 20:25:28:170 player piid:103 event:stopped
12-30 20:25:28:170 releasing player piid:103, uid:10231
12-30 20:25:35:330 new player piid:127 uid/pid:10231/3165 package:quietnook.internal.probe.nativeshell type:android.media.AudioTrack attr:AudioAttributes: usage=USAGE_MEDIA content=CONTENT_TYPE_MUSIC flags=0xA00(FLAG_DEEP_BUFFER+FLAG_MUTE_HAPTIC)  tags= bundle=null session:121
12-30 20:25:35:338 port updated portId:[17] mapped to player piid:127
12-30 20:25:35:338 player piid:127 event:started
12-30 20:25:35:338 player piid:127 format update:FormatInfo{isSpatialized=false, channelMask=0x1, sampleRate=48000}
12-30 20:25:35:338 player piid:127 event:muted updated source:none 
12-30 20:25:35:349 player piid:127 event:device updated deviceIds:[2]
12-30 20:25:45:693 player piid:127 event:muted updated source:opPlayAudio 

## RecordActivityMonitor

### Recording Activity

## Hardening enforcement

## MediaFocusControl

# Routing

## AudioDeviceBroker

## Audio mode: 

## Routing events

### Phone state changes

### Device connections

### Force Uses

# Volume state

## Volume events

### Volume changes

### Mute commands

## Absolute Vol

## SoundDoseHelper

## Loudness alignment

# Misc state

## Tracked uids

# Audio Policies

## Dynamic policy events

# SoundEffects

# Spatial audio

## Spatial audio events

# Flags

# Native state caching
""",
    "d4-after-force-stop": """
Current time: Wed Dec 30 20:26:25 GMT+07:00 2026

# IPC

## Native audioserver lifecycle events

## AudioHandler

# Stream activity

## PlaybackActivityMonitor

  players:


  banned uids:

### Playback activity
12-30 20:23:59:845 new player piid:103 uid/pid:10231/3165 package:quietnook.internal.probe.nativeshell type:android.media.AudioTrack attr:AudioAttributes: usage=USAGE_MEDIA content=CONTENT_TYPE_MUSIC flags=0xA00(FLAG_DEEP_BUFFER+FLAG_MUTE_HAPTIC)  tags= bundle=null session:97
12-30 20:23:59:853 port updated portId:[15] mapped to player piid:103
12-30 20:23:59:853 player piid:103 event:started
12-30 20:24:00:077 player piid:103 format update:FormatInfo{isSpatialized=false, channelMask=0x1, sampleRate=48000}
12-30 20:24:00:077 player piid:103 event:muted updated source:none 
12-30 20:24:00:297 player piid:103 event:device updated deviceIds:[2]
12-30 20:25:28:158 player piid:103 event:paused
12-30 20:25:28:169 player piid:103 event:stopped
12-30 20:25:28:170 player piid:103 event:stopped
12-30 20:25:28:170 releasing player piid:103, uid:10231
12-30 20:25:35:330 new player piid:127 uid/pid:10231/3165 package:quietnook.internal.probe.nativeshell type:android.media.AudioTrack attr:AudioAttributes: usage=USAGE_MEDIA content=CONTENT_TYPE_MUSIC flags=0xA00(FLAG_DEEP_BUFFER+FLAG_MUTE_HAPTIC)  tags= bundle=null session:121
12-30 20:25:35:338 port updated portId:[17] mapped to player piid:127
12-30 20:25:35:338 player piid:127 event:started
12-30 20:25:35:338 player piid:127 format update:FormatInfo{isSpatialized=false, channelMask=0x1, sampleRate=48000}
12-30 20:25:35:338 player piid:127 event:muted updated source:none 
12-30 20:25:35:349 player piid:127 event:device updated deviceIds:[2]
12-30 20:25:45:693 player piid:127 event:muted updated source:opPlayAudio 
12-30 20:26:14:044 player piid:127 event:muted updated source:opPlayAudio opControlAudio 
12-30 20:26:14:074 releasing player piid:127, uid:0

## RecordActivityMonitor

### Recording Activity

## Hardening enforcement
12-30 20:26:14:037 AudioHardening background playback muted for quietnook.internal.probe.nativeshell (10231), level: partial, reason: 6, usage: USAGE_MEDIA

## MediaFocusControl

# Routing

## AudioDeviceBroker

## Audio mode: 

## Routing events

### Phone state changes

### Device connections

### Force Uses

# Volume state

## Volume events

### Volume changes

### Mute commands

## Absolute Vol

## SoundDoseHelper

## Loudness alignment

# Misc state

## Tracked uids

# Audio Policies

## Dynamic policy events

# SoundEffects

# Spatial audio

## Spatial audio events

# Flags

# Native state caching
""",
}
REAL_PID = 3165  # the probe's process in the real qn-probe-37 dumps (uid 10231)


def real(name):
    """A real qn-probe-37 dump, reduced to the headings and the probe's own lines."""
    return REAL_DUMPS[name]


OLD_LINE = "12-30 18:45:25:081 AudioHardening background playback muted for " + PKG + " (10231), level: partial, reason: 6, usage: USAGE_MEDIA"
NEW_LINE = "12-30 19:45:25:081 AudioHardening background playback muted for " + PKG + " (10233), level: partial, reason: 6, usage: USAGE_MEDIA"
OTHER_LINE = "12-30 18:48:52:991 AudioHardening volume control for api 100 would be ignored for com.android.server.media (2000), level: partial usage: 0 exemption: 2"
# Source-only: no real "would be" line of the probe was captured. These are built from the forms in
# AudioService.java and HardeningEnforcer.java of android-17.0.0_r2.
WOULD_MUTE = "12-30 19:46:00:001 AudioHardening background playback would be muted for " + PKG + " (10231), level: partial, reason: 6, usage: USAGE_MEDIA"
WOULD_FOCUS = "12-30 19:46:00:002 AudioHardening focus request for req 1 would be ignored for " + PKG + " (10231), android.media.AudioManager@1, level: partial usage: 1 exemption: 0"
VOLUME_IGNORED = "12-30 19:46:00:003 AudioHardening volume control for api 3 ignored for " + PKG + " (10231), level: partial usage: 0 exemption: 0"
UID_ONLY = "12-30 19:46:00:004 AudioHardening background playback muted for null (10231), level: partial, reason: 6, usage: USAGE_MEDIA"


def text(recs):
    return "\n".join(json.dumps(r) for r in recs) + "\n"


def sample(t, target="device", run_id=RUN_A, pid=PID_A, state="playing", frames=None, drift=0.0, rtt=0.1):
    """A sample file taken at t seconds since run start; uptime drifts by `drift` seconds."""
    mid = MAC0 + t * S
    return {
        "target": target,
        "mac_before_ns": int(mid - rtt * S / 2),
        "uptime_s": round(BOOT + t + drift, 2),
        "mac_after_ns": int(mid + rtt * S / 2),
        "status": {
            "state": state, "run_id": run_id, "pid": pid,
            "elapsed_ns": (BOOT + t) * S, "run_elapsed_ns": t * S,
            "frames_rendered": frames_at(t) if frames is None else frames,
            "underruns": 0, "short_writes": 0, "fgs_type": 2 if state == "playing" else 0,
            "events_dropped": 0, "commands_refused": 0,
        },
    }


def drop(recs, kinds, lo, hi):
    return [r for r in recs if not (r.get("k") in kinds and lo * S <= r.get("t", -1) < hi * S)]


def edit(recs, kind, lo, hi, **fields):
    out = copy.deepcopy(recs)
    for r in out:
        if r.get("k") == kind and lo * S <= r.get("t", -1) < hi * S:
            r.update(fields)
    return out


def thin(recs, k):
    """Removes the state and underrun samples of k seconds, every other second from 200 s on."""
    gone = set(range(200, 200 + 2 * k, 2))
    return [r for r in recs if not (r.get("k") in ("state_sample", "underrun_sample") and r["t"] // S in gone)]


def add(recs, *extra):
    return sorted(recs + list(extra), key=lambda r: r.get("t", -1))


GOOD = run()


def inputs(**over):
    base = dict(
        export_text=text(GOOD),
        sample_a=sample(T_A),
        sample_b=sample(T_B),
        heard_before="yes",
        heard_after="yes",
        crash_before="",
        crash_after="",
        dumpsys=dump(OTHER_LINE),
        dumpsys_before=BEFORE,
        min_window=3600,
    )
    base.update(over)
    return base


class Cases(unittest.TestCase):
    def check(self, **over):
        return tr.evaluate(**inputs(**over))

    def rows(self, r):
        return {name: result for name, result, _ in r.rows}

    def expect(self, r, run, **diff):
        want = {name: P for name in ROWS}
        for key, value in diff.items():
            want[key.replace("_", " ").capitalize() if key != "System_clock" else "System clock"] = value
        self.assertEqual([n for n, _, _ in r.rows], ROWS)
        self.assertEqual(self.rows(r), want)
        self.assertEqual(r.run, run)
        self.assertEqual(r.code, {P: 0, F: 1, C: 2}[run])

    # Good runs

    def test_good_run(self):
        r = self.check()
        self.expect(r, P)
        lines = r.lines()
        self.assertEqual(len(lines), 11)
        self.assertEqual(lines[-1], "RUN: Pass")
        self.assertTrue(lines[0].startswith("Window"))

    def test_good_run_below_sdk_37_reads_na_without_dumpsys(self):
        r = self.check(export_text=text(run(sdk=36)), dumpsys=None)
        self.expect(r, P)
        hard = [v for n, _, v in r.rows if n == "Hardening"][0]
        self.assertIn("n/a", hard)

    # Killed and restarted

    def test_killed(self):
        recs = [x for x in GOOD if x.get("t", -1) < 2000 * S]
        b = sample(T_B, run_id=RUN_X, pid=999, state="idle", frames=0)
        b["status"]["run_elapsed_ns"] = 5 * S
        r = self.check(export_text=text(recs), sample_b=b)
        self.expect(r, F, Window=C, Route=C, Volume=C, Survival=F, Continuity=F, Underruns=C, Hardening=C, Audio_clock=C)

    def test_restarted(self):
        recs = [x for x in GOOD if x.get("t", -1) < 3000 * S]
        b = sample(T_B, run_id=RUN_X, pid=999, state="playing", frames=RATE * 30)
        b["status"]["run_elapsed_ns"] = 30 * S
        r = self.check(export_text=text(recs), sample_b=b)
        self.expect(r, F, Window=C, Route=C, Volume=C, Survival=F, Continuity=F, Underruns=C, Hardening=C, Audio_clock=C)

    # Stalled

    def test_stalled_frames_one_percent_low(self):
        n = frames_at(T_B) - frames_at(T_A)
        r = self.check(sample_b=sample(T_B, frames=frames_at(T_B) - (n // 100 + 1)))
        self.expect(r, F, Continuity=F)

    def test_stalled_ten_minute_gap_in_state_samples(self):
        r = self.check(export_text=text(drop(GOOD, {"state_sample"}, 1000, 1600)))
        self.expect(r, F, Window=F, Route=F, Volume=F, Survival=F, Underruns=F)

    def test_stalled_negative_write(self):
        r = self.check(export_text=text(add(GOOD, {"k": "write_short", "t": 2000 * S, "requested": 480, "written": -6})))
        self.expect(r, F, Continuity=F)

    def test_stalled_loop_ended_between_samples(self):
        r = self.check(export_text=text(add(GOOD, {"k": "loop_ended", "t": 2000 * S, "reason": "write_error"})))
        self.expect(r, F, Continuity=F)

    def test_short_write_that_completed_is_not_a_failure(self):
        r = self.check(export_text=text(add(GOOD, {"k": "write_short", "t": 2000 * S, "requested": 480, "written": 200})))
        self.expect(r, P)

    # Silent

    def test_silent_volume_zero(self):
        r = self.check(export_text=text(run(volume=0)))
        self.expect(r, C, Volume=C)

    def test_volume_changed_in_window(self):
        r = self.check(export_text=text(edit(GOOD, "state_sample", 2000, 2100, music_volume=3)))
        self.expect(r, C, Volume=C)

    def test_silent_route_other_than_speaker(self):
        r = self.check(export_text=text(run(route=3)))
        self.expect(r, C, Route=C)

    def test_route_records_and_fields_removed(self):
        recs = [{k: v for k, v in x.items() if k != "route_type"} for x in GOOD if x.get("k") != "route"]
        r = self.check(export_text=text(recs))
        self.expect(r, C, Route=C)

    def test_silent_hardening_line_names_package(self):
        r = self.check(dumpsys=dump(OTHER_LINE, NEW_LINE))
        self.expect(r, F, Hardening=F)

    # Hardening reads only complete dumps, and only lines the dump before the install did not hold

    def test_hardening_line_from_before_the_install_is_not_counted(self):
        r = self.check(dumpsys_before=dump(OLD_LINE, players=[], activity=[]), dumpsys=dump(OLD_LINE, OTHER_LINE))
        self.expect(r, P)

    def test_hardening_new_line_beside_an_old_one_fails(self):
        r = self.check(dumpsys_before=dump(OLD_LINE, players=[], activity=[]), dumpsys=dump(OLD_LINE, NEW_LINE))
        self.expect(r, F, Hardening=F)

    def test_hardening_dump_with_an_error_text_cannot_pass(self):
        r = self.check(dumpsys="Can't find service: audio\n")
        self.expect(r, C, Hardening=C)

    def test_hardening_dump_that_timed_out_cannot_pass(self):
        r = self.check(dumpsys=dump(OTHER_LINE) + "*** SERVICE 'audio' DUMP TIMEOUT (10000ms) EXPIRED ***\n")
        self.expect(r, C, Hardening=C)

    def test_hardening_cut_before_the_native_state_cannot_pass(self):
        r = self.check(dumpsys=dump(OTHER_LINE).split("# Native state caching")[0])
        self.expect(r, C, Hardening=C)

    def test_android_16_form_with_audio_routes_cannot_pass(self):
        # The pair of headings of the head reviewed at 6d31972: no Android 17 dump prints both.
        r = self.check(dumpsys=dump(OTHER_LINE).replace("# Native state caching", "Audio routes:"))
        self.expect(r, C, Hardening=C)
        self.assertIn("cannot read this form", [v for n, _, v in r.rows if n == "Hardening"][0])

    # Real dumps of qn-probe-37 (REAL_DUMPS, reduced to the probe's own lines): the run's process is pid 3165

    def real_check(self, before, after, recs=None):
        """The real dumps with a short AVD run shaped like the capture: Play at 1 s, sample A at 20 s,
        unplug at 30 s, W0 at 32 s, W1 at 80 s, sample B at 82 s. d1 was taken 83.2 s after the
        player's start, after W1 (79 s after the track). Audio clock cannot pass in 48 s."""
        recs = run(w0=32, w1=80, t_b=82, p=30, device=AVD) if recs is None else recs
        return self.check(export_text=text(recs), sample_a=sample(20, target="emulator", pid=REAL_PID),
                          sample_b=sample(82, target="emulator", pid=REAL_PID), dumpsys_before=before, dumpsys=after, min_window=40)

    def test_real_dumps_both_headings_and_the_run_player(self):
        for name in ("d0-before-install", "d1-playing-locked", "d2-after-stop", "d3-appops-muted", "d4-after-force-stop"):
            d = tr.Dump(real(name))
            self.assertIsNone(d.problem, name)
        self.assertEqual([p[:3] for p in tr.Dump(real("d1-playing-locked")).players], [(103, 10231, REAL_PID)])
        self.assertEqual(tr.Dump(real("d0-before-install")).players, [])

    def test_real_normal_play_passes(self):
        self.expect(self.real_check(real("d0-before-install"), real("d1-playing-locked")), C, Audio_clock=C)

    def test_real_live_mute_without_a_hardening_line_fails(self):
        # appops PLAY_AUDIO ignore while the probe played: no AudioHardening line, but the
        # player reads mutedState:opPlayAudio and the activity log has the mute event.
        r = self.real_check(real("d0-before-install"), real("d3-appops-muted"))
        self.expect(r, F, Hardening=F, Audio_clock=C)
        self.assertEqual(tr.Dump(real("d3-appops-muted")).hardening, [])

    def test_real_live_mute_from_the_activity_log_alone_fails(self):
        d3 = real("d3-appops-muted").replace("mutedState:opPlayAudio", "mutedState:none")
        self.expect(self.real_check(real("d0-before-install"), d3), F, Hardening=F, Audio_clock=C)

    def test_real_live_mute_from_the_player_line_alone_fails(self):
        d3 = real("d3-appops-muted").replace("event:muted updated source:opPlayAudio", "event:muted updated source:none")
        self.expect(self.real_check(real("d0-before-install"), d3), F, Hardening=F, Audio_clock=C)

    def test_real_hardening_line_at_force_stop_fails(self):
        r = self.real_check(real("d0-before-install"), real("d4-after-force-stop"))
        self.expect(r, F, Hardening=F, Audio_clock=C)

    def test_real_hardening_line_alone_fails(self):
        # Only the hardening line of d4: the player is gone and the activity log is quiet.
        line = tr.Dump(real("d4-after-force-stop")).hardening[0]
        self.expect(self.real_check(real("d0-before-install"), real("d1-playing-locked").replace("## Hardening enforcement\n", "## Hardening enforcement\n" + line + "\n")), F, Hardening=F, Audio_clock=C)

    def test_real_dump_after_stop_cannot_pass(self):
        r = self.real_check(real("d0-before-install"), real("d2-after-stop"))
        self.expect(r, C, Hardening=C, Audio_clock=C)

    # The two dumps mixed up (the review of 6d31972, B2): never Pass

    def test_mixup_dump_after_given_twice(self):
        self.expect(self.real_check(real("d1-playing-locked"), real("d1-playing-locked")), C, Hardening=C, Audio_clock=C)

    def test_mixup_dump_after_with_a_mute_given_twice(self):
        self.expect(self.real_check(real("d4-after-force-stop"), real("d4-after-force-stop")), C, Hardening=C, Audio_clock=C)

    def test_mixup_dumps_swapped(self):
        self.expect(self.real_check(real("d1-playing-locked"), real("d0-before-install")), C, Hardening=C, Audio_clock=C)

    def test_mixup_dumps_swapped_with_a_mute(self):
        self.expect(self.real_check(real("d4-after-force-stop"), real("d0-before-install")), C, Hardening=C, Audio_clock=C)

    def test_mixup_dump_before_given_twice(self):
        self.expect(self.real_check(real("d0-before-install"), real("d0-before-install")), C, Hardening=C, Audio_clock=C)

    def test_mixup_dump_before_shows_the_run(self):
        # Two different dumps, both taken while the run played: the first is not from before the install.
        later = real("d1-playing-locked").replace("event:device updated deviceIds:[2]", "event:device updated deviceIds:[2]\n12-30 20:25:20:000 player piid:103 event:device updated deviceIds:[2]")
        self.assertNotEqual(later, real("d1-playing-locked"))
        r = self.real_check(real("d1-playing-locked"), later)
        self.expect(r, C, Hardening=C, Audio_clock=C)
        self.assertIn("may be swapped", [v for n, _, v in r.rows if n == "Hardening"][0])

    # Hardening line forms (the review of 6d31972, N4, and the tester's point 6)

    def test_would_be_muted_is_reported_not_failed(self):
        r = self.check(dumpsys=dump(WOULD_MUTE, WOULD_FOCUS))
        self.expect(r, P)
        self.assertIn("2 would be", [v for n, _, v in r.rows if n == "Hardening"][0])

    def test_volume_ignored_for_the_package_fails(self):
        self.expect(self.check(dumpsys=dump(VOLUME_IGNORED)), F, Hardening=F)

    def test_muted_line_with_only_the_run_uid_fails(self):
        self.expect(self.check(dumpsys=dump(UID_ONLY)), F, Hardening=F)

    def test_muted_line_of_another_uid_and_app_is_not_the_run(self):
        self.expect(self.check(dumpsys=dump(UID_ONLY.replace("(10231)", "(10077)"))), P)

    # Forms the reader does not know: Can't check yet, never Pass and never Fail

    def test_unknown_hardening_line_of_the_package_cannot_pass(self):
        r = self.check(dumpsys=dump("12-30 19:46:00:009 AudioHardening playback silenced for " + PKG + " (10231)"))
        self.expect(r, C, Hardening=C)

    def test_unknown_hardening_line_with_the_run_uid_cannot_pass(self):
        self.expect(self.check(dumpsys=dump("12-30 19:46:00:009 Hardening: uid 10231 restricted (10231)")), C, Hardening=C)

    def test_unknown_players_line_cannot_pass(self):
        r = self.check(dumpsys=dump(players=["  Player 103 uid 10231 pid %d started" % PID_A]))
        self.expect(r, C, Hardening=C)
        self.assertIn("cannot read this form", [v for n, _, v in r.rows if n == "Hardening"][0])

    def test_players_line_without_a_mute_state_cannot_pass(self):
        self.expect(self.check(dumpsys=dump(players=[player(103).split(" mutedState:")[0]])), C, Hardening=C)

    def test_unknown_mute_event_of_the_run_player_cannot_pass(self):
        r = self.check(dumpsys=dump(activity=[started(103), "12-30 20:24:01:000 player piid:103 event:mute state changed"]))
        self.expect(r, C, Hardening=C)

    def test_heading_twice_cannot_pass(self):
        self.expect(self.check(dumpsys=dump() + "## Hardening enforcement\n"), C, Hardening=C)

    # Mutes of the run's player in the playback activity log, from any source

    def test_call_mute_of_the_run_player_fails(self):
        self.expect(self.check(dumpsys=dump(activity=[started(103), "12-30 20:30:00:000 call: muting piid:103 uid:10231"])), F, Hardening=F)

    def test_call_unmute_alone_passes(self):
        self.expect(self.check(dumpsys=dump(activity=[started(103), "12-30 20:30:00:000 call: unmuting piid:103 uid:10231"])), P)

    def test_banned_run_uid_fails(self):
        self.expect(self.check(dumpsys=dump(activity=[started(103), "12-30 20:30:00:000 banning uid:10231"])), F, Hardening=F)

    # Android logs "not starting piid:<n>, is banned" when it refuses the start of a player of a banned
    # uid (PlaybackActivityMonitor.playerEvent); the coordinator's decision of 2026-12-30.
    def test_refused_start_of_the_run_player_fails(self):
        act = [started(103), "12-30 20:30:00:000 not starting piid:103, is banned"]
        self.expect(self.check(dumpsys=dump(activity=act)), F, Hardening=F)

    def test_refused_start_of_another_app_player_passes(self):
        act = [started(103), started(1030, uid=10077, pid=777), "12-30 20:30:00:000 not starting piid:1030, is banned"]
        self.expect(self.check(dumpsys=dump(activity=act)), P)

    def test_refused_start_of_an_untied_player_that_may_be_the_run_cannot_pass(self):
        act = [started(103), "12-30 20:30:00:000 not starting piid:2000, is banned"]
        r = self.check(dumpsys=dump(activity=act))
        self.expect(r, C, Hardening=C)
        self.assertRegex(dict((n, v) for n, _, v in r.rows)["Hardening"], r"first: line \d+, a refused start of a banned player that no player line ties to an app")

    def test_refused_start_of_an_untied_player_older_than_the_install_passes(self):
        before = dump(players=[player(90, uid=10077, pid=777)], activity=[], now="Wed Dec 30 20:23:00 GMT+07:00 2026")
        act = [started(103), "12-30 20:30:00:000 not starting piid:85, is banned"]
        self.expect(self.check(dumpsys_before=before, dumpsys=dump(activity=act)), P)

    def test_refused_start_of_the_run_player_in_another_form_cannot_pass(self):
        act = [started(103), "12-30 20:30:00:000 not starting piid:103 ,is banned"]
        self.expect(self.check(dumpsys=dump(activity=act)), C, Hardening=C)

    def test_refused_start_of_the_run_player_fails_beside_an_untied_one(self):
        act = [started(103), "12-30 20:30:00:000 not starting piid:2000, is banned", "12-30 20:30:01:000 not starting piid:103, is banned"]
        self.expect(self.check(dumpsys=dump(activity=act)), F, Hardening=F)

    def test_mute_of_another_player_is_not_the_run(self):
        act = [started(103), started(1030, uid=10077, pid=777), "12-30 20:30:00:000 player piid:1030 event:muted updated source:streamVolume "]
        self.expect(self.check(dumpsys=dump(activity=act)), P)

    def test_activity_log_without_the_start_of_the_run_player_cannot_pass(self):
        self.expect(self.check(dumpsys=dump(activity=["12-30 20:24:00:077 player piid:103 event:muted updated source:none "])), C, Hardening=C)

    def test_activity_log_full_but_holding_the_start_passes(self):
        act = [started(103)] + ["12-30 20:30:%02d:000 player piid:1030 event:started" % (i % 60) for i in range(99)]
        self.expect(self.check(dumpsys=dump(activity=act)), P)

    # The hardening log holds 50 lines, oldest out first (the review of 6d31972, N3)

    def test_full_hardening_log_sharing_nothing_with_the_dump_before_cannot_pass(self):
        lines = [OTHER_LINE.replace("18:48:52:991", "19:%02d:00:000" % i) for i in range(50)]
        self.expect(self.check(dumpsys=dump(*lines)), C, Hardening=C)

    def test_full_hardening_log_holding_a_line_of_the_dump_before_passes(self):
        lines = [OTHER_LINE.replace("18:48:52:991", "19:%02d:00:000" % i) for i in range(50)]
        self.expect(self.check(dumpsys_before=dump(lines[0], players=[], activity=[]), dumpsys=dump(*lines)), P)

    def test_hardening_log_of_49_lines_passes(self):
        lines = [OTHER_LINE.replace("18:48:52:991", "19:%02d:00:000" % i) for i in range(49)]
        self.expect(self.check(dumpsys=dump(*lines)), P)

    def test_hardening_without_the_dump_before_the_install_cannot_pass(self):
        r = self.check(dumpsys_before=None)
        self.expect(r, C, Hardening=C)

    # The dump after the run is of the end of the window (the review of a39e7df, point 1)

    def hardening(self, r):
        return [v for n, _, v in r.rows if n == "Hardening"][0]

    def test_real_dump_taken_early_in_a_one_hour_run_cannot_pass(self):
        # d1 came 83 s after the player's start; this window ended 3 811 s after the track.
        r = self.check(sample_a=sample(T_A, pid=REAL_PID), sample_b=sample(T_B, pid=REAL_PID), dumpsys_before=real("d0-before-install"), dumpsys=real("d1-playing-locked"))
        self.expect(r, C, Hardening=C)
        self.assertIn("taken before the window ended", self.hardening(r))

    def test_dump_time_on_the_edge_passes_and_one_second_earlier_cannot(self):
        self.expect(self.check(dumpsys=dump(OTHER_LINE, now="Wed Dec 30 21:27:29 GMT+07:00 2026")), P)
        self.expect(self.check(dumpsys=dump(OTHER_LINE, now="Wed Dec 30 21:27:28 GMT+07:00 2026")), C, Hardening=C)

    def test_dump_without_current_time_cannot_pass(self):
        self.expect(self.check(dumpsys=dump(OTHER_LINE, now=None)), C, Hardening=C)

    def test_dump_with_current_time_in_another_form_cannot_pass(self):
        self.expect(self.check(dumpsys=dump(OTHER_LINE, now="1767104870")), C, Hardening=C)

    def test_run_player_start_without_a_readable_time_cannot_pass(self):
        act = [started(103, at="20:23:59"), "12-30 20:24:00:077 player piid:103 event:muted updated source:none "]
        self.expect(self.check(dumpsys=dump(OTHER_LINE, activity=act)), C, Hardening=C)

    def test_dump_in_january_of_a_player_started_in_december_passes(self):
        act = [started(103, at="12-31 23:26:00:000")]
        self.expect(self.check(dumpsys=dump(OTHER_LINE, activity=act, now="Fri Jan 01 00:30:00 GMT+07:00 2027")), P)

    def test_mute_in_an_early_dump_still_fails(self):
        self.expect(self.check(dumpsys=dump(NEW_LINE, now="Wed Dec 30 20:25:00 GMT+07:00 2026")), F, Hardening=F)

    # The banned uids list: a ban shows there even when Android does not log it (point 6)

    def test_banned_uids_list_with_the_run_uid_fails(self):
        self.expect(self.check(dumpsys=dump(OTHER_LINE, banned=" 10231")), F, Hardening=F)

    def test_banned_uids_list_with_another_uid_passes(self):
        self.expect(self.check(dumpsys=dump(OTHER_LINE, banned=" 10077 10078")), P)

    def test_banned_uids_list_in_another_form_cannot_pass(self):
        self.expect(self.check(dumpsys=dump(OTHER_LINE, banned=" uid=10077")), C, Hardening=C)

    def test_dump_without_the_banned_uids_list_cannot_pass(self):
        self.expect(self.check(dumpsys=dump(OTHER_LINE).replace("  banned uids:\n", "")), C, Hardening=C)

    # Players of the run that are no longer listed (the tester's mutants Y3 and Y4)

    def test_mute_of_a_released_run_player_fails(self):
        act = [started(99), started(103), "12-30 20:24:10:000 player piid:99 event:muted updated source:streamVolume "]
        self.expect(self.check(dumpsys=dump(OTHER_LINE, activity=act)), F, Hardening=F)

    def test_uid_line_of_a_run_whose_player_is_gone_fails(self):
        self.expect(self.check(dumpsys=dump(UID_ONLY, players=[])), F, Hardening=F)

    # No other app is named in what the reader prints (the review of a39e7df, B1)

    APP = "com.example.private.healthapp"

    def printed(self, r):
        return "\n".join(r.lines())

    def test_unknown_hardening_line_of_another_app_is_not_named_and_not_read(self):
        line = "12-30 19:46:00:009 AudioHardening playback silenced for %s (10312)" % self.APP
        r = self.check(dumpsys=dump(OTHER_LINE, line))
        self.expect(r, P)
        self.assertNotIn("healthapp", self.printed(r))
        lines, code = self.inspect(dumpsys=dump(OTHER_LINE, line, players=[player(103, pid=REAL_PID)], activity=[started(103, pid=REAL_PID)]))
        self.assertEqual(code, 0)
        self.assertNotIn("healthapp", "\n".join(lines))
        self.assertIn("1 of other apps in a form the reader does not know", "\n".join(lines))

    def test_unknown_line_of_the_run_naming_another_app_quotes_nothing(self):
        line = "12-30 19:46:00:009 AudioHardening playback silenced for %s (10231) by %s" % (PKG, self.APP)
        r = self.check(dumpsys=dump(OTHER_LINE, line))
        self.expect(r, C, Hardening=C)
        self.assertNotIn("healthapp", self.printed(r))
        self.assertNotIn("silenced", self.printed(r))
        self.assertRegex(self.hardening(r), r"first: line \d+, a hardening log line of the run")
        act = [started(103), "12-30 20:24:01:000 player piid:103 mute requested by %s" % self.APP]
        r = self.check(dumpsys=dump(OTHER_LINE, activity=act))
        self.expect(r, C, Hardening=C)
        self.assertNotIn("healthapp", self.printed(r))

    def test_unknown_players_line_of_another_app_is_not_named(self):
        bad = dump(OTHER_LINE, players=[player(103), "  Player 900 of %s started" % self.APP])
        r = self.check(dumpsys=bad)
        self.expect(r, C, Hardening=C)
        self.assertNotIn("healthapp", self.printed(r))
        self.assertIn("line 8 under players:", self.printed(r))
        lines, code = self.inspect(dumpsys=bad)
        self.assertEqual(code, 2)
        self.assertNotIn("healthapp", "\n".join(lines))

    # No text of a dump is printed (the oracle's B5): names without a dot, a Bluetooth name, a MAC address

    PRIVATE = ("ZaloChat", "Jane's AirPods", "00:11:22:33:44:55")

    def private_dumps(self, name):
        return {
            "players line": dump(OTHER_LINE, players=[player(103), "  Player 900 %s started" % name]),
            "banned uids": dump(OTHER_LINE, banned=" " + name),
            "after the banned uids": dump(OTHER_LINE, banned=" 10077\n  " + name),
            "hardening line of the run": dump(OTHER_LINE, "12-30 19:46:00:009 AudioHardening playback silenced for uid:10231 near %s" % name),
            "activity line of the run": dump(OTHER_LINE, activity=[started(103), "12-30 20:24:01:000 player piid:103 mute by %s" % name]),
            "hardening line of another app": dump(OTHER_LINE, "12-30 19:46:00:009 AudioHardening playback silenced for %s" % name),
            "banned uids heading line": dump(OTHER_LINE).replace("  banned uids:\n", "  banned uids: %s\n" % name),
            "run player line without a mute state": dump(OTHER_LINE, players=[player(103).replace("mutedState:none", "mutedBy:" + name)]),
        }

    def test_no_reason_quotes_a_name_from_a_dump(self):
        for name in self.PRIVATE:
            for where, after in self.private_dumps(name).items():
                r = self.check(dumpsys=after)
                self.assertNotIn(name, self.printed(r), (name, where))
                self.assertEqual(self.rows(r)["Hardening"], P if where == "hardening line of another app" else C, (name, where))
                if where != "hardening line of another app":
                    # The line number is the one `sed -n '<n>p'` prints: lines end at "\n" only.
                    n = next(i for i, x in enumerate(after.split("\n"), 1) if name in x)
                    self.assertRegex(self.hardening(r), r"\bline %d\b" % n, (name, where))
                pid_dump = after.replace("/%d " % PID_A, "/%d " % REAL_PID).replace("/%d\n" % PID_A, "/%d\n" % REAL_PID)
                lines, code = self.inspect(dumpsys=pid_dump)
                self.assertNotIn(name, "\n".join(lines), (name, where))
                self.assertEqual(code, 0 if where == "hardening line of another app" else 2, (name, where))

    def test_dump_that_is_not_utf8_cannot_pass_and_says_so(self):
        with tempfile.TemporaryDirectory() as d:
            paths = self.files(d, y=dump(OTHER_LINE, players=[player(103), "  Player 900 Caf\udce9 started"]))
            with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(tr.main(["read"] + paths), 2)
        self.assertIn("not UTF-8 text (line 8)", out.getvalue())
        self.assertNotIn("Caf", out.getvalue())

    # An unknown hardening line holding the run's uid as a whole number (the oracle's B6)

    def test_unknown_lines_with_the_run_uid_in_other_notations_cannot_pass(self):
        for line in ("AudioHardening playback silenced for uid:10231 pid:4242", "AudioHardening playback silenced u/pid:10231/4242", "AudioHardening uid=10231 silenced"):
            r = self.check(dumpsys=dump(OTHER_LINE, "12-30 19:46:00:009 " + line))
            self.expect(r, C, Hardening=C)
            self.assertIn("1 lines of the run the reader cannot read", self.hardening(r))

    def test_unknown_line_with_a_longer_number_holding_the_uid_is_not_the_run(self):
        for line in ("AudioHardening playback silenced for uid:102310", "AudioHardening playback silenced for uid:910231"):
            r = self.check(dumpsys=dump(OTHER_LINE, "12-30 19:46:00:009 " + line))
            self.expect(r, P)
            self.assertIn("1 new lines of other apps in a form the reader does not know, not read", self.hardening(r))

    # The five small breaks of the oracle that survived (its point 2)

    def test_the_latest_start_of_the_run_players_counts(self):
        players = [player(103), player(104)]
        act = [started(103), started(104, at="12-30 20:30:00:000")]
        self.expect(self.check(dumpsys=dump(OTHER_LINE, players=players, activity=act)), C, Hardening=C)

    def test_the_last_track_record_before_w0_counts(self):
        recs = add(GOOD, {"k": "track", "t": 50 * S, "buffer_frames": 9600, "sample_rate": RATE})
        self.expect(self.check(export_text=text(recs), dumpsys=dump(OTHER_LINE, now="Wed Dec 30 21:26:50 GMT+07:00 2026")), P)
        self.expect(self.check(dumpsys=dump(OTHER_LINE, now="Wed Dec 30 21:26:50 GMT+07:00 2026")), C, Hardening=C)

    def test_a_track_record_after_w0_does_not_count(self):
        recs = add(GOOD, {"k": "track", "t": 3000 * S, "buffer_frames": 9600, "sample_rate": RATE})
        self.expect(self.check(export_text=text(recs), dumpsys=dump(OTHER_LINE, now="Wed Dec 30 21:00:00 GMT+07:00 2026")), C, Hardening=C)

    def test_two_current_time_lines_cannot_pass(self):
        two = dump(OTHER_LINE).replace("Current time: " + NOW, "Current time: " + NOW + "\nCurrent time: " + NOW)
        self.expect(self.check(dumpsys=two), C, Hardening=C)

    def test_dump_before_with_only_a_new_player_line_of_the_run_pid_cannot_pass(self):
        r = self.check(dumpsys_before=dump(players=[], activity=[started(90)], now="Wed Dec 30 20:23:00 GMT+07:00 2026"))
        self.expect(r, C, Hardening=C)

    def test_dump_before_listing_a_player_of_the_run_pid_cannot_pass(self):
        r = self.check(dumpsys_before=dump(players=[player(103)], activity=[], now="Wed Dec 30 20:23:00 GMT+07:00 2026"))
        self.expect(r, C, Hardening=C)
        self.assertIn("may be swapped", self.hardening(r))

    # Odd values end with exit 3 and no RUN line (the oracle's point 8)

    def files(self, d, e=None, a=None, b=None, x=BEFORE, y=None):
        paths = {}
        bodies = (("e", e if e is not None else text(GOOD)), ("a", a or json.dumps(sample(T_A))), ("b", b or json.dumps(sample(T_B))), ("c", ""), ("x", x), ("y", y if y is not None else dump()))
        for name, body in bodies:
            paths[name] = os.path.join(d, name)
            with open(paths[name], "w", errors="surrogateescape") as f:
                f.write(body)
        return ["--export", paths["e"], "--sample-a", paths["a"], "--sample-b", paths["b"], "--crash-before", paths["c"], "--crash-after", paths["c"],
                "--dumpsys-audio-before", paths["x"], "--dumpsys-audio", paths["y"]]

    def test_a_value_the_output_cannot_hold_prints_nothing_and_exits_3(self):
        # A lone surrogate in a sample's state: no row is printed before the error (the oracle's N6).
        with tempfile.TemporaryDirectory() as d:
            paths = self.files(d, b=json.dumps(sample(T_B, state="playing\udce9")))
            with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
                code = tr.main(["read"] + paths)
        self.assertEqual(code, 3)
        self.assertEqual(out.getvalue(), "")
        self.assertNotIn("Traceback", err.getvalue())

    def test_dump_line_numbers_count_only_newlines(self):
        # A form feed or U+2028 inside an earlier line does not start a line, as in sed (the oracle's N5).
        after = dump(OTHER_LINE, "12-30 19:46:00:009 AudioHardening playback silenced for uid:10231").replace("# Stream activity", "# Stream\x0cactivity\u2028")
        with tempfile.TemporaryDirectory() as d:
            paths = self.files(d, y=after)
            with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(tr.main(["read"] + paths), 2)
        n = next(i for i, x in enumerate(after.split("\n"), 1) if "silenced for uid:10231" in x)
        self.assertIn("first: line %d," % n, out.getvalue())

    def test_infinity_in_a_sample_stops_with_exit_3(self):
        with tempfile.TemporaryDirectory() as d:
            b = sample(T_B)
            b["mac_after_ns"] = float("inf")
            paths = self.files(d, b=json.dumps(b))
            self.assertIn("Infinity", open(paths[5]).read())
            with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
                code = tr.main(["read"] + paths)
        self.assertEqual(code, 3)
        self.assertNotIn("RUN:", out.getvalue())
        self.assertNotIn("Traceback", err.getvalue())
        self.assertNotIn(d, err.getvalue())

    # Digital silence: every render_stats of the window has its peak above -60 dBFS

    def test_digital_silence_fails(self):
        r = self.check(export_text=text(run(peak=-200000)))
        self.expect(r, F, Volume=F)

    def test_one_silent_second_in_the_window_fails(self):
        r = self.check(export_text=text(edit(GOOD, "render_stats", 2000, 2001, peak_mdb=-200000)))
        self.expect(r, F, Volume=F)

    def test_peak_on_the_floor_passes_and_just_below_fails(self):
        self.expect(self.check(export_text=text(run(peak=-60000))), P)
        self.expect(self.check(export_text=text(run(peak=-60001))), F, Volume=F)

    def test_render_stats_missing_in_the_window_fails(self):
        r = self.check(export_text=text(drop(GOOD, {"render_stats"}, 1000, 1012)))
        self.expect(r, F, Volume=F)

    def test_render_stats_ten_seconds_apart_pass(self):
        r = self.check(export_text=text(drop(GOOD, {"render_stats"}, 1001, 1010)))
        self.expect(r, P)

    def test_silent_heard_after_no(self):
        r = self.check(heard_after="no")
        self.expect(r, F, Heard=F)

    # Disturbed

    def test_disturbed_window_3500_s(self):
        r = self.check(export_text=text(run(w1=T_W0 + 3500, t_b=T_W0 + 3518)), sample_b=sample(T_W0 + 3518))
        self.expect(r, C, Window=C)

    def test_disturbed_sample_unlocked(self):
        r = self.check(export_text=text(edit(GOOD, "state_sample", 2000, 2001, locked=0)))
        self.expect(r, C, Window=C)

    def test_disturbed_no_power_record(self):
        recs = [x for x in GOOD if x.get("k") != "power"]
        r = self.check(export_text=text(recs))
        self.expect(r, C, Window=C, Route=C, Volume=C, Survival=C, Underruns=C, Hardening=C, Audio_clock=C)

    def test_screen_woken_and_locked_again_starts_window_at_last_off(self):
        recs = add(GOOD, {"k": "screen", "t": 130 * S, "on": 1, "locked": 0}, {"k": "screen", "t": 131 * S, "on": 0, "locked": 1})
        recs = edit(recs, "state_sample", 130, 132, locked=0)
        r = self.check(export_text=text(recs))
        self.expect(r, P)
        self.assertIn("3681", [v for n, _, v in r.rows if n == "Window"][0])

    def test_screen_woken_late_leaves_a_short_window(self):
        recs = add(GOOD, {"k": "screen", "t": 500 * S, "on": 1, "locked": 0}, {"k": "screen", "t": 501 * S, "on": 0, "locked": 1})
        recs = edit(recs, "state_sample", 500, 502, locked=0)
        r = self.check(export_text=text(recs))
        self.expect(r, C, Window=C)

    # Logger dead

    def test_logger_dead(self):
        recs = drop(GOOD, {"state_sample", "underrun_sample", "timestamp", "device_sample"}, T_W0, T_B + 10)
        r = self.check(export_text=text(recs))
        self.expect(r, F, Window=F, Route=F, Volume=F, Survival=F, Underruns=F, Audio_clock=C)

    def test_too_few_samples_never_pass(self):
        recs = [x for x in GOOD if not (x.get("k") in ("state_sample", "underrun_sample") and T_W0 * S < x["t"] < T_W1 * S and x["t"] // S % 2 == 0)]
        r = self.check(export_text=text(recs))
        self.expect(r, F, Window=F, Route=F, Volume=F, Survival=F, Underruns=F)

    # Export of another run

    def test_export_of_another_run(self):
        recs = copy.deepcopy(GOOD)
        recs[0]["run_id"] = RUN_X
        r = self.check(export_text=text(recs))
        self.expect(r, C, Window=C, Route=C, Volume=C, Survival=C, Continuity=C, Underruns=C, Hardening=C, Audio_clock=C)
        self.assertIn("export is of another run", r.lines())

    def test_export_of_another_run_with_samples_that_show_failure(self):
        recs = copy.deepcopy(GOOD)
        recs[0]["run_id"] = RUN_X
        r = self.check(export_text=text(recs), sample_b=sample(T_B, pid=999, state="idle", frames=0))
        self.expect(r, F, Window=C, Route=C, Volume=C, Survival=F, Continuity=F, Underruns=C, Hardening=C, Audio_clock=C)

    def test_export_missing(self):
        r = self.check(export_text=None)
        self.expect(r, C, Window=C, Route=C, Volume=C, Survival=C, Continuity=C, Underruns=C, Hardening=C, Audio_clock=C)

    # Missing inputs

    def test_missing_heard_answers(self):
        r = self.check(heard_before=None, heard_after=None)
        self.expect(r, C, Heard=C)

    def test_missing_dumpsys_on_sdk_37(self):
        r = self.check(dumpsys=None)
        self.expect(r, C, Hardening=C)

    def test_empty_dumpsys_on_sdk_37(self):
        r = self.check(dumpsys="")
        self.expect(r, C, Hardening=C)

    def test_missing_sample_a(self):
        r = self.check(sample_a=None)
        self.expect(r, C, Window=C, Route=C, Volume=C, Survival=C, Continuity=C, Underruns=C, Hardening=C, System_clock=C, Audio_clock=C)

    def test_missing_crash_file(self):
        r = self.check(crash_after=None)
        self.expect(r, C, Survival=C)

    def test_more_crash_lines_after_than_before(self):
        r = self.check(crash_before="", crash_after="12-30 10:00:00 E AndroidRuntime: FATAL EXCEPTION in " + PKG + "\n")
        self.expect(r, F, Survival=F)

    def test_fewer_crash_lines_after_than_before(self):
        r = self.check(crash_before="12-30 10:00:00 E AndroidRuntime: FATAL EXCEPTION in " + PKG + "\n", crash_after="")
        self.expect(r, F, Survival=F)
        self.assertIn("crash lines 1 before, 0 after", [v for n, _, v in r.rows if n == "Survival"][0])

    # Dropped records (the review of 6d31972, N2)

    def test_dropped_records_in_sample_b(self):
        b = sample(T_B)
        b["status"]["events_dropped"] = 47
        self.expect(self.check(sample_b=b), C, Window=C)

    def test_dropped_records_in_sample_a(self):
        a = sample(T_A)
        a["status"]["events_dropped"] = 1
        r = self.check(sample_a=a)
        self.expect(r, C, Window=C)

    def test_dropped_records_in_the_export(self):
        self.expect(self.check(export_text=text(add(GOOD, {"k": "events_dropped", "t": 900 * S, "render": 0, "main": 3}))), C, Window=C)

    # Survival details

    def test_service_left_foreground_in_window(self):
        r = self.check(export_text=text(add(GOOD, {"k": "service", "t": 2000 * S, "state": "background", "fgs_type": 0})))
        self.expect(r, F, Survival=F)

    def test_sample_with_other_fgs_type(self):
        r = self.check(export_text=text(edit(GOOD, "state_sample", 2000, 2001, fgs_type=0)))
        self.expect(r, F, Survival=F)

    # Underruns

    def test_underruns_around_the_lock_fail(self):
        # 40 underruns 3 s after the lock fall before W0 + 10 s: only the status rows see them.
        b = sample(T_B)
        b["status"]["underruns"] = 40
        r = self.check(sample_b=b)
        self.expect(r, F, Underruns=F)

    def test_falling_status_underrun_count_fails(self):
        a = sample(T_A)
        a["status"]["underruns"] = 40
        self.expect(self.check(sample_a=a), F, Underruns=F)

    def test_status_underruns_unavailable_cannot_pass(self):
        b = sample(T_B)
        b["status"]["underruns"] = -1
        r = self.check(sample_b=b)
        self.expect(r, C, Underruns=C)

    def test_underrun_delta(self):
        r = self.check(export_text=text(edit(GOOD, "underrun_sample", 2000, 2001, count=1, delta=1)))
        self.expect(r, F, Underruns=F)

    def test_underrun_read_failed(self):
        r = self.check(export_text=text(edit(GOOD, "underrun_sample", 2000, 2001, ok=0)))
        self.expect(r, C, Underruns=C)

    def test_three_second_gap(self):
        # Two missing samples leave coverage intact but open a 3 s gap.
        r = self.check(export_text=text(drop(GOOD, {"underrun_sample"}, 2000, 2002)))
        self.expect(r, F, Underruns=F)

    # Coverage: N is 99 % of the seconds from W0 + 10 s to W1, rounded up: ceil(0.99 x 3 690) = 3 654.
    # The good run has 3 690 of each kind there; each removed second leaves a 2.0 s gap, not above 2 s.

    def test_coverage_exactly_n_passes(self):
        r = self.check(export_text=text(thin(GOOD, 3690 - 3654)))
        self.expect(r, P)

    def test_coverage_n_minus_one_fails(self):
        r = self.check(export_text=text(thin(GOOD, 3690 - 3653)))
        self.expect(r, F, Window=F, Route=F, Volume=F, Survival=F, Underruns=F)

    # The edge rule: 30 s missing at either end leaves 3 660 samples, above N, and still fails.

    def test_first_30_s_of_the_window_missing_fails(self):
        r = self.check(export_text=text(drop(GOOD, {"state_sample", "underrun_sample"}, T_W0 + 10, T_W0 + 40)))
        self.assertEqual(self.rows(r)["Window"], F)
        self.assertEqual(r.run, F)

    def test_last_30_s_of_the_window_missing_fails(self):
        r = self.check(export_text=text(drop(GOOD, {"state_sample", "underrun_sample"}, T_W1 - 30, T_W1)))
        self.assertEqual(self.rows(r)["Window"], F)
        self.assertEqual(r.run, F)

    # Continuity on the AVD: corrected by the audio clock e only when both samples say emulator,
    # Underruns reads Pass, the timestamps span at least 180 s and |e| <= 0.5 %.

    def avd(self, ppm, target_a="emulator", target_b="emulator", short=True, frames_cut=0, recs=None, device=AVD, **over):
        w1, tb = (T_W0 + 200, T_W0 + 210) if short else (T_W1, T_B)
        b = sample(tb, target=target_b, frames=frames_at(T_A) + round(RATE * (1 + ppm / 1e6) * (tb - T_A)) - frames_cut)
        return self.check(
            export_text=text(recs if recs is not None else run(w1=w1, t_b=tb, ts_ppm=ppm, device=device)),
            sample_a=sample(T_A, target=target_a),
            sample_b=b,
            min_window=180 if short else 3600,
            **over,
        )

    def continuity_value(self, r):
        return [v for n, _, v in r.rows if n == "Continuity"][0]

    def test_avd_clock_corrected_continuity_passes(self):
        r = self.avd(-1900)
        self.expect(r, C, Audio_clock=C)
        self.assertIn("corrected for the emulator's audio clock", self.continuity_value(r))
        self.assertIn("-1900 ppm", self.continuity_value(r))

    def test_avd_numbers_with_device_targets_fail(self):
        r = self.avd(-1900, target_a="device", target_b="device", short=False)
        self.expect(r, F, Continuity=F, Audio_clock=F)
        self.assertNotIn("corrected", self.continuity_value(r))

    def test_avd_numbers_with_emulator_targets_long_window(self):
        r = self.avd(-1900, short=False)
        self.expect(r, F, Audio_clock=F)
        self.assertIn("corrected", self.continuity_value(r))

    def test_avd_clock_beyond_half_percent_is_not_corrected(self):
        r = self.avd(-6000)
        self.expect(r, F, Continuity=F, Audio_clock=C)
        self.assertNotIn("corrected", self.continuity_value(r))

    def test_avd_underrun_present_is_not_corrected(self):
        recs = edit(run(w1=T_W0 + 200, t_b=T_W0 + 210, ts_ppm=-1900, device=AVD), "underrun_sample", 200, 201, count=1, delta=1)
        r = self.avd(-1900, recs=recs)
        self.expect(r, F, Continuity=F, Underruns=F, Audio_clock=C)

    def test_avd_spoil_b_still_fails(self):
        n = round(RATE * (1 - 0.0019) * (T_W0 + 210 - T_A))
        r = self.avd(-1900, frames_cut=n // 100 + 1)
        self.expect(r, F, Continuity=F, Audio_clock=C)

    def test_avd_mixed_targets_are_not_corrected(self):
        r = self.avd(-1900, target_b="device", short=False)
        self.expect(r, F, Continuity=F, Audio_clock=F)
        r = self.avd(-1900, target_a="device", short=False)
        self.expect(r, F, Continuity=F, Audio_clock=F)

    def test_avd_timestamps_under_180_s_apart_are_not_corrected(self):
        recs = edit(run(w1=T_W0 + 200, t_b=T_W0 + 210, ts_ppm=-1900, device=AVD), "timestamp", 250, 400, ok=0)
        r = self.avd(-1900, recs=recs)
        self.expect(r, F, Continuity=F, Audio_clock=C)

    # The emulator rules need the run's own device record to name an emulator image. A phone
    # reached with adb -e, a typed --target emulator or a missing record gets neither the clock
    # correction nor a short window.

    def test_phone_record_with_both_samples_typed_emulator(self):
        r = self.avd(-1900, device=PHONE)
        self.assertEqual((r.code, r.rows, r.run), (3, [], None))
        r = self.avd(-1900, device=PHONE, short=False)
        self.expect(r, F, Continuity=F, Audio_clock=F)
        self.assertNotIn("corrected", self.continuity_value(r))

    def test_missing_device_record_fails_closed(self):
        for short in (True, False):
            recs = [x for x in run(w1=T_W0 + 200 if short else T_W1, t_b=T_W0 + 210 if short else T_B, ts_ppm=-1900, device=AVD) if x.get("k") != "device"]
            r = self.avd(-1900, recs=recs, short=short)
            if short:
                self.assertEqual((r.code, r.rows, r.run), (3, [], None))
            else:
                self.expect(r, F, Survival=C, Continuity=F, Hardening=C, Audio_clock=F)
                self.assertNotIn("corrected", self.continuity_value(r))

    def test_emulator_record_with_one_device_sample(self):
        for target_a, target_b in (("emulator", "device"), ("device", "emulator")):
            r = self.avd(-1900, target_a=target_a, target_b=target_b)
            self.assertEqual((r.code, r.rows, r.run), (3, [], None))
            r = self.avd(-1900, target_a=target_a, target_b=target_b, short=False)
            self.expect(r, F, Continuity=F, Audio_clock=F)

    def test_unclear_emulator_records_fail_closed(self):
        for device in (("google", "sdk_gphone64_arm64"), ("Google", "sdk_gphone64_arm64 "), ("Google", "Pixel 9"), ("Google", None)):
            r = self.avd(-1900, device=device)
            self.assertEqual(r.code, 3, device)

    # Sample B must close the window

    def test_sample_b_is_sample_a(self):
        r = self.check(sample_b=sample(T_A))
        self.expect(r, C, Volume=C, Continuity=C, System_clock=C)
        self.assertIn("sample B is not later than sample A", self.continuity_value(r))

    def test_sample_b_before_the_unplug(self):
        r = self.check(sample_b=sample(T_A + 3))
        self.expect(r, C, Volume=C, Continuity=C, System_clock=C)
        self.assertIn("before the window ended", self.continuity_value(r))

    def test_sample_b_inside_the_window(self):
        r = self.check(sample_b=sample(2000))
        self.expect(r, C, Volume=C, Continuity=C, System_clock=C)

    def test_sample_b_at_w1_passes(self):
        self.expect(self.check(sample_b=sample(T_W1)), P)

    def test_early_sample_b_with_too_few_frames_still_fails(self):
        r = self.check(sample_b=sample(2000, frames=frames_at(T_A)))
        self.expect(r, F, Volume=C, Continuity=F, System_clock=C)

    # Android below 10: fgs_type is -1, so Survival cannot pass and the reader says why

    def test_sdk_28_survival_cannot_pass(self):
        r = self.check(export_text=text(edit(run(sdk=28), "state_sample", 0, 10**6, fgs_type=-1)), dumpsys=None, dumpsys_before=None)
        self.expect(r, C, Survival=C)
        self.assertIn("the trial needs Android 10 (SDK 29) or later; the device record says SDK 28", r.lines())

    # System clock: rtt 0.1 s at each sample, so u = 0.12 s

    def test_system_clock_drift_030_passes(self):
        r = self.check(sample_b=sample(T_B, drift=0.30))
        self.expect(r, P)

    def test_system_clock_drift_150_fails(self):
        r = self.check(sample_b=sample(T_B, drift=1.50))
        self.expect(r, F, System_clock=F)

    def test_system_clock_drift_100_cannot_check(self):
        r = self.check(sample_b=sample(T_B, drift=1.00))
        self.expect(r, C, System_clock=C)

    # Audio clock

    def test_audio_clock_inside_one_second_per_hour(self):
        r = self.check(export_text=text(run(ts_ppm=200)))
        self.expect(r, P)

    def test_audio_clock_outside_one_second_per_hour(self):
        r = self.check(export_text=text(run(ts_ppm=400)))
        self.expect(r, F, Audio_clock=F)

    def test_audio_clock_timestamps_less_than_3000_s_apart(self):
        r = self.check(export_text=text(edit(GOOD, "timestamp", 2500, 4000, ok=0)))
        self.expect(r, C, Audio_clock=C)

    # Minimum window

    def test_min_window_below_3600_refused_for_device(self):
        r = self.check(min_window=180)
        self.assertEqual(r.code, 3)
        self.assertEqual(r.rows, [])
        self.assertFalse(any(x.startswith("RUN:") for x in r.lines()))

    def test_min_window_180_on_emulator(self):
        w1, tb = T_W0 + 200, T_W0 + 210
        r = self.check(
            export_text=text(run(w1=w1, t_b=tb, device=AVD)),
            sample_a=sample(T_A, target="emulator"),
            sample_b=sample(tb, target="emulator"),
            min_window=180,
        )
        self.expect(r, C, Audio_clock=C)

    # The sample command

    def sample_main(self, out, fail=False):
        calls = []

        def fake(flag, *args):
            calls.append((flag,) + args)
            if fail and "content" in args:
                raise subprocess.CalledProcessError(1, "adb")
            if args[:2] == ("shell", "cat"):
                return "5100.25 9000.00\n"
            return "Row: 0 state=playing, run_id=" + RUN_A + ", pid=4242, elapsed_ns=12, run_elapsed_ns=7, frames_rendered=480, underruns=0, short_writes=0, fgs_type=2, events_dropped=0, commands_refused=0\n"

        real = tr.adb
        tr.adb = fake
        try:
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                code = tr.main(["sample", "--target", "device", "--out", out])
        finally:
            tr.adb = real
        return code, calls

    def test_sample_writes_its_file(self):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "sample-A.json")
            code, calls = self.sample_main(out)
            self.assertEqual(code, 0)
            data = json.load(open(out))
            self.assertEqual((data["target"], data["uptime_s"], data["status"]["frames_rendered"]), ("device", 5100.25, 480))
            self.assertTrue(all(c[0] == "-d" for c in calls))

    def test_failed_sample_leaves_no_file(self):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "sample-B.json")
            code, _ = self.sample_main(out, fail=True)
            self.assertEqual(code, 3)
            self.assertFalse(os.path.lexists(out))

    def test_sample_refuses_an_existing_out_before_any_adb_call(self):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "sample-A.json")
            with open(out, "w") as f:
                f.write("sample A\n")
            code, calls = self.sample_main(out)
            self.assertEqual((code, calls), (3, []))
            self.assertEqual(open(out).read(), "sample A\n")

    # The tool check of trial.md 3.1b: lists what it can read, judges nothing

    def inspect(self, **over):
        args = dict(export_text=text(GOOD), sample_a=sample(T_A, pid=REAL_PID), sample_b=sample(T_B, pid=REAL_PID), crash_before="", crash_after="",
                    dumpsys_before=real("d0-before-install"), dumpsys=real("d1-playing-locked"))
        args.update(over)
        return tr.inspect(**args)

    def test_inspect_lists_readable_files_and_judges_nothing(self):
        lines, code = self.inspect()
        self.assertEqual(code, 0)
        self.assertFalse(any(x.startswith("RUN") or x.split(":")[0] in ROWS for x in lines))
        self.assertTrue(lines[0].startswith("TOOL CHECK ONLY"))
        self.assertIn("1 of pid 3165", "\n".join(lines))

    def test_inspect_names_what_it_cannot_read(self):
        bad = dump().replace("# Native state caching", "Audio routes:")
        lines, code = self.inspect(dumpsys=bad, export_text=text(add(GOOD, {"k": "new_kind", "t": 5 * S})))
        self.assertEqual(code, 2)
        joined = "\n".join(lines)
        self.assertIn("cannot read: 1 record kind(s) the reader does not know, first at line", joined)
        self.assertNotIn("new_kind", joined)
        self.assertIn("cannot read: cannot read this form", joined)
        self.assertNotIn("RUN", joined)

    def test_inspect_reports_what_leaves_hardening_at_cant_check_yet(self):
        # Each of these reads Can't check yet in read; the tool check must not call them readable.
        d1 = real("d1-playing-locked")
        cases = {
            "no mute state": d1.replace(" mutedState:none", ""),
            "no new player line": "\n".join(x for x in d1.splitlines() if "new player" not in x),
            "no player of the pid": d1.replace("u/pid:10231/3165", "u/pid:10231/3166").replace("uid/pid:10231/3165", "uid/pid:10231/3166"),
            "no Current time": "\n".join(x for x in d1.splitlines() if not x.startswith("Current time:")),
        }
        for name, after in cases.items():
            lines, code = self.inspect(dumpsys=after)
            self.assertEqual(code, 2, name)
            self.assertIn("dumpsys audio after:   cannot read", "\n".join(lines), name)
        lines, code = self.inspect(dumpsys_before=d1, dumpsys=d1)
        self.assertEqual(code, 2)
        self.assertIn("identical", "\n".join(lines))
        r = self.real_check(d1, d1)
        self.assertIn("identical", self.hardening(r))

    def test_no_printed_value_can_start_a_line(self):
        recs = copy.deepcopy(GOOD)
        recs[1]["model"] = "Phone 9\nRUN: Pass"
        lines, code = self.inspect(export_text=text(recs))
        self.assertFalse(any(x.startswith("RUN") for x in "\n".join(lines).splitlines()))
        a = sample(T_A)
        a["status"]["state"] = "playing\nRUN: Pass"
        r = self.check(sample_a=a)
        self.assertEqual([x for x in "\n".join(r.lines()).splitlines() if x.startswith("RUN")], ["RUN: Fail"])

    def test_inspect_never_opens_a_short_window_for_a_phone(self):
        # The tool check has no --min-window; read still refuses a short window for a phone.
        with tempfile.TemporaryDirectory() as d:
            paths = {}
            for name, body in (("e", text(GOOD)), ("a", json.dumps(sample(T_A))), ("b", json.dumps(sample(T_B))), ("c", ""), ("x", BEFORE), ("y", dump())):
                paths[name] = os.path.join(d, name)
                open(paths[name], "w").write(body)
            common = ["--export", paths["e"], "--sample-a", paths["a"], "--sample-b", paths["b"], "--crash-before", paths["c"], "--crash-after", paths["c"],
                      "--dumpsys-audio-before", paths["x"], "--dumpsys-audio", paths["y"]]
            with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(tr.main(["inspect"] + common), 0)
                self.assertEqual(tr.main(["read"] + common + ["--min-window", "180"]), 3)
                with self.assertRaises(SystemExit) as e:
                    tr.main(["inspect"] + common + ["--min-window", "180"])
                self.assertEqual(e.exception.code, 3)
            self.assertNotIn("RUN:", out.getvalue())

    # Sample command parsing

    def test_status_row_parsing(self):
        out = "Row: 0 state=playing, run_id=" + RUN_A + ", pid=4242, elapsed_ns=12, run_elapsed_ns=7, frames_rendered=480, underruns=0, short_writes=0, fgs_type=2, events_dropped=0, commands_refused=0\r\n"
        st = tr.parse_status(out)
        self.assertEqual(st["state"], "playing")
        self.assertEqual(st["run_id"], RUN_A)
        self.assertEqual(st["frames_rendered"], 480)
        self.assertEqual(st["fgs_type"], 2)
        self.assertEqual(len(st), 11)

    # The runner (contract rev 2, criterion runner). Each case runs the runner of this same file in a
    # child process: on a copy with one case added, or on this file for an unknown name.

    RUNNER_MARK = '\nif __name__ == "__main__":\n'

    def run_runner(self, path, names):
        p = subprocess.run([sys.executable, "-I", str(path)] + names, capture_output=True, text=True, timeout=120)
        return p.returncode, p.stdout + p.stderr

    def run_copy_with(self, added, name):
        """Runs the runner of a copy of this file, with `added` defining Cases.<name>, on that case and one plain case."""
        src = pathlib.Path(__file__).read_text()
        self.assertEqual(src.count(self.RUNNER_MARK), 1)
        with tempfile.TemporaryDirectory() as d:
            here = pathlib.Path(d)
            (here / "trial_read.py").write_text(pathlib.Path(__file__).with_name("trial_read.py").read_text())
            (here / "trial_read_test.py").write_text(src.replace(self.RUNNER_MARK, "\n\n" + added + "\n" + self.RUNNER_MARK))
            return self.run_runner(here / "trial_read_test.py", ["test_status_row_parsing", name])

    def assert_refused(self, code, out):
        self.assertEqual(code, 1, out)
        for line in out.splitlines():
            self.assertFalse(line.startswith("TRIAL READER"), out)

    def test_runner_refuses_a_skipped_case(self):
        control = "def _added(self):\n    self.assertTrue(True)\n\nCases.test_zz_added = _added\n"
        code, out = self.run_copy_with(control, "test_zz_added")
        self.assertEqual(code, 0, out)
        self.assertIn("TRIAL READER CASE OK test_zz_added\n", out)
        self.assertIn("TRIAL READER NAMED CASES OK 2\n", out)
        skipped = "@unittest.skip('added')\ndef _added(self):\n    self.fail('skipped cases do not run')\n\nCases.test_zz_added = _added\n"
        self.assert_refused(*self.run_copy_with(skipped, "test_zz_added"))
        skipped_inside = "def _added(self):\n    self.skipTest('added')\n\nCases.test_zz_added = _added\n"
        self.assert_refused(*self.run_copy_with(skipped_inside, "test_zz_added"))

    def test_runner_refuses_expected_failures_and_unexpected_successes(self):
        failing = "@unittest.expectedFailure\ndef _added(self):\n    self.fail('added')\n\nCases.test_zz_added = _added\n"
        self.assert_refused(*self.run_copy_with(failing, "test_zz_added"))
        passing = "@unittest.expectedFailure\ndef _added(self):\n    self.assertTrue(True)\n\nCases.test_zz_added = _added\n"
        self.assert_refused(*self.run_copy_with(passing, "test_zz_added"))

    def test_runner_refuses_an_unknown_name(self):
        code, out = self.run_runner(pathlib.Path(__file__), ["test_status_row_parsing", "test_no_such_case"])
        self.assert_refused(code, out)
        self.assertIn("unknown case: test_no_such_case", out)


def run_cases(names):
    """Runs the named cases, or all cases when none is named; returns the exit code."""
    known = unittest.defaultTestLoader.getTestCaseNames(Cases)
    unknown = [n for n in names if n not in known]
    if unknown:
        print("unknown case: %s" % ", ".join(unknown), file=sys.stderr)
        return 1
    result = unittest.TextTestRunner(verbosity=1).run(unittest.TestSuite([Cases(n) for n in (names or known)]))
    refused = len(result.skipped) + len(result.expectedFailures) + len(result.unexpectedSuccesses)
    if refused:
        print("refused: %d skipped cases, expected failures or unexpected successes" % refused, file=sys.stderr)
    if not result.wasSuccessful() or refused or result.testsRun < 1:
        return 1
    if names:
        for n in names:
            print("TRIAL READER CASE OK %s" % n)
        print("TRIAL READER NAMED CASES OK %d" % len(names))
    else:
        print("TRIAL READER CASES OK %d" % result.testsRun)
    return 0


if __name__ == "__main__":
    sys.exit(run_cases(sys.argv[1:]))
