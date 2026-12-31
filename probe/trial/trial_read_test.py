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
import re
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

    def test_good_run_at_sdk_36_cannot_pass_hardening(self):
        r = self.check(export_text=text(run(sdk=36)), dumpsys=None, heard_min20="yes", heard_min40="yes")
        self.expect(r, C, Hardening=C)
        hard = [v for n, _, v in r.rows if n == "Hardening"][0]
        self.assertIn("not judged at SDK 36", hard)
        self.assertFalse(any("n/a" in v for _, _, v in r.rows))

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
        # The same at SDK 35: a track record 12 s before W1 would let a dump taken 296 s after the start pass.
        recs = add(run(sdk=35, w1=T_W0 + 200, t_b=T_W0 + 215), {"k": "track", "t": 300 * S, "buffer_frames": 9600, "sample_rate": RATE})
        self.assert_cant35(self.check35(export_text=text(recs), after=f35(phone=P35_PHONE_EARLY)), "SDK 35 track after W0", "taken before the window ended")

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
        self.assertEqual(err.getvalue(), "trial_read: cannot read a value in the input files (UnicodeEncodeError); no result\n")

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
        r = self.check(export_text=text(edit(run(sdk=28), "state_sample", 0, 10**6, fgs_type=-1)), dumpsys=None, dumpsys_before=None,
                       heard_min20="yes", heard_min40="yes")
        self.expect(r, C, Survival=C, Hardening=C)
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

    def sample_main(self, out, fail=False, where=("--transport", "7")):
        calls = []

        def fake(cmd):
            n = 1 if list(cmd[:1]) == ["-e"] else 2
            flag, args = tuple(cmd[:n]), tuple(cmd[n:])
            calls.append(flag + args)
            if fail and "content" in args:
                raise subprocess.CalledProcessError(1, "adb")
            if args[:2] == ("shell", "cat"):
                return "5100.25 9000.00\n"
            return "Row: 0 state=playing, run_id=" + RUN_A + ", pid=4242, elapsed_ns=12, run_elapsed_ns=7, frames_rendered=480, underruns=0, short_writes=0, fgs_type=2, events_dropped=0, commands_refused=0\n"

        real = tr.adb_run
        tr.adb_run = fake
        try:
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                code = tr.main(["sample"] + list(where) + ["--out", out])
        finally:
            tr.adb_run = real
        return code, calls

    def test_sample_writes_its_file(self):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "sample-A.json")
            code, calls = self.sample_main(out)
            self.assertEqual(code, 0)
            data = json.load(open(out))
            self.assertEqual((data["target"], data["uptime_s"], data["status"]["frames_rendered"]), ("device", 5100.25, 480))
            self.assertEqual(len(calls), 2)
            self.assertTrue(all(c[:2] == ("-t", "7") for c in calls))
            # --target emulator reaches the record and the adb calls
            out = os.path.join(d, "sample-E.json")
            code, calls = self.sample_main(out, where=("--target", "emulator"))
            self.assertEqual((code, json.load(open(out))["target"]), (0, "emulator"))
            self.assertTrue(calls and all(c[:1] == ("-e",) for c in calls))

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

    # Android 15 at SDK 35 (contract rev 2 of probe-trial-reader-muting)

    def check35(self, after=None, before=None, **over):
        """Read a run at SDK 35 (the short export unless one is given) with the two filtered dumps."""
        args = dict(export_text=EXPORT35, sample_a=sample(T_A, pid=P35_PID), sample_b=sample(T_W0 + 215, pid=P35_PID),
                    dumpsys=f35() if after is None else after, dumpsys_before=F35_BEFORE if before is None else before,
                    hand_mute_seen="yes", heard_min20="yes", heard_min40="yes")
        args.update(over)
        r = self.check(**args)
        # No reason quotes a kept line of a filtered file: each reason is fixed words and numbers.
        printed = self.printed(r)
        for t in (args["dumpsys"], args["dumpsys_before"]):
            for x in (t or "").split("\n"):
                if " piid:" in x or " uid:" in x or "uid/pid:" in x:
                    self.assertNotIn(x, printed)
        return r

    def check35_long(self, **over):
        return self.check35(**dict(dict(export_text=EXPORT35_LONG, sample_b=sample(T_B, pid=P35_PID), after=f35(phone=P35_PHONE_LONG)), **over))

    def assert_fails35(self, raw, why):
        r = self.check35(after=f35(raw))
        self.assertEqual(self.rows(r)["Hardening"], F, (why, self.hardening(r)))
        self.assertEqual(r.run, F, why)
        return r

    def test_sdk35_early_run_muted_by_volume_fails(self):
        # Only the player line's mutedState shows the mute: no event line (so ignoring mutedState alone is caught).
        raw = fail35()["mutedState streamVolume"]
        self.assertNotIn("event:muted", raw)
        r = self.assert_fails35(raw, "mutedState")
        self.assertIn("the run's player 103 has mutedState streamVolume", self.hardening(r))

    def test_sdk35_early_run_muted_by_appops_fails(self):
        r = self.assert_fails35(fail35()["mutedState appOps, source appOps"], "appOps")
        self.assertIn("mutedState appOps", self.hardening(r))

    def test_sdk35_early_mute_event_before_unmute_fails(self):
        # Only the events show the mute: the player line says none now (so ignoring the events alone is caught).
        raw = fail35()["source streamVolume then none"]
        self.assertIn("mutedState:none ", raw)
        r = self.assert_fails35(raw, "events")
        self.assertIn("a mute event of the run's player 103, source streamVolume", self.hardening(r))

    def test_sdk35_early_call_muting_of_run_fails(self):
        self.assertIn("call: muting of the run's player 103", self.hardening(self.assert_fails35(fail35()["call: muting"], "call")))

    def test_sdk35_early_banned_run_uid_fails(self):
        self.assertIn("the run's uid 10207 in banned uids", self.hardening(self.assert_fails35(fail35()["banned uid"], "banned")))
        base = P35_SYS_STARTS + [start35()] + events35()
        self.assert_fails35(a15(activity=base + ["12-31 09:34:00:000 banning uid:10207"]), "banning uid")

    def test_sdk35_early_refused_start_of_run_fails(self):
        self.assert_fails35(fail35()["refused start"], "refused start")

    def test_sdk35_early_run_piid_in_call_ring_list_fails(self):
        self.assertIn("in muted player piids due to call/ring", self.hardening(self.assert_fails35(fail35()["call/ring list"], "call/ring")))

    def test_sdk35_early_run_piid_in_faded_out_list_fails(self):
        self.assertIn("in faded out players", self.hardening(self.assert_fails35(fail35()["faded out list"], "faded")))

    def test_sdk35_early_run_piid_awaiting_device_fails(self):
        self.assertIn("awaiting device connection", self.hardening(self.assert_fails35(fail35()["awaiting list"], "awaiting")))

    def test_sdk35_early_fading_out_of_run_fails(self):
        self.assertIn("fading out of the run's player 103", self.hardening(self.assert_fails35(fail35()["fading out"], "fading out")))

    def test_sdk35_unknown_mute_word_of_run_fails(self):
        for name in ("unknown mutedState word", "unknown source word"):
            r = self.assert_fails35(fail35()[name], name)
            self.assertIn("(unknown)", self.hardening(r))
            self.assertNotIn("samsungMute", self.printed(r))

    def test_sdk35_late_run_muted_by_op_play_audio_fails(self):
        raw = fail35()["late mutedState opPlayAudio"]
        self.assertIn("deviceIds:[2]", raw)
        r = self.assert_fails35(raw, "late")
        self.assertIn("form late", self.hardening(r))
        self.assertIn("mutedState opPlayAudio", self.hardening(r))

    def assert_cant35(self, r, why, reason=None):
        self.assertEqual(self.rows(r)["Hardening"], C, (why, self.hardening(r)))
        self.assertNotEqual(r.run, P, why)
        self.assertNotIn("n/a", self.hardening(r))
        if reason:
            self.assertIn(reason, self.hardening(r), why)

    def test_sdk35_unknown_form_cannot_pass(self):
        for why, raw in (("Android 17 dump", dump()), ("cut short", a15().replace("  allowed capture policies:", "*** SERVICE 'audio' DUMP TIMEOUT (10000ms) EXPIRED ***")),
                         ("empty", ""), ("Android 17 heading in an Android 15 dump", a15().replace("Audio routes:", "## Hardening enforcement\nAudio routes:"))):
            after = f35(raw)
            self.assertEqual(after, "QN filtered dumpsys audio 1\nphone time: %s\nform: unknown\n" % P35_PHONE, why)
            self.assert_cant35(self.check35(after=after), why, "form unknown")
            self.assert_cant35(self.check35(before=tr.filter_dump(raw, P35_BEFORE_TIME, None)), why, "form unknown")

    def test_sdk35_headings_out_of_order_cannot_pass(self):
        lines = a15().split("\n")
        i, j = lines.index("  players:"), lines.index("Events log: Hardening enforcement")
        lines[i], lines[j] = lines[j], lines[i]
        self.assert_cant35(self.check35(after=f35("\n".join(lines))), "players before hardening", "form unknown")
        lines = a15().split("\n")
        i, j = lines.index("  players:"), lines.index("  banned uids:")
        lines[i], lines[j] = lines[j], lines[i]
        self.assert_cant35(self.check35(after=f35("\n".join(lines))), "banned before players", "form unknown")
        # The three other lists are read where they are, between players: and the activity log.
        lines = a15().split("\n")
        i, j = lines.index("  banned uids:"), lines.index("  muted players (piids) awaiting device connection:")
        lines[i], lines[j] = lines[j], lines[i]
        self.assertEqual(self.rows(self.check35(after=f35("\n".join(lines))))["Hardening"], P)

    def test_sdk35_no_end_marker_cannot_pass(self):
        self.assert_cant35(self.check35(after=f35(a15().replace("  allowed capture policies:\n", ""))), "no end marker", "form unknown")

    def test_sdk35_one_dump_missing_cannot_pass(self):
        self.assert_cant35(self.check35(before=""), "before missing", "before the install: missing or empty")
        self.assert_cant35(self.check35(after=""), "after missing", "after the run: missing or empty")
        r = self.check(export_text=EXPORT35, sample_a=sample(T_A, pid=P35_PID), sample_b=sample(T_W0 + 215, pid=P35_PID), dumpsys=None, dumpsys_before=None,
                       hand_mute_seen="yes", heard_min20="yes", heard_min40="yes")
        self.assert_cant35(r, "neither", "missing or empty")

    def test_sdk35_raw_dump_cannot_pass(self):
        self.assert_cant35(self.check35(after=a15()), "raw after", "not a filtered file")
        self.assert_cant35(self.check35(before=A15_BEFORE), "raw before", "not a filtered file")
        self.assert_cant35(self.check35(after=f35().replace("dropped: players 0", "dropped: players x")), "a broken filtered file", "line 5 of the filtered file")

    def test_sdk35_no_run_player_cannot_pass(self):
        self.assert_cant35(self.check35(after=f35(a15(players=P35_SYS))), "no run player", "lists no player of the run's process")
        self.assert_cant35(self.check35(after=f35(pid=None)), "dump without --pid", "lists no player of the run's process")

    def test_sdk35_swapped_files_cannot_pass(self):
        r = self.check35(after=f35(phone=P35_PHONE), before=tr.filter_dump(a15(), P35_BEFORE_TIME, None))
        self.assert_cant35(r, "swapped", "already shows pid 4302")

    def test_sdk35_run_start_pushed_out_cannot_pass(self):
        r = self.check35(after=f35(a15(activity=P35_SYS_STARTS + events35()[1:])))
        self.assert_cant35(r, "pushed out", "no longer holds the start of player 103")

    def test_sdk35_without_phone_time_cannot_pass(self):
        for phone in (None, "", "Thu Dec 31 09:36:30 +07 2026", "2026-13-31 09:36:30"):
            after = f35(phone=phone)
            self.assertIn("\nphone time: unknown\n", after)
            self.assert_cant35(self.check35(after=after), phone, "has no phone time")

    def test_sdk35_dump_taken_early_cannot_pass(self):
        self.assert_cant35(self.check35(after=f35(phone=P35_PHONE_EARLY)), "early", "taken before the window ended")
        self.assertEqual(self.rows(self.check35(after=f35(phone="2026-12-31 09:36:13")))["Hardening"], P)  # 309.1 s, the bound is 309.0 s
        self.assert_cant35(self.check35(after=f35(phone="2026-12-31 09:36:11")), "just early", "taken before the window ended")

    def test_sdk35_unread_player_line_cannot_pass(self):
        odd = "  AudioPlaybackConfiguration piid:150 type:samsung.SecPlayer u/pid:1041/2210 state:started"
        after = f35(a15(players=P35_SYS + [p35(), odd]))
        self.assertIn("dropped: players 1 of the run 0 about a mute 0 unread 1", after)
        self.assert_cant35(self.check35(after=after), "unread player", "unread lines in players")

    def test_sdk35_unread_list_line_cannot_pass(self):
        for why, raw in (("banned", a15(banned=" 10123(com.example.private.healthapp)")), ("call/ring", a15(callring=" one")),
                         ("awaiting", a15(awaiting=" 1O3")), ("faded", a15(faded=["\t uid:10300 piid 7"])),
                         ("faded heading gone", a15().replace("  faded out players piids:\n", ""))):
            r = self.check35(after=f35(raw))
            self.assert_cant35(r, why, "unread lines in")
            self.assertNotIn("healthapp", self.printed(r))

    def test_sdk35_dropped_run_line_about_a_mute_cannot_pass(self):
        base = P35_SYS_STARTS + [start35()] + events35()
        for line in ("12-31 09:34:00:000 player piid:103 event:muted updated", "12-31 09:34:00:000 player piid:103 MUTED by SecAudio",
                     "12-31 09:34:00:000 sec: banned uid 10207 for policy", "12-31 09:34:00:000 FADE player 103 to 0"):
            after = f35(a15(activity=base + [line]))
            self.assertRegex(after, r"dropped: activity \d+ of the run \d+ about a mute 1 unread 0")
            self.assert_cant35(self.check35(after=after), line, "lines of the run about a mute, a ban or a fade, in activity")

    def test_sdk35_hardening_line_of_run_cannot_pass(self):
        after = f35(a15(hardening=[FOCUS_RUN]))
        self.assertIn("12-31 09:20:00:000 focus denied uid:10207 (run)", after)
        self.assert_cant35(self.check35(after=after), "new hardening line", "1 new hardening lines of the run's uid")

    # Review B1 of PR 6: AudioHardening lines of the run in a form the SDK 35 reader does not know.
    HARD35 = ("12-31 09:33:00:000 AudioHardening background playback muted for " + PKG + ", level: partial, reason: 6, usage: USAGE_MEDIA",
              "12-31 09:33:00:001 AudioHardening volume control for api 3 ignored for " + PKG + " (10207), level: partial usage: 0 exemption: 0",
              "AudioHardening background playback muted for " + PKG + ", level: partial")

    WAIT_HARD = "hardening lines of the run in a form the reader does not know"

    def test_sdk35_hardening_line_of_run_in_another_form_cannot_pass(self):
        # Dropped and counted with no text of it kept, its log time included; the count alone stops a Pass,
        # also when the line does not mention a mute (the second line: a volume change ignored).
        for line in self.HARD35:
            after = f35(a15(hardening=[line]))
            self.assertIn("dropped: hardening 1 of the run 1 about a mute ", after, line)
            self.assertEqual(after.split("\nEvents log: Hardening enforcement\n")[1].split("\n")[0], "", line)  # nothing kept
            for secret in (PKG, "AudioHardening", "background", "volume control", "(10207)", "09:33:00", "line in another form"):
                self.assertNotIn(secret, after, (line, secret))
            r = self.check35(after=after)
            self.assert_cant35(r, line, "dropped 1 " + self.WAIT_HARD)
            if "volume control" not in line:  # a mute word: also named among the dropped lines about a mute
                waits = tr.Sdk35Pair(F35_BEFORE, after, P35_PID).waits
                self.assertIn("the dump after the run dropped 1 lines of the run about a mute, a ban or a fade, in hardening", waits, line)
            report = self.trace(after)[2]
            self.assertIn("trace: dropped hardening 1 run 1 mute %d unread 0" % (0 if "volume control" in line else 1), report)

    def test_sdk35_hardening_line_of_run_in_another_form_in_both_dumps_cannot_pass(self):
        # No old-line exception for a form the reader does not know: the same line in the dump before the
        # install still stops a Pass (the first phone run shows it before the hour).
        for line in self.HARD35:
            before = tr.filter_dump(a15(players=[], activity=[], hardening=[line], time="9:30:58 AM"), P35_BEFORE_TIME, None)
            self.assertNotIn("09:33:00", before)
            self.assert_cant35(self.check35(after=f35(a15(hardening=[line])), before=before), line, self.WAIT_HARD)

    def test_sdk35_hardening_line_of_another_app_passes(self):
        line = "12-31 09:33:00:000 AudioHardening background playback muted for com.example.other (10300), level: partial, reason: 6, usage: USAGE_MEDIA"
        after = f35(a15(hardening=[line]))
        self.assertIn("dropped: hardening 1 of the run 0 about a mute 0 unread 0\n", after)
        self.assertNotIn("09:33:00", after)  # counted by section only, no log time
        self.assertEqual(self.rows(self.check35(after=after))["Hardening"], P)

    def test_sdk35_hardening_line_with_the_run_piid_by_chance_passes(self):
        # Review of 47b4238, finding 1: the hardening log names apps by package, uid and pid; a number equal to
        # the run's piid (103) there is another app's. A line naming the run's uid or pid still blocks.
        other = "12-31 09:33:00:000 AudioHardening volume control for api 103 ignored for com.example.other (10301), level: partial usage: 0 exemption: 0"
        after = f35(a15(hardening=[other]))
        self.assertIn("dropped: hardening 1 of the run 0 about a mute 0 unread 0\n", after)
        self.assertEqual(self.rows(self.check35(after=after))["Hardening"], P)
        for run_line in (other.replace("(10301)", "(10207)"), other.replace("(10301)", "(10301) pid 4302")):
            after = f35(a15(hardening=[run_line]))
            self.assertIn("dropped: hardening 1 of the run 1 about a mute 0 unread 0\n", after, run_line)
            self.assert_cant35(self.check35(after=after), run_line, "dropped 1 " + self.WAIT_HARD)
        # In the activity log the piid stays a number of the run.
        base = P35_SYS_STARTS + [start35()] + events35()
        self.assertRegex(f35(a15(activity=base + ["12-31 09:34:00:000 player 103 muted by policy"])), r"dropped: activity \d+ of the run \d+ about a mute 1 ")

    def test_sdk35_activity_line_muting_by_package_name_cannot_pass(self):
        base = P35_SYS_STARTS + [start35()] + events35()
        after = f35(a15(activity=base + ["12-31 09:34:00:000 muting playback of " + PKG + " for policy"]))
        self.assertRegex(after, r"dropped: activity \d+ of the run \d+ about a mute 1 unread 0")
        self.assertNotIn(PKG, after)
        self.assert_cant35(self.check35(after=after), "package name", "lines of the run about a mute, a ban or a fade, in activity")

    def test_sdk35_blank_line_inside_activity_cannot_pass(self):
        # Review M4 of PR 6: the activity section ends at a blank line; what follows must not be skipped.
        base = P35_SYS_STARTS + [start35()] + events35()
        after = f35(a15(activity=base + ["", "12-31 09:35:37:065 player piid:103 event:muted updated source:volumeShaper "]))
        self.assertRegex(after, r"dropped: activity \d+ of the run \d+ about a mute 0 unread 1")
        self.assert_cant35(self.check35(after=after), "blank line", "unread lines in activity")
        self.assertRegex(f35(), r"dropped: activity \d+ of the run \d+ about a mute 0 unread 0")

    def test_sdk35_identical_filtered_files_cannot_pass(self):
        # Review M8 of PR 6.
        self.assert_cant35(self.check35(after=f35(), before=f35()), "identical", "the two dumpsys audio files are identical")

    def test_sdk35_missing_call_ring_or_awaiting_list_cannot_pass(self):
        # Review M8 of PR 6: a list whose heading is gone is unread, as the faded list is.
        for why, heading in (("call/ring", "  muted player piids due to call/ring:"), ("awaiting", "  muted players (piids) awaiting device connection:")):
            raw = a15().replace(heading + "\n", "")
            self.assertNotIn(heading, raw)
            r = self.check35(after=f35(raw))
            self.assert_cant35(r, why, "unread lines in")

    def test_sdk35_without_hand_mute_evidence_cannot_pass(self):
        for seen in (None, "no"):
            self.assert_cant35(self.check35(hand_mute_seen=seen), seen, "--hand-mute-seen %s" % (seen or "missing"))

    def test_other_sdks_below_37_cannot_pass(self):
        recs = run(w1=T_W0 + 200, t_b=T_W0 + 215)
        for sdk in (36, 34, 29, 24, None):
            export = text([dict(x, sdk=sdk) if x.get("k") == "device" else x for x in recs if sdk is not None or x.get("k") != "device"])
            for dumps in (dict(dumpsys=None, dumpsys_before=None), dict(dumpsys=f35(), dumpsys_before=F35_BEFORE), dict(dumpsys=dump(OTHER_LINE), dumpsys_before=BEFORE)):
                r = self.check(export_text=export, sample_a=sample(T_A, pid=P35_PID), sample_b=sample(T_W0 + 215, pid=P35_PID), hand_mute_seen="yes",
                               heard_min20="yes", heard_min40="yes", **dumps)
                self.assertEqual(self.rows(r)["Hardening"], C, sdk)
                self.assertIn("no device record" if sdk is None else "not judged at SDK %d" % sdk, self.hardening(r))
                self.assertFalse([v for _, _, v in r.rows if "n/a" in v], sdk)

    def test_sdk35_early_unmuted_run_passes(self):
        after = f35(phone=P35_PHONE_LONG)
        self.assertIn("  portId: 15 piid: 103", a15())
        self.assertIn("\n12-31 09:26:44:103 BT profile", a15())
        self.assertIn("form: android15", F35_BEFORE)
        self.assertNotIn("AudioPlaybackConfiguration", F35_BEFORE)
        r = self.check35_long(after=after)
        self.expect(r, P)
        self.assertIn("SDK 35, form early, run player piid 103, 0 mute traces of the run", self.hardening(r))

    def test_sdk35_early_unmuted_run_passes_with_real_before_dump(self):
        self.assertIn("AudioPlaybackConfiguration piid:95 u/pid:10179/962", F35_BEFORE_REAL)
        self.assertEqual(self.rows(self.check35(before=F35_BEFORE_REAL))["Hardening"], P)

    def test_sdk35_old_hardening_line_of_run_passes(self):
        before = tr.filter_dump(a15(players=[], activity=[], hardening=[FOCUS_RUN], time="9:30:58 AM"), P35_BEFORE_TIME, None)
        self.assertEqual(self.rows(self.check35(after=f35(a15(hardening=[FOCUS_RUN])), before=before))["Hardening"], P)

    def test_sdk35_late_unmuted_run_passes(self):
        raw = a15(players=[x.replace("deviceId:0", "deviceIds:[0]") for x in P35_SYS] + [p35(late=True)], activity=P35_SYS_STARTS + [start35(late=True)] + events35(), late=True)
        after = f35(raw)
        self.assertIn("form: late", after)
        self.assertIn("form: late", F35_BEFORE_LATE)
        r = self.check35(after=after, before=F35_BEFORE_LATE)
        self.assertEqual(self.rows(r)["Hardening"], P, self.hardening(r))

    # SDK 37 keeps its rules

    def test_sdk37_does_not_read_the_sdk35_lists(self):
        after = dump(OTHER_LINE).replace("\n  banned uids:", "\n  muted player piids due to call/ring: 103\n\n  faded out players piids:\n\t uid:10231 piids:piid: 103 Volume shaper: x\n\n  banned uids:")
        self.assertIn("call/ring: 103", after)
        self.expect(self.check(dumpsys=after), P)
        self.expect(self.check(dumpsys=after, hand_mute_seen="no"), P)

    def test_sdk37_hardening_ignores_hand_mute_seen(self):
        for seen in (None, "no", "yes"):
            r = self.check(hand_mute_seen=seen)
            self.expect(r, P)
        self.assertEqual(self.hardening(self.check(hand_mute_seen="no")), self.hardening(self.check()))

    # The filter and the dump command (main dump with a stub adb)

    def dump_main(self, d, raws, pid=4302, out="dump.txt", **fake):  # 4302: P35_PID, the run's process in the qn-probe-35 dumps
        stub = FakeAdb(dumps=list(raws), **fake)
        real = tr.adb_run
        tr.adb_run = stub
        path = os.path.join(d, out)
        try:
            with contextlib.redirect_stdout(io.StringIO()) as o, contextlib.redirect_stderr(io.StringIO()) as e:
                code = tr.main(["dump", "--transport", "7", "--out", path] + (["--pid", str(pid)] if pid is not None else []))
        finally:
            tr.adb_run = real
        return code, path, o.getvalue() + e.getvalue(), stub.calls

    def test_an_unexpected_error_names_its_kind_only(self):
        # The tester's m8 on 6219b33, at the catch-all of main: an --out in a folder that does not exist.
        with tempfile.TemporaryDirectory() as d:
            gone = os.path.join(d, "no-such-folder")
            code, path, out, _ = self.dump_main(gone, [a15()])
            self.assertEqual((code, out), (3, "trial_read: dump stopped: FileNotFoundError\n"))
            stub = FakeAdb()
            real = tr.adb_run
            tr.adb_run = stub
            try:
                for argv, kind in ((["sample", "--transport", "7", "--out", os.path.join(gone, "s.json")], "sample"),
                                   (["pick", "--model", "Phone 9", "--sdk", "35", "--transport", "7", "--record", os.path.join(gone, "p.json")], "pick")):
                    with contextlib.redirect_stdout(io.StringIO()) as o, contextlib.redirect_stderr(io.StringIO()) as e:
                        code = tr.main(argv)
                    self.assertEqual((code, o.getvalue(), e.getvalue()), (3, "", "trial_read: %s stopped: FileNotFoundError\n" % kind), kind)
            finally:
                tr.adb_run = real
            self.assertFalse(os.path.exists(gone))

    def test_a_stop_names_no_value_and_no_path(self):
        # m8 at the two other reasons that catch an error of their own: the uptime of sample, the start file of pick --compare.
        h = self.NAMES[0]
        with tempfile.TemporaryDirectory() as d:
            missing = os.path.join(d, h, "pick-start.json")
            bad = os.path.join(d, "bad-start.json")
            with open(bad, "w") as f:
                f.write('{"last_update_time": "%s"' % h)
            cases = [(["sample", "--transport", "7", "--out", os.path.join(d, "s.json")], FakeAdb(uptimes=("%s 9000.00" % h,)),
                      "trial_read: sample stopped at status: the probe's status or the uptime cannot be read\n")]
            for start in (missing, bad):
                cases.append((["pick", "--model", "Phone 9", "--sdk", "35", "--compare", start], FakeAdb(),
                              "trial_read: pick stopped at compare: the start file cannot be read\n"))
            real = tr.adb_run
            try:
                for argv, stub, want in cases:
                    tr.adb_run = stub
                    with contextlib.redirect_stdout(io.StringIO()) as o, contextlib.redirect_stderr(io.StringIO()) as e:
                        code = tr.main(argv)
                    self.assertEqual((code, o.getvalue(), e.getvalue()), (3, "", want), argv[0])
            finally:
                tr.adb_run = real
            self.assertFalse(os.path.exists(os.path.join(d, "s.json")))

    def read_main(self, d, drop=(), extra=(), long=False, crash_after="", crash_before=""):
        """read through main on SDK 35 files, every answer yes unless dropped or overridden; returns the row results and the code."""
        files = {"e": EXPORT35_LONG if long else EXPORT35, "a": json.dumps(sample(T_A, pid=P35_PID)),
                 "b": json.dumps(sample(T_B if long else T_W0 + 215, pid=P35_PID)), "c": crash_before, "k": crash_after,
                 "x": F35_BEFORE, "y": f35(phone=P35_PHONE_LONG) if long else f35()}
        for name, body in files.items():
            with open(os.path.join(d, name), "w") as f:
                f.write(body)
        args = {"--export": "e", "--sample-a": "a", "--sample-b": "b", "--crash-before": "c", "--crash-after": "k",
                "--dumpsys-audio-before": "x", "--dumpsys-audio": "y"}
        argv = ["read"]
        for flag, name in args.items():
            if flag not in drop:
                argv += [flag, os.path.join(d, name)]
        answers = {"--heard-before": "yes", "--heard-after": "yes", "--heard-min20": "yes", "--heard-min40": "yes", "--hand-mute-seen": "yes"}
        answers.update(dict(extra))
        for flag, value in answers.items():
            if flag not in drop and value is not None:
                argv += [flag, value]
        with contextlib.redirect_stdout(io.StringIO()) as o, contextlib.redirect_stderr(io.StringIO()):
            code = tr.main(argv)
        rows = dict(re.match(r"(\w[\w ]*?):\s+(Pass|Fail|Can't check yet)", x).groups() for x in o.getvalue().splitlines() if re.match(r"\w[\w ]*?:\s+(Pass|Fail|Can't check yet)", x))
        return rows, code

    def test_every_rule_option_reaches_its_rule_through_main(self):
        # The tester's m14 at the command line, and the same kind for every option that reaches a rule.
        with tempfile.TemporaryDirectory() as d:
            rows, _ = self.read_main(d)
            self.assertEqual((rows["Hardening"], rows["Heard"]), (P, P))
            for flag in ("--hand-mute-seen", "--dumpsys-audio-before", "--dumpsys-audio"):
                self.assertEqual(self.read_main(d, drop=(flag,))[0]["Hardening"], C, flag)
            self.assertEqual(self.read_main(d, extra=(("--hand-mute-seen", "no"),))[0]["Hardening"], C)
            for flag in ("--heard-before", "--heard-after", "--heard-min20", "--heard-min40"):
                self.assertEqual(self.read_main(d, drop=(flag,))[0]["Heard"], C, flag)
                self.assertEqual(self.read_main(d, extra=((flag, "no"),))[0]["Heard"], F, flag)
            self.assertEqual(self.read_main(d, crash_after="FATAL EXCEPTION: main Process: %s\n" % PKG)[0]["Survival"], F)
            crash = "FATAL EXCEPTION: main Process: %s\n" % PKG
            self.assertEqual(self.read_main(d, crash_before=crash)[0]["Survival"], F)  # fewer crash lines after
            self.assertEqual(self.read_main(d, crash_before=crash, crash_after=crash)[0]["Survival"], P)
            rows, code = self.read_main(d, long=True)
            self.assertEqual((rows["Window"], rows["Hardening"], code), (P, P, 0))  # the whole SDK 35 hour passes through main
            self.assertEqual(self.read_main(d, long=True, drop=("--hand-mute-seen",)), (dict(rows, Hardening=C, RUN=C), 2))
            self.assertEqual(self.read_main(d, long=True, extra=(("--min-window", "7200"),))[0]["Window"], C)
            self.assertEqual(self.read_main(d, extra=(("--min-window", "180"),))[1], 3)  # a phone: refused

    def test_every_unreadable_value_stops_with_its_kind_only(self):
        # The tester's m8 at the uptime read of pick --record, and every other stop on a value that cannot be read.
        h = self.NAMES[0]
        cases = [
            (["pick", "--model", "Phone 9", "--sdk", "35", "--transport", "7", "--record", "R"], FakeAdb(uptimes=("abc 9000.00",)), "pick stopped at uptime: cannot be read"),
            (["pick", "--model", "Phone 9", "--sdk", "35", "--transport", "7", "--record", "R"], FakeAdb(uptimes=("inf 9000.00",)), "pick stopped at uptime: cannot be read"),
            (["pick", "--model", "Phone 9", "--sdk", "35", "--transport", "7", "--record", "R"], FakeAdb(uptimes=("",)), "pick stopped at uptime: cannot be read"),
            (["pick", "--model", "Phone 9", "--sdk", "35", "--transport", "7", "--record", "R"], FakeAdb(boot=h), "pick stopped at boot count: cannot be read"),
            (["pick", "--model", "Phone 9", "--sdk", "35", "--transport", "7", "--record", "R"], FakeAdb(package="Packages:\n  Package [%s]\n" % h), "pick stopped at package: probe missing"),
            (["pick", "--model", "Phone 9", "--sdk", "35"], FakeAdb(model=h), "pick stopped at model: model differs"),
            (["pick", "--model", "Phone 9", "--sdk", "35"], FakeAdb(sdk=h), "pick stopped at sdk: SDK differs"),
            (["pick", "--model", "Phone 9", "--sdk", "35"], FakeAdb(listing="List of devices attached\n%s unauthorized usb:1-1 transport_id:7\n" % h),
             "pick stopped at devices: unauthorised"),
            (["pick", "--model", "Phone 9", "--sdk", "35"], FakeAdb(listing="List of devices attached\n%s %s usb:1-1 transport_id:7\n" % (h, h)),
             "pick stopped at devices: no authorised USB phone"),
            (["pick", "--model", "Phone 9", "--sdk", "35"], FakeAdb(listing="List of devices attached\n%s device usb:1-1 transport_id:%s\n" % (h, h)),
             "pick stopped at devices: no authorised USB phone"),
            (["pick", "--model", "Phone 9", "--sdk", "35"], FakeAdb(listing="List of devices attached\n%s device usb:1\n%s device usb:2\n" % (h, h)),
             "pick stopped at devices: more than one device"),
        ]
        with tempfile.TemporaryDirectory() as d:
            real = tr.adb_run
            try:
                for argv, stub, want in cases:
                    argv = [os.path.join(d, "r.json") if x == "R" else x for x in argv]
                    tr.adb_run = stub
                    with contextlib.redirect_stdout(io.StringIO()) as o, contextlib.redirect_stderr(io.StringIO()) as e:
                        code = tr.main(argv)
                    self.assertEqual((code, o.getvalue(), e.getvalue()), (3, "", "trial_read: %s\n" % want), (argv, want))
                    self.assertFalse(os.path.exists(os.path.join(d, "r.json")))
                stub = FakeAdb()

                def bad_status(args):
                    if "content" in args:
                        return "Row: 0 state=playing, run_id=%s, pid=%s, elapsed_ns=12\n" % (RUN_A, h)
                    return stub(args)
                tr.adb_run = bad_status
                with contextlib.redirect_stdout(io.StringIO()) as o, contextlib.redirect_stderr(io.StringIO()) as e:
                    code = tr.main(["sample", "--transport", "7", "--out", os.path.join(d, "s.json")])
                self.assertEqual((code, o.getvalue(), e.getvalue()), (3, "", "trial_read: sample stopped at status: the probe's status or the uptime cannot be read\n"))
            finally:
                tr.adb_run = real
            # inspect, on a value the output cannot hold: the kind only
            paths = self.files(d, b=json.dumps(sample(T_B, state="playing\udce9")))
            with contextlib.redirect_stdout(io.StringIO()) as o, contextlib.redirect_stderr(io.StringIO()) as e:
                code = tr.main(["inspect"] + paths)
            self.assertEqual((code, o.getvalue(), e.getvalue()), (3, "", "trial_read: cannot read a value in the input files (UnicodeEncodeError); no result\n"))

    def test_ctrl_c_stops_with_exit_3_and_no_traceback(self):
        # Review M5 of PR 6: a traceback would print the reader's path.
        with tempfile.TemporaryDirectory() as d:
            code, path, out, _ = self.dump_main(d, [], fail="dumpsys audio", error=KeyboardInterrupt())
            self.assertFalse(os.path.exists(path))
        self.assertEqual(code, 3)
        self.assertEqual(out, "trial_read: stopped: interrupted\n")

    NAMES = ("com.example.private.healthapp", "ZaloChat", "Jane's AirPods", "00:11:22:33:44:55")

    def leaky(self):
        """A raw dump after the run with the four names planted on every kind of line."""
        h, z, a, m = self.NAMES
        players = [P35_SYS[0].replace("tags=", "tags=" + h), p35(piid=150, uid=10300, pid=7000, tags=z + " " + a), p35(tags=m)]
        activity = (P35_SYS_STARTS + [start35(), start35(piid=150, uid=10300, pid=7000, late=True, package=h), start35(piid=151, uid=10301, pid=7001).replace("tags=", "tags=" + z)]
                    + events35() + ["12-31 09:33:00:000 player piid:150 new AudioAttributes:AudioAttributes: usage=USAGE_MEDIA tags=%s %s" % (a, m)])
        hardening = ["12-31 09:20:00:000 Focus request DENIED for uid:10300 clientId:android.media.AudioManager@1%s req:1 procState:2" % h]
        return a15(players=players, activity=activity, hardening=hardening, banned=" 10123(%s)" % h, callring=" " + z, awaiting=" " + a,
                   faded=["\t uid:10300 piids:piid: 150 Volume shaper: %s" % m], outside=["Audio routes of %s: %s %s" % (h, a, m)]).replace(
                       "  mBluetoothName=null", "  mBluetoothName=%s %s" % (a, m))

    def test_dump_keeps_no_other_app_name(self):
        with tempfile.TemporaryDirectory() as d:
            code, path, out, _ = self.dump_main(d, [self.leaky()])
            self.assertEqual(code, 0, out)
            body = open(path).read()
            for name in self.NAMES + ("Zalo", "AirPods", "healthapp", "SoundPool", "AudioAttributes", "tags="):
                self.assertNotIn(name, body)
                self.assertNotIn(name, out)
            self.assertIn("AudioPlaybackConfiguration piid:150 u/pid:10300/7000\n", body)
            self.assertIn("12-31 09:31:03:853 new player piid:150 uid/pid:10300/7000\n", body)

    def test_dump_outputs_name_no_other_app(self):
        with tempfile.TemporaryDirectory() as d:
            code, path, out, _ = self.dump_main(d, [self.leaky()])
            self.assertEqual(code, 0, out)
            self.assertTrue(out.startswith("dump: form early; "), out)
            _, _, failed, _ = self.dump_main(d, [self.leaky()], out="failed.txt", fail="dumpsys audio",
                                             error=RuntimeError("%s %s: %s" % (self.NAMES[0], self.NAMES[2], SERIAL)))
            self.assertIn("dump stopped at dumpsys: adb failed", failed)
            paths = self.files(d, e=EXPORT35, a=json.dumps(sample(T_A, pid=P35_PID)), b=json.dumps(sample(T_W0 + 215, pid=P35_PID)), x=F35_BEFORE, y=open(path).read())
            with contextlib.redirect_stdout(io.StringIO()) as o, contextlib.redirect_stderr(io.StringIO()) as e:
                tr.main(["read"] + paths + ["--hand-mute-seen", "yes", "--heard-min20", "yes", "--heard-min40", "yes"])
                tr.main(["inspect"] + paths)
            printed = out + failed + o.getvalue() + e.getvalue()
            for name in self.NAMES + ("Zalo", "AirPods", "healthapp", SERIAL):
                self.assertNotIn(name, printed)
            self.assertIn("trace: form early", printed)

    def test_dump_rebuilds_kept_lines_from_their_parts(self):
        extra = p35(tags="FLAG_SECURE extra words mutedState:appOps").replace("(not", "")
        raw = a15(players=["(not logged)" + extra], activity=P35_SYS_STARTS + [start35(late=True, package="com.example.private.healthapp")] + events35())
        after = f35(raw)
        self.assertIn("\nAudioPlaybackConfiguration piid:103 u/pid:10207/4302 state:started mutedState:none\n", after)
        self.assertIn("\n12-31 09:31:03:853 new player piid:103 uid/pid:10207/4302\n", after)
        self.assertNotIn("FLAG_SECURE", after)
        self.assertNotIn("appOps", after)
        self.assertEqual(self.rows(self.check35(after=after))["Hardening"], P)

    def test_dump_keeps_every_sdk35_mute_trace(self):
        with tempfile.TemporaryDirectory() as d:
            for n, (name, raw) in enumerate(sorted(fail35().items())):
                code, path, out, _ = self.dump_main(d, [raw], out="d%d.txt" % n)
                self.assertEqual(code, 0, (name, out))
                r = self.check35(after=open(path).read())
                self.assertEqual(self.rows(r)["Hardening"], F, (name, self.hardening(r)))

    def test_dump_drops_and_counts_an_unknown_line(self):
        base = P35_SYS_STARTS + [start35()] + events35()
        after = f35(a15(activity=base + ["12-31 09:34:00:000 player piid:103 SecMute policy:ZaloChat"], hardening=["12-31 09:20:00:000 vendor focus hold for uid:10300 ZaloChat"]))
        self.assertNotIn("SecMute", after)
        self.assertNotIn("ZaloChat", after)
        self.assertIn("dropped: hardening 1 of the run 0 about a mute 0 unread 0\n", after)
        self.assertIn("dropped: activity 3 of the run 3 about a mute 1 unread 0\n", after)  # port map, format update and the unknown line

    def test_dump_run_numbers_skip_the_log_time(self):
        base = P35_SYS_STARTS + [start35()] + events35()
        after = f35(a15(activity=base + ["12-31 09:26:44:103 player piid:95 event:muted updated"]))
        self.assertIn("dropped: activity 3 of the run 2 about a mute 0 unread 0\n", after)
        self.assertEqual(self.rows(self.check35(after=after))["Hardening"], P)

    def test_dump_lines_outside_read_sections_never_block(self):
        outside = ["12-31 09:34:00:000 stream muted for uid 10207 pid 4302 piid 103", "  banned uid list of the vendor: 10207"]
        plain = f35()
        after = f35(a15(outside=outside))
        n = int(re.search(r"dropped: outside (\d+)", plain).group(1))
        self.assertIn("dropped: outside %d\n" % (n + 2), after)
        self.assertEqual(after.replace("dropped: outside %d" % (n + 2), "dropped: outside %d" % n), plain)
        self.assertEqual(self.rows(self.check35(after=after))["Hardening"], P)

    def test_dump_keeps_blank_lines_between_sections(self):
        after = f35(a15().replace("\n\n", "\n\n\n"))
        self.assertEqual(after, f35())
        body = after.split("\n")
        heads = [i for i, x in enumerate(body) if x in tr.SECTION_HEADING.values()]
        self.assertEqual(len(heads), 7)
        for i in heads:
            self.assertEqual(body[i - 1], "", i)
            self.assertNotEqual(body[i - 2], "", i)
        self.assertEqual(body[-2:], ["", ""])
        for s in tr.SECTIONS:
            self.assertIn("dropped: %s " % s, after)
        self.assertIn("dropped: players 0 of the run 0 about a mute 0 unread 0\n", after)

    def test_dump_replaces_bad_bytes(self):
        base = P35_SYS_STARTS + [start35()] + events35()
        raw = a15(activity=base + [muted35("stream\udcffVolume"), "12-31 09:34:01:000 player piid:103 event:pau\udcffsed"])
        data = raw.encode("utf-8", "surrogateescape")
        self.assertIn(b"\xff", data)
        real = tr.subprocess.run

        def fake_run(cmd, **kw):
            out = data if cmd[-2:] == ["dumpsys", "audio"] else b"2026-12-31 09:36:30\n"
            return subprocess.CompletedProcess(cmd, 0, out, None)

        tr.subprocess.run = fake_run
        try:
            with tempfile.TemporaryDirectory() as d:
                path = os.path.join(d, "d.txt")
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(tr.main(["dump", "--transport", "7", "--out", path, "--pid", str(P35_PID)]), 0)
                after = open(path).read()
        finally:
            tr.subprocess.run = real
        self.assertNotIn("\ufffd", after)
        self.assertIn("source:(unknown)", after)
        self.assertIn("dropped: activity 3 of the run 3 about a mute 0 unread 0\n", after)
        self.assertEqual(self.rows(self.check35(after=after))["Hardening"], F)

    def test_dump_writes_only_the_header_for_an_unknown_form(self):
        with tempfile.TemporaryDirectory() as d:
            code, path, out, _ = self.dump_main(d, [dump(OTHER_LINE)])
            self.assertEqual(code, 0)
            self.assertEqual(open(path).read(), "QN filtered dumpsys audio 1\nphone time: 2026-12-31 09:36:30\nform: unknown\n")
            self.assertIn("form unknown", out)

    def test_dump_names_the_headings_of_an_unknown_form(self):
        h, z = self.NAMES[0], self.NAMES[1]
        swapped = a15().split("\n")
        i, j = swapped.index("  players:"), swapped.index("Events log: Hardening enforcement")
        swapped[i], swapped[j] = swapped[j], swapped[i]
        near = (a15().replace("  players:\n", "  players (%s %s):\n" % (h, SERIAL))
                .replace("  banned uids:", "  banned uids: 10123(%s)\n\n  banned uids:" % z)
                .replace("Events log: playback activity as reported through PlayerBase\n", "Events log: playback activity reported %s\n" % SERIAL))
        timeout = a15() + "\n*** SERVICE 'audio' DUMP TIMEOUT (10000ms) EXPIRED %s ***\n## Hardening enforcement\n" % h
        cases = [
            (swapped, "headings found: hardening 1, players 1, banned 1, activity 1, end 1, order of the five wrong, faded 1, call/ring 1, awaiting 1, "
                      "Android 17 heading 0, DUMP TIMEOUT 0"),
            (near, "headings found: hardening 1, players 0, banned 2, activity 0, end 1, faded 1, call/ring 1, awaiting 1, Android 17 heading 0, DUMP TIMEOUT 0"),
            (timeout, "headings found: hardening 1, players 1, banned 1, activity 1, end 1, order of the five right, faded 1, call/ring 1, awaiting 1, "
                      "Android 17 heading 1, DUMP TIMEOUT 1"),
            ("", "headings found: hardening 0, players 0, banned 0, activity 0, end 0, faded 0, call/ring 0, awaiting 0, Android 17 heading 0, DUMP TIMEOUT 0"),
        ]
        for raw, want in cases:
            raw = "\n".join(raw) if isinstance(raw, list) else raw
            with tempfile.TemporaryDirectory() as d:
                code, path, out, _ = self.dump_main(d, [raw])
                self.assertEqual(code, 0)
                self.assertEqual(open(path).read(), "QN filtered dumpsys audio 1\nphone time: 2026-12-31 09:36:30\nform: unknown\n")
                self.assertEqual(out, "dump: form unknown: no Android 15 form, only the header is written; " + want + "\n")
                for planted in (h, z, SERIAL, "reported", "EXPIRED", "10000ms", "10123"):
                    self.assertNotIn(planted, out)

    def test_dump_writes_only_the_filtered_file(self):
        with tempfile.TemporaryDirectory() as d:
            code, path, out, calls = self.dump_main(d, [a15()])
            self.assertEqual(code, 0)
            self.assertEqual(os.listdir(d), ["dump.txt"])
            self.assertEqual(open(path).read(), f35())
            self.assertEqual(calls, [["-t", "7", "shell", "date '+%Y-%m-%d %H:%M:%S'"], ["-t", "7", "shell", "dumpsys", "audio"]])

    def test_dump_refuses_an_existing_out(self):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "dump.txt"), "w") as f:
                f.write("older\n")
            code, path, out, calls = self.dump_main(d, [a15()])
            self.assertEqual((code, calls), (3, []))
            self.assertEqual(open(path).read(), "older\n")
            self.assertEqual(out, "trial_read: dump refused: the output file already exists; give a new file\n")  # no path

    def test_dump_leaves_no_file_when_adb_fails(self):
        with tempfile.TemporaryDirectory() as d:
            for where, step in (("date", "date"), ("dumpsys audio", "dumpsys")):
                code, path, out, calls = self.dump_main(d, [a15()], fail=where)
                self.assertEqual(code, 3)
                self.assertIn("dump stopped at %s: adb failed" % step, out)
                self.assertEqual(os.listdir(d), [])
                self.assertNotIn(["devices", "-l"], calls)

    # Reaching the phone by its transport id (pick, sample, dump)

    def tool(self, argv, stub, clock=(10**12,)):
        """Run main with adb_run and the Mac's clock replaced; returns the exit code and stdout, stderr."""
        ticks = list(clock)
        real_adb, real_clock = tr.adb_run, tr.mac_ns
        tr.adb_run = stub
        tr.mac_ns = lambda: ticks.pop(0) if len(ticks) > 1 else ticks[0]
        try:
            with contextlib.redirect_stdout(io.StringIO()) as o, contextlib.redirect_stderr(io.StringIO()) as e:
                code = tr.main(argv)
        finally:
            tr.adb_run, tr.mac_ns = real_adb, real_clock
        return code, o.getvalue(), e.getvalue()

    PICK = ["pick", "--model", "Phone 9", "--sdk", "35"]

    def test_pick_needs_exactly_one_authorised_usb_phone(self):
        phone = LISTING.split("\n")[1]
        wifi = "adb-%s-abc._adb-tls-connect._tcp device product:p3s model:Phone_9 device:p3s transport_id:9" % SERIAL
        cases = {
            "no entry": "List of devices attached\n\n",
            "phone and emulator": "List of devices attached\n%s\n%s\n" % (phone, EMULATOR_ENTRY),
            "phone and Wi-Fi": "List of devices attached\n%s\n%s\n" % (phone, wifi),
            "two phones": "List of devices attached\n%s\n%s\n" % (phone, phone.replace("transport_id:7", "transport_id:8").replace(SERIAL, "R5CT90ZZZZZ")),
            "unauthorised": "List of devices attached\n%s unauthorized usb:1-1 transport_id:7\n" % SERIAL,
            "offline": "List of devices attached\n%s offline usb:1-1 transport_id:7\n" % SERIAL,
            "no transport id": "List of devices attached\n%s device usb:1-1 product:p3s model:Phone_9\n" % SERIAL,
            "only an emulator": "List of devices attached\n%s\n" % EMULATOR_ENTRY,
            "only Wi-Fi": "List of devices attached\n%s\n" % wifi,
        }
        for why, listing in cases.items():
            stub = FakeAdb(listing=listing)
            code, out, err = self.tool(self.PICK, stub)
            self.assertEqual((code, out), (3, ""), why)
            self.assertEqual(stub.calls, [["devices", "-l"]], why)
            self.assertNotIn(SERIAL, err)
        stub = FakeAdb()
        self.assertEqual(self.tool(self.PICK, stub)[:2], (0, "7\n"))
        self.assertEqual(stub.calls, [["devices", "-l"], ["-t", "7", "shell", "getprop", "ro.product.model"], ["-t", "7", "shell", "getprop", "ro.build.version.sdk"]])

    def test_pick_checks_model_and_sdk(self):
        for why, stub, reason in (("model", FakeAdb(model="Phone 8"), "model differs"), ("sdk", FakeAdb(sdk="36"), "SDK differs")):
            code, out, err = self.tool(self.PICK, stub)
            self.assertEqual((code, out), (3, ""), why)
            self.assertIn(reason, err)
            self.assertNotIn("Phone 8", err)

    def record_then_compare(self, later, clock=(10**12, 10**12 + 2 * 10**7, 10**12 + 100 * 10**9, 10**12 + 100 * 10**9 + 2 * 10**7)):
        with tempfile.TemporaryDirectory() as d:
            start = os.path.join(d, "pick-start.json")
            stub = FakeAdb(uptimes=("5000.00 9000.00",))
            code, out, _ = self.tool(self.PICK + ["--transport", "7", "--record", start], stub, clock=clock[:2])
            self.assertEqual((code, out), (0, "7\n"))
            body = open(start).read()
            self.assertEqual(json.loads(body), {"last_update_time": "2026-12-31 09:30:30", "boot_count": 12, "uptime_s": 5000.0, "mac_ns": 10**12 + 10**7})
            for secret in (SERIAL, "Phone 9", "Phone_9", "p3s"):
                self.assertNotIn(secret, body)
            self.assertNotIn(["devices", "-l"], stub.calls)
            stub = later()
            return self.tool(self.PICK + ["--compare", start], stub, clock=clock[2:]) + (stub,)

    def test_pick_compare_same_install_and_no_restart_passes(self):
        listing = LISTING.replace("transport_id:7", "transport_id:12")
        code, out, err, stub = self.record_then_compare(lambda: FakeAdb(listing=listing, uptimes=("5100.00 9100.00",)))
        self.assertEqual((code, out, err), (0, "12\n", ""))
        self.assertTrue(all(c == ["devices", "-l"] or c[:2] == ["-t", "12"] for c in stub.calls))
        code, out, _, _ = self.record_then_compare(lambda: FakeAdb(listing=listing, uptimes=("5104.50 9100.00",)))
        self.assertEqual((code, out), (0, "12\n"))

    def assert_compare_stops(self, later, reason):
        code, out, err, _ = self.record_then_compare(later)
        self.assertEqual((code, out), (3, ""), reason)
        self.assertIn(reason, err)

    def test_pick_compare_refuses_another_install(self):
        self.assert_compare_stops(lambda: FakeAdb(uptimes=("5100.00 1.00",), package=PACKAGE_INFO.replace("09:30:30\n    first", "09:41:07\n    first")), "another install")

    def test_pick_compare_refuses_a_missing_probe(self):
        self.assert_compare_stops(lambda: FakeAdb(uptimes=("5100.00 1.00",), package="Unable to find package: %s\n" % PKG), "probe missing")

    def test_pick_compare_refuses_another_boot_count(self):
        self.assert_compare_stops(lambda: FakeAdb(uptimes=("5100.00 1.00",), boot="13"), "another boot count")

    def test_pick_compare_refuses_an_uptime_that_did_not_grow(self):
        for uptime in ("95.00 1.00", "5050.00 1.00", "5094.90 1.00", "5105.10 1.00"):
            self.assert_compare_stops(lambda: FakeAdb(uptimes=(uptime,)), "the uptime did not grow with the Mac's time")

    def test_adb_calls_use_transport_id_only(self):
        with tempfile.TemporaryDirectory() as d:
            stubs = [FakeAdb(), FakeAdb(), FakeAdb(dumps=[a15()])]
            self.assertEqual(self.tool(self.PICK, stubs[0])[0], 0)
            self.assertEqual(self.tool(["sample", "--transport", "7", "--out", os.path.join(d, "a.json")], stubs[1])[0], 0)
            self.assertEqual(self.tool(["dump", "--transport", "7", "--out", os.path.join(d, "x.txt"), "--pid", "4302"], stubs[2])[0], 0)
            start = os.path.join(d, "s.json")
            stubs.append(FakeAdb())
            self.assertEqual(self.tool(self.PICK + ["--transport", "7", "--record", start], stubs[-1])[0], 0)
            stubs.append(FakeAdb())
            self.assertEqual(self.tool(self.PICK + ["--compare", start], stubs[-1])[0], 0)
        calls = [c for s in stubs for c in s.calls]
        self.assertTrue(calls)
        for c in calls:
            self.assertTrue(c == ["devices", "-l"] or (c[0] == "-t" and c[1].isdigit()), c)
            self.assertNotIn("-d", c)
            self.assertNotIn("-s", c)
        source = pathlib.Path(tr.__file__).read_text()
        for word in ('"-d"', "'-d'", '"-s"', "'-s'", "adb -d", "adb -s"):
            self.assertNotIn(word, source)

    def test_lost_connection_stops_without_looking_for_a_device(self):
        with tempfile.TemporaryDirectory() as d:
            for argv, where, step in ((["sample", "--transport", "7"], "cat /proc/uptime", "uptime"), (["sample", "--transport", "7"], "content query", "status"),
                                      (["dump", "--transport", "7", "--pid", "4302"], "date", "date"), (["dump", "--transport", "7", "--pid", "4302"], "dumpsys audio", "dumpsys")):
                for error in (None, subprocess.TimeoutExpired(["adb", "-s", SERIAL], 120), OSError("adb: %s" % SERIAL)):
                    stub = FakeAdb(dumps=[a15()], fail=where, error=error)
                    out = os.path.join(d, "out.txt")
                    code, printed, err = self.tool(argv + ["--out", out], stub)
                    self.assertEqual(code, 3)
                    self.assertEqual(printed, "")
                    self.assertEqual(err, "trial_read: %s stopped at %s: adb failed\n" % (argv[0], step))
                    self.assertNotIn(["devices", "-l"], stub.calls)
                    self.assertFalse(os.path.lexists(out))

    def test_serial_is_never_printed_or_written(self):
        printed = []
        with tempfile.TemporaryDirectory() as d:
            planted = "List of devices attached\n%s\n%s device usb:2-1 transport_id:8\n" % (LISTING.split("\n")[1], SERIAL)
            for argv, stub in ((self.PICK, FakeAdb(listing=planted)), (self.PICK, FakeAdb(fail="getprop")),
                               (self.PICK, FakeAdb(fail="getprop", error=RuntimeError("device %s offline" % SERIAL))),
                               (["sample", "--transport", "7", "--out", os.path.join(d, "a.json")], FakeAdb(fail="content", error=ValueError(SERIAL))),
                               (["sample", "--transport", "7", "--out", os.path.join(d, "a2.json")], FakeAdb()),
                               (["dump", "--transport", "7", "--out", os.path.join(d, "x.txt"), "--pid", "4302"], FakeAdb(dumps=[a15()])),
                               (["dump", "--transport", "7", "--out", os.path.join(d, "y.txt")], FakeAdb(fail="dumpsys", error=tr.Stop(SERIAL)))):
                printed.extend(self.tool(argv, stub)[1:])
            real = tr.subprocess.run

            def failing(cmd, **kw):
                return subprocess.CompletedProcess(cmd, 1, ("error: device '%s' not found" % SERIAL).encode(), None)

            tr.subprocess.run = failing
            try:
                with contextlib.redirect_stdout(io.StringIO()) as o, contextlib.redirect_stderr(io.StringIO()) as e:
                    self.assertEqual(tr.main(self.PICK), 3)
                printed += [o.getvalue(), e.getvalue()]
            finally:
                tr.subprocess.run = real
            paths = self.files(d, e=EXPORT35, a=open(os.path.join(d, "a2.json")).read(), b=json.dumps(sample(T_W0 + 215, pid=P35_PID)), x=F35_BEFORE, y=open(os.path.join(d, "x.txt")).read())
            with contextlib.redirect_stdout(io.StringIO()) as o, contextlib.redirect_stderr(io.StringIO()) as e:
                tr.main(["read"] + paths)
                tr.main(["inspect"] + paths)
            printed += [o.getvalue(), e.getvalue()]
            files = "".join(open(os.path.join(d, n), errors="replace").read() for n in os.listdir(d))
        self.assertIn("devices: more than one device", "".join(printed))
        self.assertNotIn(SERIAL, "".join(printed))
        self.assertNotIn(SERIAL, files)

    # Heard during the hour

    def heard(self, sdk, **over):
        export = EXPORT35 if sdk == 35 else text(run(w1=T_W0 + 200, t_b=T_W0 + 215))
        args = dict(export_text=export, sample_a=sample(T_A, pid=P35_PID), sample_b=sample(T_W0 + 215, pid=P35_PID), dumpsys=f35(), dumpsys_before=F35_BEFORE,
                    hand_mute_seen="yes", heard_min20="yes", heard_min40="yes")
        args.update(over)
        return self.rows(self.check(**args))["Heard"]

    def test_heard_no_during_the_hour_fails_at_every_sdk(self):
        for sdk in (35, 37):
            for state in ("playing", "stopped"):
                for key in ("heard_min20", "heard_min40"):
                    over = {key: "no", "sample_a": sample(T_A, pid=P35_PID, state=state), "sample_b": sample(T_W0 + 215, pid=P35_PID, state=state)}
                    self.assertEqual(self.heard(sdk, **over), F, (sdk, state, key))
            # The old rule keeps its condition on the status.
            self.assertEqual(self.heard(sdk, heard_after="no", sample_b=sample(T_W0 + 215, pid=P35_PID, state="stopped")), C, sdk)

    def test_heard_missing_during_the_hour_below_37_cannot_pass(self):
        for key in ("heard_min20", "heard_min40"):
            self.assertEqual(self.heard(35, **{key: None}), C, key)
        self.assertEqual(self.heard(35), P)

    def test_heard_missing_during_the_hour_at_37_changes_nothing(self):
        r = self.check(heard_min20=None, heard_min40=None)
        self.expect(r, P)
        self.assertEqual([v for n, _, v in r.rows if n == "Heard"], ["before yes, after yes"])
        self.assertEqual(self.heard(37, heard_min20=None, heard_min40=None), P)

    def test_heard_during_bad_value_is_a_usage_error(self):
        with tempfile.TemporaryDirectory() as d:
            paths = self.files(d)
            for flag in ("--heard-min20", "--heard-min40", "--hand-mute-seen"):
                for value in ("maybe", "Yes", ""):
                    with contextlib.redirect_stdout(io.StringIO()) as o, contextlib.redirect_stderr(io.StringIO()):
                        with self.assertRaises(SystemExit) as e:
                            tr.main(["read"] + paths + [flag, value])
                    self.assertEqual(e.exception.code, 3)
                    self.assertNotIn("RUN:", o.getvalue())

    # The reviewer's leftovers

    def test_no_track_record_before_w0_cannot_pass(self):
        r = self.check(export_text=text(drop(GOOD, {"track"}, 0, T_W0)))
        self.expect(r, C, Hardening=C)
        self.assertIn("no track record before W0", self.hardening(r))
        r = self.check35(export_text=text(drop(run(sdk=35, w1=T_W0 + 200, t_b=T_W0 + 215), {"track"}, 0, T_W0)))
        self.assert_cant35(r, "SDK 35", "no track record before W0")

    def test_second_banned_uids_heading_cannot_pass(self):
        r = self.check(dumpsys=dump(OTHER_LINE).replace("### Playback activity", "  banned uids:\n\n### Playback activity"))
        self.expect(r, C, Hardening=C)
        raw = a15().replace("  current portId to piid map:", "  banned uids:\n\n  current portId to piid map:")
        self.assert_cant35(self.check35(after=f35(raw)), "raw Android 15", "form unknown")
        twice = f35().replace("\nmuted players (piids) awaiting", "\nbanned uids:\n\nmuted players (piids) awaiting")
        self.assert_cant35(self.check35(after=twice), "filtered", "there twice")

    def test_headings_in_wrong_order_cannot_pass(self):
        raw = dump(OTHER_LINE).replace("## Hardening enforcement", "## X").replace("# Native state caching", "## Hardening enforcement").replace("## X", "# Native state caching")
        self.expect(self.check(dumpsys=raw), C, Hardening=C)
        body = f35()
        players = body[body.index("players:\n"):body.index("faded out players piids:\n")]
        banned = body[body.index("banned uids:\n"):body.index("muted players (piids) awaiting")]
        swapped = body.replace(players, "@P@").replace(banned, players).replace("@P@", banned)
        self.assertLess(swapped.index("banned uids:\n"), swapped.index("players:\n"))
        self.assert_cant35(self.check35(after=swapped), "filtered", "not in their order")

    def test_events_dropped_not_a_number_leaves_window_unproven(self):
        for value in ("missing", None, True, "5", 1.5):
            for which in ("sample_a", "sample_b"):
                s = sample(T_A if which == "sample_a" else T_B)
                if value == "missing":
                    del s["status"]["events_dropped"]
                else:
                    s["status"]["events_dropped"] = value
                r = self.check(**{which: s})
                self.assertEqual(self.rows(r)["Window"], C, (value, which))
                self.assertIn("no whole number of dropped records", [v for n, _, v in r.rows if n == "Window"][0])

    # The trace report of the first phone run (inspect on filtered dumps)

    def trace(self, after, before=None):
        lines, code = tr.inspect(export_text=EXPORT35, sample_a=sample(T_A, pid=P35_PID), sample_b=sample(T_W0 + 215, pid=P35_PID), crash_before="", crash_after="",
                                 dumpsys_before=F35_BEFORE if before is None else before, dumpsys=after)
        return lines, code, [x for x in lines if x.startswith("trace: ")]

    def test_trace_report_of_an_unmuted_run(self):
        lines, code, report = self.trace(f35())
        self.assertEqual(code, 0, lines)
        for want in ("trace: dump before readable", "trace: dump after readable", "trace: form early", "trace: heading hardening found", "trace: heading players found",
                     "trace: heading banned found", "trace: heading activity found", "trace: heading end found", "trace: run player piid 103 state started muted none",
                     "trace: run mute event none", "trace: run in banned no", "trace: run in call/ring no", "trace: run in faded out no", "trace: run in awaiting no",
                     "trace: run hardening lines 0", "trace: dropped players 0 run 0 mute 0 unread 0", "trace: dropped activity 2 run 2 mute 0 unread 0",
                     "trace: run mute seen no", "trace: run player start found, dump 326 s after it", "trace: run hardening lines new 0"):
            self.assertIn(want, report)
        self.assertEqual(len([x for x in report if x.startswith("trace: dropped ")]), 8)
        self.assertEqual(self.trace(f35(), before=F35_BEFORE)[2][:3], ["trace: dump before readable", "trace: dump after readable", "trace: form early"])
        self.assertIn("trace: form android15", self.trace(F35_BEFORE, before=F35_BEFORE_REAL)[2])

    def test_trace_report_of_a_hand_mute(self):
        base = P35_SYS_STARTS + [start35()] + events35()
        d2 = a15(players=P35_SYS + [p35(muted="streamVolume")], activity=base + [muted35("streamVolume")], time="9:35:48 AM")
        _, code, report = self.trace(f35(d2, phone="2026-12-31 09:35:47"))
        self.assertEqual(code, 0)
        for want in ("trace: run player piid 103 state started muted streamVolume", "trace: run mute event source streamVolume 1", "trace: run mute seen yes"):
            self.assertIn(want, report)
        back = a15(activity=base + [muted35("streamVolume"), muted35("none", "12-31 09:35:48:331")])
        report = self.trace(f35(back))[2]
        for want in ("trace: run player piid 103 state started muted none", "trace: run mute event source none 1", "trace: run mute event source streamVolume 1",
                     "trace: run mute seen yes"):
            self.assertIn(want, report)
        report = self.trace(f35(fail35()["banned uid"]))[2]
        self.assertIn("trace: run in banned yes", report)
        report = self.trace(f35(a15(hardening=[FOCUS_RUN])))[2]
        self.assertIn("trace: run hardening lines 1", report)
        self.assertIn("trace: run hardening lines new 1", report)  # the tester's m26c
        before = tr.filter_dump(a15(players=[], activity=[], hardening=[FOCUS_RUN], time="9:30:58 AM"), P35_BEFORE_TIME, None)
        report = self.trace(f35(a15(hardening=[FOCUS_RUN])), before)[2]
        self.assertIn("trace: run hardening lines 1", report)
        self.assertIn("trace: run hardening lines new 0", report)  # the same line in the dump before the install
        report = self.trace(f35(a15(hardening=[FOCUS_RUN.replace("uid:10207", "uid:10300")])))[2]
        self.assertIn("trace: run hardening lines 0", report)  # another uid's refused request is not the run's
        self.assertIn("trace: form unknown", self.trace(f35(dump()))[2])

    def test_trace_report_prints_every_dropped_count_both_ways(self):
        # The tester's pre-push point 2: each count of each `trace: dropped` line at 0 and above 0, with values
        # that differ by section and by count, so that no count can be fixed to a constant or taken from another.
        base = f35()
        for zero in (True, False):
            after = base
            want = []
            for i, s in enumerate(tr.SECTIONS):
                n, k, m, u = (0, 0, 0, 0) if zero else (4 * i + 4, 4 * i + 3, 4 * i + 2, 4 * i + 1)
                after = re.sub(r"(?m)^dropped: %s .*$" % s, "dropped: %s %d of the run %d about a mute %d unread %d" % (s, n, k, m, u), after)
                want.append("trace: dropped %s %d run %d mute %d unread %d" % (s, n, k, m, u))
            report = self.trace(after)[2]
            self.assertEqual([x for x in report if x.startswith("trace: dropped ") and "outside" not in x], want, zero)

    def test_trace_report_prints_every_gate_value_both_ways(self):
        # The other values of the trace report that the gate of 3.1b reads, each with its zero or no and its yes or count.
        report = self.trace(f35())[2]
        for want in ("trace: dump before readable", "trace: dump after readable", "trace: run mute event none", "trace: run mute seen no",
                     "trace: run hardening lines 0", "trace: run hardening lines new 0", "trace: run player start found, dump 326 s after it"):
            self.assertIn(want, report)
        report = self.trace(self.bad_filtered()[1], self.bad_filtered()[1])[2]
        self.assertIn("trace: dump before cannot read", report)
        self.assertIn("trace: dump after cannot read", report)
        muted = a15(activity=P35_SYS_STARTS + [start35()] + events35() + [muted35("streamVolume"), muted35("streamVolume", "12-31 09:35:40:000")])
        report = self.trace(f35(muted))[2]
        self.assertIn("trace: run mute event source streamVolume 2", report)
        self.assertIn("trace: run mute seen yes", report)
        self.assertNotIn("trace: run mute event none", report)

    def test_trace_report_of_the_run_player_start(self):
        # Review B2 of PR 6: the start line is what the dump time is measured from; a form the reader does not know loses it.
        report = self.trace(f35(phone="2026-12-31 09:31:00"))[2]
        self.assertIn("trace: run player start found, dump -4 s after it", report)
        odd = start35().replace("uid/pid:10207/4302 ", "uid/pid:10207/4302 vol:1.0 ")
        after = f35(a15(activity=P35_SYS_STARTS + [odd] + events35()))
        report = self.trace(after)[2]
        self.assertIn("trace: run player start not found", report)
        self.assertFalse(any(x.startswith("trace: run player start found") for x in report))
        self.assert_cant35(self.check35(after=after), "extra field", "no longer holds the start of player 103")
        self.assertIn("trace: run player start found, dump time not read", self.trace(f35(phone=""))[2])

    def test_trace_report_quotes_nothing_and_judges_nothing(self):
        for after in (f35(), f35(self.leaky()), f35(fail35()["mutedState streamVolume"])):
            lines, _, report = self.trace(after)
            joined = "\n".join(lines)
            self.assertNotIn("RUN", joined)
            for name in ROWS:
                self.assertFalse(any(x.startswith(name + ":") for x in lines), name)
            for secret in (RUN_A, PHONE[0], PHONE[1], SERIAL, "healthapp", "Zalo", "AirPods", "AudioPlaybackConfiguration", "uid/pid"):
                self.assertNotIn(secret, joined)
            self.assertTrue(report)
            for x in report:
                self.assertRegex(x, r"^trace: [a-z0-9/ ()A-Z,-]+$")

    def bad_filtered(self):
        """Filtered files the reader cannot read, each with a private name on the line it stops at."""
        h, z, a, m = self.NAMES
        good = f35()
        run_player = next(x for x in good.split("\n") if x.startswith("AudioPlaybackConfiguration piid:103 "))
        outside = next(x for x in good.split("\n") if x.startswith("dropped: outside "))
        callring = next(x for x in good.split("\n") if x.startswith("dropped: callring "))
        out = [good.replace(run_player, run_player + " " + h),
               good.replace("dropped: players ", "dropped: players %s " % z),
               good.replace("phone time: " + P35_PHONE, "phone time: %s %s" % (a, m)),
               good.replace("\nbanned uids:\n", "\nbanned uids:\n10123(%s)\n" % h),
               good.replace("\nfaded out players piids:\n", "\n%s\n" % h),  # a private line in place of a heading
               good.replace("\nform: early\n", "\nform: %s\n" % z),
               good.replace(callring + "\n", z + "\n"),  # the dropped block lacks a section where a private line is
               good.replace(outside + "\n\n", "%s\n%s\n\n" % (outside, a)),  # a private line where a blank one should be
               good.replace("phone time: " + P35_PHONE + "\n", m + "\n")]  # a private line in place of the phone time line
        for x in out:
            self.assertNotEqual(x, good)
        return out

    def test_sdk35_reason_quotes_no_line_of_a_filtered_file(self):
        for bad in self.bad_filtered():
            for args in (dict(after=bad), dict(before=bad.replace("4302", "4999").replace("piid:103", "piid:99"))):
                r = self.check35(**args)
                self.assertEqual(self.rows(r)["Hardening"], C, (args.keys(), self.hardening(r)))
                self.assertRegex(self.hardening(r), r"line \d+ of the filtered file")
                printed = self.printed(r)
                for secret in self.NAMES + ("10123",):
                    self.assertNotIn(secret, printed)
            lines, code, _ = self.trace(bad)
            self.assertEqual(code, 2)
            for secret in self.NAMES + ("10123",):
                self.assertNotIn(secret, "\n".join(lines))

    def test_reason_quotes_no_line_of_a_file_that_is_not_filtered(self):
        h = self.NAMES[0]
        for after in (f35().replace(tr.FILTERED_MAGIC, h, 1), h + "\n" + h):
            r = self.check35(after=after)
            self.assert_cant35(r, "not filtered", "not a filtered file")
            self.assertNotIn(h, self.printed(r))
            lines, code, _ = self.trace(after)
            self.assertEqual(code, 2)
            self.assertNotIn(h, "\n".join(lines))

    def test_trace_report_of_an_unreadable_dump(self):
        unknown = tr.filter_dump(dump(), P35_PHONE, P35_PID)
        for after, before, side in ((unknown, None, "after"), (self.bad_filtered()[0], None, "after"), (f35(), self.bad_filtered()[1], "before")):
            lines, code, report = self.trace(after, before)
            self.assertEqual(code, 2, (side, report))
            self.assertIn("trace: dump %s cannot read" % side, report)
            self.assertIn("trace: dump %s readable" % ("before" if side == "after" else "after"), report)
        self.assertIn("trace: headings not read", self.trace(unknown)[2])
        self.assertIn("trace: run mute seen no", self.trace(f35(), self.bad_filtered()[1])[2])
        self.assertEqual(self.trace(f35())[1], 0)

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


    # ------------------------------------------------------------ the trial guide (probe/trial/trial.md)

    def test_trial_md_has_no_adb_d(self):
        self.assertIsNone(re.search(r"(?<![\w-])adb\s+-d(?![\w-])", guide()))
        self.assertIsNotNone(re.search(r"(?<![\w-])adb\s+-d(?![\w-])", guide() + "\n`adb -d shell getprop`\n"))

    def test_trial_md_qn_adb_uses_transport_id(self):
        sec3 = guide_part("3")
        self.assertEqual(bare_adb(sec3), [])
        defs = [x for x in code_lines(sec3) if x.startswith("qn_adb()")]
        self.assertEqual(len(defs), 1)
        self.assertIn('[ -n "$QN_T" ]', defs[0])
        self.assertIn('adb -t "$QN_T" "$@"', defs[0])
        sets = [x for x in code_lines(guide()) if "QN_T=" in x and not x.startswith("qn_adb()")]
        self.assertTrue(sets)
        for x in sets:
            self.assertTrue(x.startswith('QN_T=$(python3 -I "$READER" pick '), x)
        self.assertNotIn("adb -e", sec3)
        for bad in ("adb shell settings put global airplane_mode_on 1", "adb -s R5CT90ABCDE shell getprop", "adb install probe.apk", "adb -e shell date"):
            self.assertTrue(bare_adb(sec3 + "\n```\n%s\n```\n" % bad), bad)
            self.assertTrue(bare_adb(sec3 + "\nRun `%s` first.\n" % bad), bad)

    def test_trial_md_phone_commands_are_allowed(self):
        sec3 = guide_part("3")
        cmds = qn_adb_commands(sec3)
        self.assertGreater(len(cmds), 30)
        self.assertEqual([c for c in cmds if not allowed_phone_command(c)], [])
        for c in ("install x.apk", "uninstall p", "logcat -d -b crash", "logcat -g", "shell getprop ro.build.version.sdk", "shell settings get global zen_mode",
                  "shell date '+%s'", "shell cat /proc/uptime", "shell dumpsys package p", "shell dumpsys activity services p", "shell dumpsys meminfo p",
                  "shell dumpsys battery", "shell dumpsys power", "shell dumpsys deviceidle whitelist", "shell am start -W -n $ACT",
                  "shell am broadcast -n $RCV -a quietnook.probe.action.PLAY", "shell am broadcast -n $RCV -a quietnook.probe.action.STOP",
                  "shell am get-standby-bucket p", "shell cmd media_session volume --stream 3 --get", "shell cmd appops get p RUN_ANY_IN_BACKGROUND",
                  "shell content query --uri u", "shell content read --uri u"):
            self.assertTrue(allowed_phone_command(c), c)
        for c in ("shell settings put global airplane_mode_on 1", "logcat -c", "logcat -d -c", "logcat -b crash -G 1M", "shell date -s 20261231",
                  "shell date '+%s' -s 1", "shell date", "shell dumpsys battery set level 5", "shell dumpsys battery unplug",
                  "shell dumpsys deviceidle whitelist +p", "shell cmd media_session volume --stream 3 --set 5", "shell am broadcast -a android.intent.action.X",
                  "shell am force-stop p", "shell cmd appops set p PLAY_AUDIO ignore", "shell input keyevent KEYCODE_POWER", "shell locksettings clear",
                  "shell cmd notification set_dnd off", "reboot", "shell rm -rf /sdcard/x", "tcpip 5555"):
            self.assertFalse(allowed_phone_command(c), c)
        self.assertTrue([c for c in qn_adb_commands(sec3 + "\nThen `qn_adb shell settings put global wifi_on 0`.\n") if not allowed_phone_command(c)])

    def test_trial_md_settings_table_is_complete(self):
        sec3 = guide_part("3")
        self.assertEqual(settings_table_problems(sec3), [])
        broken = [
            sec3.replace("| Wi-Fi | off |", "| Wireless | off |"),
            sec3.replace("| Auto Blocker (Samsung) |", "| Blocker |"),
            sec3.replace("| Bluetooth | off | a Bluetooth audio device would take the route | the Owner, by hand |",
                         "| Bluetooth | off | a Bluetooth audio device would take the route | the runner, with adb |"),
            sec3.replace("| Airplane mode | on |", "| Do Not Disturb | on | calls | the Owner, by hand | the Owner |\n| Airplane mode | on |"),
            sec3.replace("| Airplane mode | on |", "| Screen lock | swipe | the keyguard | the Owner, by hand | the Owner |\n| Airplane mode | on |"),
            sec3.replace("| Airplane mode | on | no call can mute the player, and no network can set the clock or zone |", "| Airplane mode | on |  |"),
        ]
        for b in broken:
            self.assertNotEqual(b, sec3)
            self.assertTrue(settings_table_problems(b))

    def test_trial_md_reader_path_exists(self):
        found = re.findall(r"^READER=(\S+)$", guide(), re.M)
        self.assertEqual(len(found), 1)
        root = pathlib.Path(__file__).resolve().parent.parent.parent
        self.assertTrue((root / found[0]).is_file(), found[0])
        self.assertEqual((root / found[0]).resolve(), pathlib.Path(__file__).resolve().with_name("trial_read.py"))

    def test_trial_md_replug_steps_in_order(self):
        text = guide()
        sec3 = guide_part("3")
        picks = [x for x in code_lines(text) if re.search(r"(?<![\w-])pick(?![\w-])", x)]
        plain = [x for x in picks if "--record" not in x and "--compare" not in x]
        records = [x for x in picks if "--record" in x]
        compares = [x for x in picks if "--compare" in x]
        self.assertEqual(len(plain), 1)
        self.assertEqual(len(records), 2)
        self.assertEqual(len(compares), 2)
        self.assertEqual(len(picks), 5)
        for x in picks:
            self.assertIn(x, code_lines(sec3))
        lines = code_lines(sec3)
        first_phone = next(i for i, x in enumerate(lines) if re.match(r"qn_adb (install|uninstall|shell am|logcat)", x))
        self.assertLess(lines.index(plain[0]), first_phone)
        installs = [i for i, x in enumerate(lines) if "qn_adb install " in x]
        self.assertEqual([x for x in lines if "qn_adb install " in x], ['(cd "$L" && qn_adb install probe.apk)'] * 2)  # review M6: no path in an error
        self.assertEqual(len(installs), 2)
        for i in installs:
            self.assertIn("--record", lines[i + 1])
        for name in ("3.1b", "3.8"):
            part = subsection(sec3, name)
            self.assertEqual(sum(1 for x in code_lines(part) if "--compare" in x), 1, name)
            self.assertTrue(steps_in_order(part), name)
            cl = code_lines(part)
            compare = next(i for i, x in enumerate(cl) if "--compare" in x)
            sample_b = next(i for i, x in enumerate(cl) if "sample-B.json" in x)
            self.assertLess(compare, sample_b, name)
        self.assertEqual(sum(1 for x in code_lines(subsection(sec3, "3.9")) if " dump " in x and "--pid" in x), 1)
        part = subsection(sec3, "3.8")
        self.assertFalse(steps_in_order(part.replace("2. Wait 5 s", "2. Wait").replace("4. `pick --compare`", "4. `pick --kompare`")))
        swapped = part.replace("5. Sample B.", "5. The Owner listens.").replace("6. **The Owner listens again**", "6. Sample B. **The Owner hears again**")
        self.assertFalse(steps_in_order(swapped))

    def test_trial_md_says_no_adb_over_wifi(self):
        sec3 = flat(guide_part("3"))
        self.assertIn("adb over Wi-Fi is not used", sec3)
        self.assertIn("Wireless debugging stays off", sec3)
        for word in ("tcpip", "adb connect", "adb pair"):
            self.assertNotIn(word, sec3)

    def test_trial_md_checks_no_emulator_and_machine_slot(self):
        sec3 = guide_part("3")
        part = flat(subsection(sec3, "3.4"))
        self.assertIn("Before the hour starts", part)
        self.assertIn("the runner checks that no emulator is running and that the machine slot covers the whole run", part)
        self.assertIn("a second device during the replug stops the run", part)
        self.assertIn("ps -axo comm=", part)
        self.assertNotIn("no emulator is running", flat(subsection(sec3, "3.5")))

    def test_trial_md_states_the_version_condition(self):
        text = guide()
        self.assertIn("Below Android 17, use only a reader that has the `dump` command and never prints n/a.", flat(guide_part("3")))
        self.assertNotIn("before this change is merged", flat(text))
        self.assertNotIn("n/a (SDK", text)
        self.assertNotIn("counts as Pass", flat(text))

    def test_trial_md_says_cant_check_yet_is_not_a_pass(self):
        s = "A Hardening row at Can't check yet makes `RUN: Can't check yet`: the trial is then not a pass, whatever the other rows say."
        self.assertIn(s, flat(guide_part("3")))
        self.assertIn(s, flat(guide_part("4")))

    def test_trial_md_says_android_15_and_samsung_are_unread(self):
        for part in (guide_part("3"), guide_part("4")):
            p = flat(part)
            self.assertIn("No dump of an Android 15 phone or of a Samsung device has been read yet", p)
            self.assertIn("the early form comes from the qn-probe-35 AVD and AOSP, the late form from AOSP only", p.replace("The early form", "the early form"))
            self.assertIn("One UI may print other forms, or silence a player without a trace.", p)

    def test_trial_md_states_what_the_hand_mute_proves(self):
        for part in (guide_part("3"), guide_part("4")):
            p = flat(part)
            self.assertIn("proves the reporting path for a volume mute only", p)
            self.assertIn("does not prove that Samsung has no silent path of its own", p.replace("It does not", "it does not"))

    def test_trial_md_nobody_sets_the_screen_lock(self):
        sec3 = flat(guide_part("3"))
        self.assertIn("The screen lock is not a setting of the trial. Nobody sets, changes or clears it.", sec3)
        self.assertNotIn("locksettings", sec3)

    def test_trial_md_reads_and_compares_the_volume(self):
        sec3 = guide_part("3")
        get = "qn_adb shell cmd media_session volume --stream 3 --get"
        for name in ("3.2", "3.4", "3.6"):
            self.assertIn(get, code_lines(subsection(sec3, name)), name)
        p = flat(subsection(sec3, "3.4"))
        self.assertIn("The runner reads the media volume, writes the index on the sheet and compares it with the level agreed with the Owner.", p)
        self.assertIn("the step stops until the Owner sets the level by hand with the volume keys and a new read matches", p)
        self.assertIn("the step goes on only when they are equal", p)
        self.assertNotIn("--set", sec3)
        self.assertIn("| Media volume | the level agreed with the Owner |", sec3)

    def test_trial_md_checks_alarms_and_listens_twice(self):
        sec3 = guide_part("3")
        self.assertIn("no alarm or timer is due in the next 80 minutes", flat(subsection(sec3, "3.1")))
        self.assertIn("no alarm or timer is due in the next 80 minutes", flat(subsection(sec3, "3.4")))
        p = flat(subsection(sec3, "3.7"))
        self.assertIn("At about minutes 20 and 40 of the window the Owner listens without touching the phone", p)
        self.assertIn('"heard min20: yes"', p)
        self.assertIn('"heard min40: yes"', p)
        reads = [x for x in code_lines(guide_part("4")) if " read " in x]
        self.assertEqual(len(reads), 1)
        for arg in ('--dumpsys-audio-before "$D/dumpsys-audio-before.txt"', '--dumpsys-audio "$D/dumpsys-audio.txt"'):
            self.assertIn(arg, reads[0])
        # Review M3 of PR 6: the answers come last, unfilled, so that the shell refuses the line as printed.
        self.assertTrue(reads[0].endswith(" --heard-before <yes|no> --heard-after <yes|no> --heard-min20 <yes|no> --heard-min40 <yes|no> --hand-mute-seen <yes|no>"))
        self.assertNotRegex(reads[0], r"--(heard-\w+|hand-mute-seen) (yes|no)\b")

    def test_trial_md_drops_do_not_disturb_and_reads_zen_mode(self):
        text = guide()
        sec3 = guide_part("3")
        p = flat(sec3)
        self.assertIn("Dropped: **Do Not Disturb**.", p)
        self.assertIn("`zen_mode` is only read", p)
        self.assertIn("A value other than 0 means the Owner's own Do Not Disturb is on", p)
        self.assertIn("or Heard can read Fail", p)
        self.assertIn("qn_adb shell settings get global zen_mode", code_lines(subsection(sec3, "3.2")))
        self.assertIn("Dropped: **the logcat buffer sizes**.", p)
        for word in ("set_dnd", "zen_mode 1", "cmd notification"):
            self.assertNotIn(word, text)
        self.assertEqual([x for x in code_lines(sec3) if re.search(r"logcat.* -G", x)], [])

    def test_trial_md_section_5_takes_the_raw_android_17_dump(self):
        sec5 = flat(guide_part("5"))
        self.assertIn("| `qn_adb` | `adb -e`, after the device check above.", sec5)
        self.assertIn('The raw Android 17 dump of the emulator is taken with `adb -e shell dumpsys audio > "$D/dumpsys-audio.txt"`', sec5)
        self.assertIn("because `dump` reads the Android 15 forms only", sec5)
        self.assertIn("This path is for the AVD rehearsal at SDK 37, not the phone", sec5)
        self.assertNotIn("adb -e shell dumpsys audio", flat(guide_part("3")))

    def test_trial_md_fades_sentence_is_corrected(self):
        p = flat(guide_part("4"))
        self.assertIn("Ducking and unducking lower the volume without muting; a fade that ends in silence and is logged as `volumeShaper` is a mute.", p)
        self.assertNotIn("Ducking, unducking and fades lower the volume without muting", flat(guide()))

    def test_trial_md_retakes_restarts_and_limits(self):
        # The reviews of 6219b33 and 47b4238: sentences that no other case holds.
        sec3 = guide_part("3")
        p = flat(subsection(sec3, "3.1b"))
        self.assertIn('USB debugging, Developer options and "Power button instantly locks" stay on until 3.10', p)
        self.assertIn('First run the `ps` check of 3.4, which must print 0', p)
        self.assertIn('clear this attempt\'s folder with `[ -n "$L" ] && rm -rf "$L/first-run"`', p)
        self.assertIn("and start again from step 1: its `pick` sets `QN_T` anew", p)
        p = flat(subsection(sec3, "3.5"))
        self.assertIn('Then delete the dump file of this run folder (`[ -n "$D" ] && rm -f "$D"/dumpsys-audio*.txt`', p)
        p = flat(subsection(sec3, "3.9"))
        for x in ("never because of what Hardening would read", "compare `PID` with the pid printed for sample A in 3.6",
                  "If a retake with the right `PID` still shows `run player none`, take no more", "Take at most two retakes in all.",
                  "Each retake goes into a new file"):
            self.assertIn(x, p)
        self.assertIn("The Owner's agreement covers this final table: the lead shows the Owner this table and takes the agreement before the first run, "
                      "and without it nothing runs on the phone. O4 alone does not cover it.", flat(subsection(sec3, "3.1")))
        self.assertNotIn("has not yet agreed", flat(guide()))
        sec4 = guide_part("4")
        self.assertIn('[ -n "$D" ] && rm -f "$D"/dumpsys-audio*.txt', code_lines(sec4))
        p = flat(sec4)
        self.assertIn("*Known limits at SDK 35.*", p)
        self.assertIn("a line after a blank line inside that log is not read", p)
        self.assertIn("in the `u0a<n>` form", p)
        self.assertIn("Four kinds of line can hold a mute of the run", p)
        self.assertIn("Fourth, a hardening line that names only the run's piid, without the package, the run's uid or its pid, is not counted as the run's", p)
        self.assertIn("a line of the run in the activity log that holds none of `mut`, `ban` or `fad`", p)
        self.assertIn("The samples are no second proof", p)
        self.assertIn("Only the Owner's listening at the start, at about minutes 20 and 40 and at the end (Heard) can show such a mute.", p)
        self.assertNotIn("rests on the Owner's listening", p)
        # The review of 101dcb1: the gate that stops the hour, the grep exception and the one rule for every early end.
        p = flat(subsection(sec3, "3.1b"))
        self.assertIn("or the `trace: dropped hardening` line has a `run` count above 0, the hour does not start, and the trial ends early", p)
        self.assertIn("in either report, is a hardening line of the run in a form the reader does not know: it stops us until the reader is fixed.", p)
        self.assertIn("The dump before the install is the exception: it is never run again on its own", p)
        self.assertIn("if the stop came during the hand mute, the Owner sets the agreed volume again by hand", p)
        self.assertIn("a `grep` that finds no line, as the top of section 3 says, and a command whose fallback on the screen is then used", p)
        self.assertIn("(an example made up for the test; no Android 15 line of this kind is known)", flat(sec4))
        self.assertIn("Here, take the file again; in 3.3 a failed read is a failed command of 3.3.", flat(subsection(sec3, "3.9")))
        self.assertIn("or end early. If `QN_T` is empty or the connection was lost, start again at 3.1b.", flat(subsection(sec3, "3.3")))
        top = flat(sec3.split("\n### 3.1 Before the day\n")[0])
        self.assertIn("**A `grep` that finds no line.** A `grep` that finds no line exits 1. In this section that is not a failed command, in 3.1b and in the hour", top)
        self.assertIn("**Ending early.** One rule holds for every early end, in 3.1b and in the hour", top)
        for x in ("The Owner presses Stop on the probe's screen.", "The probe is uninstalled: `qn_adb uninstall $PKG`, or from the launcher",
                  'For 3.1b the first-run folder is deleted, with the guard of its restart line: `[ -n "$L" ] && rm -rf "$L/first-run"`. For the hour the dump files of the run folder are deleted: `[ -n "$D" ] && rm -f "$D"/dumpsys-audio*.txt`.',
                  "The Owner does 3.10 now", "Steps that do not apply are skipped, also after step 5 of 3.1b; without `qn_adb` the Owner reads the settings on the screen.",
                  "or a dump of 3.1b, or the dump before the install, of a form the reader does not know",
                  "when `crash buffer read` was printed, and a count of 0", "If `QN_T` is empty or the connection was lost, start again at 3.1b."):
            self.assertIn(x, top)
        self.assertIn("(Ending early, below). If `QN_T` is empty or the connection was lost, start again at 3.1b.", top)
        self.assertIn("as in 3.5; if `QN_T` is empty or the connection was lost, start again at 3.1b):", top)
        for name in ("3.3", "3.4", "3.5", "3.6", "3.8"):
            self.assertIn("early (Ending early, at the top of section 3)", flat(subsection(sec3, name)), name)
        self.assertFalse([x for x in code_lines(guide()) if x.startswith("rm ") and "$D" in x], "an rm of $D without its guard")

    def test_trial_md_first_phone_run_section_is_complete(self):
        sec3 = guide_part("3")
        self.assertIn("\n### 3.1b First phone run, about 5 minutes of sound, not the trial\n", sec3)
        self.assertNotIn("Tool check", sec3)
        part = subsection(sec3, "3.1b")
        p = flat(part)
        for s in ("It judges nothing, never prints a RUN line, and never counts as the trial.", "What it proves:",
                  "that the reader can read every file of this phone, and which Android 15 form it prints",
                  "whether the run's player and its `new player` line appear in the dump",
                  "whether a short locked, unplugged span leaves a mute trace",
                  "with the Owner's hand mute, whether this phone reports a volume mute of the run",
                  "**Duration:** about 5 minutes of sound", "**Volume:** the level agreed with the Owner",
                  "**What the Owner does:**", "presses volume down to 0, holds 0 for 10 s, and presses volume up to the agreed level again",
                  "Only the `trace:` lines may be sent to the dev",
                  "when `dump` prints `form unknown`, the runner keeps that `dump:` summary line and may send it to the dev with the `trace:` lines.",
                  "Type `--hand-mute-seen yes` only when the hand-mute report shows `run mute seen yes` with source `streamVolume`.",
                  "Otherwise the hour cannot give a pass.",
                  "The hour starts only after the first phone run's report shows a recognised form",
                  "the run's player, the start line of the run's player (`trace: run player start found, dump <n> s after it`",
                  "never below 0 and never hours", "and the hand mute as a mute.",
                  "Before deleting the folder, write on the sheet the `--hand-mute-seen` answer decided above"):
            self.assertIn(s, p)
        inspects = [x for x in code_lines(part) if " inspect " in x]
        self.assertEqual(len(inspects), 2)
        self.assertIn('--dumpsys-audio "$T/dumpsys-audio.txt"', inspects[0])
        self.assertIn('--dumpsys-audio "$T/dumpsys-audio-hand-mute.txt"', inspects[1])
        self.assertEqual(sum(1 for x in code_lines(part) if " dump " in x), 3)
        self.assertEqual([x for x in code_lines(part) if "settings put" in x or "--set" in x], [])


# ---------------------------------------------------------------- the trial guide: helpers of the cases above


def guide():
    """probe/trial/trial.md, read beside this file."""
    return pathlib.Path(__file__).with_name("trial.md").read_text(encoding="utf-8")


def guide_part(n):
    """Section n of the guide, from its `## n.` heading to the next `## ` heading."""
    text = guide()
    start = text.index("\n## %s. " % n)
    end = text.find("\n## ", start + 1)
    return text[start:] if end < 0 else text[start:end]


def subsection(part, name):
    """Subsection `### name` of a section, up to the next `### ` heading."""
    start = part.index("\n### %s " % name)
    end = part.find("\n### ", start + 1)
    return part[start:] if end < 0 else part[start:end]


def flat(text):
    """The text with every run of white space as one space, so that a wrapped sentence still matches."""
    return " ".join(text.split())


def code_lines(text):
    """The lines inside ``` fences, stripped, without the empty ones."""
    out, inside = [], False
    for x in text.split("\n"):
        if x.strip().startswith("```"):
            inside = not inside
            continue
        if inside and x.strip():
            out.append(x.strip())
    return out


def prose(text):
    """The text outside ``` fences."""
    out, inside = [], False
    for x in text.split("\n"):
        if x.strip().startswith("```"):
            inside = not inside
            continue
        if not inside:
            out.append(x)
    return "\n".join(out)


def inline_spans(text):
    """The inline code spans outside the fences, with a table's escaped bar as a bar."""
    return [s.replace("\\|", "|") for s in re.findall(r"`([^`\n]+)`", prose(text))]


ADB_COMMAND = re.compile(r"(?<![\w-])adb(?=\s|$)")


def bare_adb(part):
    """Each code line or inline span of a part that runs adb itself, other than the qn_adb definition."""
    return [x for x in code_lines(part) + inline_spans(part) if ADB_COMMAND.search(x) and not x.startswith("qn_adb()")]


def qn_adb_commands(part):
    """The arguments of each qn_adb command in a part's code lines and inline spans, up to a pipe, a redirect or a ;."""
    out = []
    for x in code_lines(part) + inline_spans(part):
        for m in re.finditer(r"(?<![\w-])qn_adb\s+([^|>;&]*)", x):
            if m.group(1).strip():
                out.append(m.group(1).strip())
    return out


ALLOWED_PHONE = [re.compile(p) for p in (
    r"install \S+", r"uninstall \S+",
    r"logcat -d(?: (?!-c\b|-G\b)\S+){0,}", r"logcat -g",
    r"shell getprop \S+", r"shell settings get (?:global|system|secure) \w+",
    r"shell date '\+[^' ]*'", r"shell cat /proc/uptime",
    r"shell dumpsys package \S+", r"shell dumpsys activity services \S+", r"shell dumpsys meminfo \S+",
    r"shell dumpsys battery", r"shell dumpsys power", r"shell dumpsys deviceidle whitelist",
    r"shell am start(?: -W)? -n \S+", r"shell am broadcast -n \S+ -a quietnook\.probe\.action\.(?:PLAY|STOP)", r"shell am get-standby-bucket \S+",
    r"shell cmd media_session volume --stream 3 --get", r"shell cmd appops get \S+(?: [A-Z_]+)?",
    r"shell content (?:query|read) --uri \S+",
)]


def allowed_phone_command(args):
    """Whether the arguments of one qn_adb command are of an allowed form, and nothing else."""
    return any(p.fullmatch(args.strip()) for p in ALLOWED_PHONE)


def settings_table_problems(sec3):
    """What is wrong with the settings table of 3.1, as a list of short reasons."""
    head = "| Setting | Value for the trial | Why it is needed | Who sets it | How to put it back |"
    lines = [x.strip() for x in sec3.split("\n")]
    if lines.count(head) != 1:
        return ["no single settings table"]
    i = lines.index(head) + 2
    rows = []
    while i < len(lines) and lines[i].startswith("|"):
        rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
        i += 1
    problems = []
    names = [r[0] for r in rows]
    for r in rows:
        if len(r) != 5 or not all(r):
            problems.append("a row without five filled cells: %s" % r[0])
        elif not r[3].startswith("the Owner, by hand"):
            problems.append("not set by the Owner's hand: %s" % r[0])
        if re.search(r"(?i)do not disturb|screen lock", r[0]):
            problems.append("a row that is not a setting of the trial: %s" % r[0])
    for need in ("Wi-Fi", "Auto Blocker (Samsung)", "Airplane mode", "Bluetooth", "Media volume"):
        if need not in names:
            problems.append("no row: %s" % need)
    return problems


REPLUG_STEPS = (r"Plug the cable in without waking the screen", r"Wait 5 s", r"wakes and unlocks the phone",
                r"confirms that the cable is in and the phone is unlocked", r"`pick --compare`", r"Sample B", r"listens", r"dump")


def steps_in_order(part):
    """Whether the replug steps of a subsection appear in their order, each in its own numbered item."""
    items = re.findall(r"^\s*(\d)\. (.*)$", prose(part), re.M)
    first = next((i for i, (_, x) in enumerate(items) if re.search(REPLUG_STEPS[0], x)), None)
    if first is None:
        return False
    items = items[first:first + 7]
    if [n for n, _ in items] != [str(k) for k in range(1, 8)]:
        return False
    want = [(0,), (1,), (2, 3), (4,), (5,), (6,), (7,)]
    for (_, item), keys in zip(items, want):
        for k in keys:
            if not re.search(REPLUG_STEPS[k], item):
                return False
    return True


# ---------------------------------------------------------------- Android 15 (SDK 35) fixtures
#
# Early form: reduced from real `dumpsys audio` files of qn-probe-35 (the AVD: Android 15, API 35, an
# early Android 15 base), 2026-12-31. Kept: the headings around the read sections, the run's lines
# (pid 4302, uid 10207, piid 103), the lines of two system players (uids 1000 and 10179; no app name
# was in them), the port map line `portId: 15 piid: 103` and a line outside the read sections whose log
# time ends in :103. d0 is the dump before the install, d1b the dump after the run, d2 the dump at media
# volume 0 (the hand mute). Late form: synthetic, built from the forms of AOSP android-15.0.0_r36
# (AudioPlaybackConfiguration.java toString, PlaybackActivityMonitor.java NewPlayerEvent). Neither is a
# phone result.
P35_PID, P35_UID, P35_PIID = 4302, 10207, 103
P35_START = "12-31 09:31:03:853"  # the run player's `new player` line in d1b
P35_BEFORE_TIME = "2026-12-31 09:30:57"
# The short SDK 35 export below: W1 at 312 s, the track at 1 s, so the dump after the run must come at
# least 309 s after the player's start (09:36:12.853). The long export (one hour) needs 3 809 s.
P35_PHONE = "2026-12-31 09:36:30"
P35_PHONE_EARLY = "2026-12-31 09:36:00"
P35_PHONE_LONG = "2026-12-31 10:34:50"
P35_SYS = [
    "(not logged)  AudioPlaybackConfiguration piid:87 deviceId:0 type:android.media.SoundPool u/pid:1000/566 state:idle attr:AudioAttributes: "
    "usage=USAGE_ASSISTANCE_SONIFICATION content=CONTENT_TYPE_SONIFICATION flags=0x800 tags= bundle=null sessionId:0 mutedState:none  "
    "FormatInfo{isSpatialized=false, channelMask=0x0, sampleRate=0}",
    "  AudioPlaybackConfiguration piid:95 deviceId:0 type:android.media.SoundPool u/pid:10179/962 state:idle attr:AudioAttributes: "
    "usage=USAGE_ASSISTANCE_SONIFICATION content=CONTENT_TYPE_SONIFICATION flags=0x800 tags= bundle=null sessionId:0 mutedState:none  "
    "FormatInfo{isSpatialized=false, channelMask=0x0, sampleRate=0}",
]
P35_SYS_STARTS = [
    "12-31 09:26:39:632 new player piid:87 uid/pid:1000/566 type:android.media.SoundPool attr:AudioAttributes: usage=USAGE_ASSISTANCE_SONIFICATION "
    "content=CONTENT_TYPE_SONIFICATION flags=0x800 tags= bundle=null session:0",
    "12-31 09:26:44:529 new player piid:95 uid/pid:10179/962 type:android.media.SoundPool attr:AudioAttributes: usage=USAGE_ASSISTANCE_SONIFICATION "
    "content=CONTENT_TYPE_SONIFICATION flags=0x800 tags= bundle=null session:0",
]


def p35(piid=P35_PIID, muted="none", late=False, uid=P35_UID, pid=P35_PID, tags=""):
    """A player line under players:, in the early form (deviceId:) or the late form (deviceIds:[...])."""
    return ("  AudioPlaybackConfiguration piid:%d %s type:android.media.AudioTrack u/pid:%d/%d state:started attr:AudioAttributes: "
            "usage=USAGE_MEDIA content=CONTENT_TYPE_MUSIC flags=0xA00 tags=%s bundle=null sessionId:121 mutedState:%s "
            "FormatInfo{isSpatialized=false, channelMask=0x1, sampleRate=48000}" % (
                piid, "deviceIds:[2]" if late else "deviceId:2", uid, pid, tags, "".join(w + " " for w in muted.split())))


def start35(piid=P35_PIID, late=False, uid=P35_UID, pid=P35_PID, at=P35_START, package=PKG):
    """A `new player` line: without package: in the early form, with it in the late form."""
    return (at + " new player piid:%d uid/pid:%d/%d %stype:android.media.AudioTrack attr:AudioAttributes: usage=USAGE_MEDIA "
            "content=CONTENT_TYPE_MUSIC flags=0xA00 tags= bundle=null session:121" % (piid, uid, pid, ("package:%s " % package) if late else ""))


def events35(piid=P35_PIID):
    """The run player's other lines in d1b: port map, started, format, device."""
    return ["12-31 09:31:03:854 port updated portId:15 mapped to player piid:%d" % piid,
            "12-31 09:31:03:855 player piid:%d event:started" % piid,
            "12-31 09:31:04:037 player piid:%d format update:FormatInfo{isSpatialized=false, channelMask=0x1, sampleRate=48000}" % piid,
            "12-31 09:31:04:164 player piid:%d event:device updated deviceId:2" % piid]


def muted35(source, at="12-31 09:35:37:065", piid=P35_PIID):
    """A mute event as d2 prints it, with its trailing space."""
    return "%s player piid:%d event:muted updated source:%s " % (at, piid, source)


def a15(players=None, activity=None, hardening=(), faded=(), callring="", banned="", awaiting="", late=False, time="9:35:26 AM", outside=()):
    """A raw Android 15 `dumpsys audio`; by default the dump after an unmuted run (d1b, reduced)."""
    if players is None:
        players = P35_SYS + [p35(late=late)]
    if activity is None:
        activity = P35_SYS_STARTS + [start35(late=late)] + events35()
    lines = (["Events log: audio services lifecycle", "12-31 09:26:38:172 AudioService()", "", "Events log: Hardening enforcement"]
             + list(hardening) + ["", "MediaFocusControl dump time: " + time, "", "Audio routes:", "  mMainType=0x0", "  mBluetoothName=null", ""]
             + (["Absolute volume devices with their volume driving streams:", ""] if late else [])
             + ["PlaybackActivityMonitor dump time: " + time, "", "  playback listeners:",
                " (S)com.android.server.audio.PlaybackActivityMonitor$PlayMonitorClient@55acb7d", "", "", "  players:"] + list(players)
             + ["", "  ducked players piids:", "", "  faded out players piids:"] + list(faded)
             + ["", "  muted player piids due to call/ring:" + callring, "", "  banned uids:" + banned, "", "",
                "  muted players (piids) awaiting device connection:" + awaiting, "", "", "  current portId to piid map:", "  portId: 15 piid: 103",
                "", "", "Events log: playback activity as reported through PlayerBase"] + list(activity)
             + ["", "  allowed capture policies:", "", "RecordActivityMonitor dump time: " + time, "", "",
                "Events log: wired/A2DP/hearing aid device connection", "12-31 09:26:44:103 BT profile service: connecting HEARING_AID profile"]
             + list(outside) + [""])
    return "\n".join(lines)


def f35(raw=None, phone=P35_PHONE, pid=P35_PID):
    """The filtered dump after the run, as `dump --pid` writes it."""
    return tr.filter_dump(a15() if raw is None else raw, phone, pid)


A15_BEFORE = a15(players=[], activity=[], time="9:30:58 AM")  # d0 reduced to no player line at all
A15_BEFORE_REAL = a15(players=P35_SYS, activity=P35_SYS_STARTS, time="9:30:58 AM")  # d0 with its two system players
F35_BEFORE = tr.filter_dump(A15_BEFORE, P35_BEFORE_TIME, None)
F35_BEFORE_REAL = tr.filter_dump(A15_BEFORE_REAL, P35_BEFORE_TIME, None)
F35_BEFORE_LATE = tr.filter_dump(a15(players=[x.replace("deviceId:0", "deviceIds:[0]") for x in P35_SYS], activity=P35_SYS_STARTS, late=True,
                                     time="9:30:58 AM"), P35_BEFORE_TIME, None)
EXPORT35 = text(run(sdk=35, w1=T_W0 + 200, t_b=T_W0 + 215))
EXPORT35_LONG = text(run(sdk=35))
FOCUS_RUN = "12-31 09:20:00:000 Focus request DENIED for uid:10207 clientId:android.media.AudioManager@5e4f3c2 req:1 procState:2"


def fail35():
    """Every SDK 35 Fail fixture, raw, by name: each fails Hardening once taken through `dump`."""
    base = P35_SYS_STARTS + [start35()] + events35()
    return {
        "mutedState streamVolume": a15(players=P35_SYS + [p35(muted="streamVolume")]),
        "mutedState appOps, source appOps": a15(players=P35_SYS + [p35(muted="appOps")], activity=base + [muted35("appOps", "12-31 09:36:02:118")]),
        "source streamVolume then none": a15(activity=base + [muted35("streamVolume"), muted35("none", "12-31 09:35:48:331")]),
        "call: muting": a15(activity=base + ["12-31 09:34:00:000 call: muting piid:103 uid:10207", "12-31 09:34:30:000 call: unmuting piid:103"]),
        "banned uid": a15(banned=" 10207"),
        "refused start": a15(activity=base + ["12-31 09:34:00:000 not starting piid:103, is banned"]),
        "call/ring list": a15(callring=" 103"),
        "faded out list": a15(faded=["\t uid:10207 piids:piid: 103 Volume shaper: VolumeShaper.Configuration{mType = 1, mDurationMs = 2000.0}"]),
        "awaiting list": a15(awaiting=" 103"),
        "fading out": a15(activity=base + ["12-31 09:34:00:000 fading out player piid:103 uid/pid:10207/4302 skip ramp:false player type:android.media.AudioTrack "
                                           "attr:AudioAttributes: usage=USAGE_MEDIA content=CONTENT_TYPE_MUSIC flags=0xA00 tags= bundle=null "
                                           "config:VolumeShaper.Configuration{mType = 1} operation:VolumeShaper.Operation{mFlags = 0x0}"]),
        "unknown mutedState word": a15(players=P35_SYS + [p35(muted="samsungMute")]),
        "unknown source word": a15(activity=base + [muted35("samsungMute")]),
        "late mutedState opPlayAudio": a15(players=[x.replace("deviceId:0", "deviceIds:[0]") for x in P35_SYS] + [p35(muted="opPlayAudio", late=True)],
                                           activity=P35_SYS_STARTS + [start35(late=True)] + events35(), late=True),
    }


SERIAL = "R5CT90ABCDE"
LISTING = "List of devices attached\n%s             device usb:1-1 product:p3sxeea model:Phone_9 device:p3s transport_id:7\n\n" % SERIAL
EMULATOR_ENTRY = "emulator-5554          device product:sdk_gphone64_arm64 model:sdk_gphone64_arm64 device:emu64a transport_id:3"
PACKAGE_INFO = "Packages:\n  Package [%s] (abc):\n    versionCode=1\n    lastUpdateTime=2026-12-31 09:30:30\n    firstInstallTime=2026-12-31 09:30:30\n" % PKG


class FakeAdb(object):
    """A stub for tr.adb_run: records each argument list and answers like a phone, or fails at one step."""

    def __init__(self, listing=LISTING, model="Phone 9", sdk="35", package=PACKAGE_INFO, boot="12", uptimes=("5000.00 9000.00",),
                 dumps=(), date="2026-12-31 09:36:30", fail=None, error=None):
        self.calls, self.listing, self.model, self.sdk, self.package, self.boot = [], listing, model, sdk, package, boot
        self.uptimes, self.dumps, self.date, self.fail, self.error = list(uptimes), list(dumps), date, fail, error

    def __call__(self, args):
        args = list(args)
        self.calls.append(args)
        tail = " ".join(args[2:]) if args[:1] == ["-t"] else " ".join(args)
        if self.fail is not None and self.fail in tail:
            raise self.error or subprocess.CalledProcessError(1, ["adb", "-s", SERIAL], output=SERIAL, stderr="error: device '%s' not found" % SERIAL)
        if args == ["devices", "-l"]:
            return self.listing
        answers = {"shell getprop ro.product.model": self.model + "\n", "shell getprop ro.build.version.sdk": self.sdk + "\n",
                   "shell dumpsys package " + PKG: self.package, "shell settings get global boot_count": self.boot + "\n",
                   "shell date '+%Y-%m-%d %H:%M:%S'": self.date + "\n"}
        if tail in answers:
            return answers[tail]
        if tail == "shell cat /proc/uptime":
            return self.uptimes.pop(0) + "\n" if len(self.uptimes) > 1 else self.uptimes[0] + "\n"
        if tail == "shell dumpsys audio":
            return self.dumps.pop(0)
        if tail.startswith("shell content query"):
            return "Row: 0 state=playing, run_id=" + RUN_A + ", pid=4302, elapsed_ns=12, run_elapsed_ns=7, frames_rendered=480, underruns=0, short_writes=0, fgs_type=2, events_dropped=0, commands_refused=0\n"
        raise AssertionError("the stub has no answer for %r" % (args,))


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
