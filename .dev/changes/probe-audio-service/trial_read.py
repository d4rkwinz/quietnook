"""Trial reader for the early device check (trial.md sections 3.6, 3.8 and 4). Standard library only.

    python3 -I trial_read.py sample --target device|emulator --out <file>
    python3 -I trial_read.py read --export <file> --sample-a <file> --sample-b <file>
        [--min-window <s>] [--heard-before yes|no] [--heard-after yes|no]
        --crash-before <file> --crash-after <file>
        [--dumpsys-audio-before <file> --dumpsys-audio <file>]

`read` prints the 10 result rows of trial.md section 4 and a RUN line, and exits 0 (Pass),
1 (Fail) or 2 (Can't check yet). It exits 3 with no RUN line on a usage error, including a
--min-window below 3 600 s when the run is not proven to be on the emulator. `sample` writes
only its --out file, refuses an --out that already exists, and leaves no file when it fails.
"""

import argparse
import json
import math
import os
import re
import subprocess
import sys
import time

PASS, FAIL, CCY = "Pass", "Fail", "Can't check yet"
ROWS = ["Window", "Heard", "Route", "Volume", "Survival", "Continuity", "Underruns", "Hardening", "System clock", "Audio clock"]
PKG = "quietnook.internal.probe.nativeshell"
STATUS_URI = "content://" + PKG + ".probe/status"
STATUS_INTS = ["pid", "elapsed_ns", "run_elapsed_ns", "frames_rendered", "underruns", "short_writes", "fgs_type", "events_dropped", "commands_refused"]
RATE = 48000
NS = 10**9
DEFAULT_MIN_WINDOW = 3600
SPEAKER = 2  # AudioDeviceInfo.TYPE_BUILTIN_SPEAKER
FGS_MEDIA_PLAYBACK = 2
USAGE = 3
EMULATOR_CLOCK_MIN_S = 180  # the audio clock e that corrects Continuity on the emulator spans this much
EMULATOR_CLOCK_MAX = 0.005  # and is trusted only within 0.5 %
# The device record of an Android emulator image (qn-probe-37 reports Google, sdk_gphone64_arm64).
EMULATOR_MANUFACTURER = "Google"
EMULATOR_MODEL = re.compile(r"sdk_gphone(64)?_(arm64|x86_64|x86)")
MIN_FGS_SDK = 29  # getForegroundServiceType, and so fgs_type, needs Android 10
PEAK_FLOOR_MDB = -60000  # below -60 dBFS the engine rendered silence; the preset peaks near -37 dBFS (trial.md section 4)
RENDER_STATS_GAP_S = 10  # render_stats every second of rendered audio; a gap above 10 s is missing
# A complete `dumpsys audio` prints the hardening section and, after it, the audio routes.
DUMPSYS_HEADINGS = ("## Hardening enforcement", "Audio routes:")


class Reading(object):
    def __init__(self, rows, notes, code, run):
        self.rows = rows  # [(name, result, value)]
        self.notes = notes
        self.code = code
        self.run = run

    def lines(self):
        out = list(self.notes)
        for name, result, value in self.rows:
            out.append("%-13s %-16s %s" % (name + ":", result, value))
        if self.run is not None:
            out.append("RUN: " + self.run)
        return out


# ---------------------------------------------------------------- inputs


def parse_export(text):
    """Header and records sorted by t, or None when the export is missing or not readable."""
    if text is None:
        return None
    try:
        lines = [x for x in text.splitlines() if x.strip()]
        if not lines:
            return None
        header = json.loads(lines[0])
        recs = [json.loads(x) for x in lines[1:]]
    except ValueError:
        return None
    if not isinstance(header, dict) or not all(isinstance(r, dict) for r in recs):
        return None
    # The device record (the second line) carries no time; it counts as time 0.
    for r in recs:
        if r.get("k") == "device" and "t" not in r:
            r["t"] = 0
    recs = [r for r in recs if isinstance(r.get("t"), int)]
    recs.sort(key=lambda r: r["t"])
    return header, recs


def valid_sample(s):
    try:
        st = s["status"]
        int(s["mac_before_ns"]), float(s["uptime_s"]), int(s["mac_after_ns"])
        int(st["pid"]), int(st["run_elapsed_ns"]), int(st["elapsed_ns"]), int(st["frames_rendered"])
        str(st["run_id"]), str(st["state"])
        return True
    except (KeyError, TypeError, ValueError):
        return False


def line_count(text):
    return None if text is None else sum(1 for x in text.splitlines() if x.strip())


def num(r, key):
    v = r.get(key)
    return v if isinstance(v, int) and not isinstance(v, bool) else None


def names_emulator(dev):
    """True only for a device record that names an Android emulator image; fails closed."""
    if not isinstance(dev, dict):
        return False
    model = dev.get("model")
    return dev.get("manufacturer") == EMULATOR_MANUFACTURER and isinstance(model, str) and EMULATOR_MODEL.fullmatch(model) is not None


def complete_dumpsys(text):
    """A `dumpsys audio` file that holds both headings of a complete dump and no timeout."""
    if not text or not text.strip():
        return False
    lines = [x.strip() for x in text.splitlines()]
    return all(h in lines for h in DUMPSYS_HEADINGS) and not any("DUMP TIMEOUT" in x for x in lines)


def hardening_lines(text):
    return [x.strip() for x in text.splitlines() if "AudioHardening" in x and PKG in x]


# ---------------------------------------------------------------- the window


class Window(object):
    """W0, W1 and the window samples of trial.md section 4, from one export."""

    def __init__(self, recs, t_a):
        self.recs = recs
        self.p = self.w0 = self.w1 = None
        if t_a is None:
            return
        self.p = next((r["t"] for r in recs if r.get("k") == "power" and r.get("connected") == 0 and r["t"] > t_a), None)
        if self.p is None:
            return
        replug = next((r["t"] for r in recs if r.get("k") == "power" and r.get("connected") == 1 and r["t"] > self.p), None)
        offs = [r["t"] for r in recs if r.get("k") == "screen" and r.get("on") == 0 and self.p < r["t"] and (replug is None or r["t"] < replug)]
        if not offs:
            return
        self.w0 = offs[-1]
        self.w1 = next(
            (r["t"] for r in recs if r["t"] > self.w0 and ((r.get("k") == "screen" and r.get("on") == 1) or (r.get("k") == "power" and r.get("connected") == 1))),
            None,
        )

    @property
    def found(self):
        return self.w0 is not None and self.w1 is not None

    def samples(self, kind):
        """The records of one kind from W0 + 10 s to W1."""
        lo = self.w0 + 10 * NS
        return [r for r in self.recs if r.get("k") == kind and lo <= r["t"] <= self.w1]

    def between(self, kind, lo, hi):
        return [r for r in self.recs if r.get("k") == kind and lo <= r["t"] <= hi]

    def coverage(self):
        """At least N state and underrun samples from W0 + 10 s to W1, first and last within 2 s of the ends.

        N is 99 % of the whole seconds from W0 + 10 s to W1, rounded up, and at least 1.
        """
        secs = int(math.floor((self.w1 - self.w0) / NS - 10))
        n = max(1, (99 * secs + 99) // 100)
        lo = self.w0 + 10 * NS
        for kind in ("state_sample", "underrun_sample"):
            s = self.samples(kind)
            if len(s) < n or s[0]["t"] > lo + 2 * NS or s[-1]["t"] < self.w1 - 2 * NS:
                return False
        return True


# ---------------------------------------------------------------- the rows


def evaluate(export_text, sample_a, sample_b, heard_before, heard_after, crash_before, crash_after, dumpsys, min_window=DEFAULT_MIN_WINDOW, dumpsys_before=None):
    a = sample_a if sample_a is not None and valid_sample(sample_a) else None
    b = sample_b if sample_b is not None and valid_sample(sample_b) else None
    sa = a["status"] if a else None
    sb = b["status"] if b else None
    same_pid = bool(a and b and str(sb["run_id"]) == str(sa["run_id"]) and int(sb["pid"]) == int(sa["pid"]))
    t_a = int(sa["run_elapsed_ns"]) if a else None
    t_b = int(sb["run_elapsed_ns"]) if b else None

    notes = []
    parsed = parse_export(export_text)
    if parsed is None:
        notes.append("export is missing or not readable")
    elif a is None:
        notes.append("sample A is missing: the export's run cannot be checked")
    elif str(parsed[0].get("run_id")) != str(sa["run_id"]):
        notes.append("export is of another run")
    trusted = parsed is not None and a is not None and str(parsed[0].get("run_id")) == str(sa["run_id"])
    recs = parsed[1] if trusted else []
    dev = next((r for r in recs if r.get("k") == "device"), None)
    sdk = num(dev, "sdk") if dev else None

    # The emulator rules (a short window, the Continuity clock correction) need all three: both
    # samples typed emulator, and the run's own device record naming an emulator image. A phone
    # reached with adb -e, or a typed --target, is not enough; a missing record fails closed.
    emulator = bool(a and b and a.get("target") == "emulator" and b.get("target") == "emulator" and trusted and names_emulator(dev))
    if min_window < DEFAULT_MIN_WINDOW and not emulator:
        return Reading([], ["--min-window below %d s needs two emulator samples and an export whose device record names an emulator" % DEFAULT_MIN_WINDOW], USAGE, None)
    if sdk is not None and sdk < MIN_FGS_SDK:
        notes.append("the trial needs Android 10 (SDK %d) or later; the device record says SDK %d" % (MIN_FGS_SDK, sdk))

    win = Window(recs, t_a) if trusted else None
    cov = win.coverage() if win is not None and win.found else False
    no_cov = FAIL if same_pid else CCY

    # Sample B must close the window: taken after sample A, and, in the same run, at or after W1.
    # Otherwise Continuity, Volume and System clock cannot read Pass.
    b_problem = None
    if a and b and int(sb["elapsed_ns"]) - int(sa["elapsed_ns"]) <= 0:
        b_problem = "sample B is not later than sample A"
    elif same_pid and win is not None and win.found and t_b < win.w1:
        b_problem = "sample B was taken before the window ended"

    def window_row():
        if not trusted:
            return CCY, "export not usable"
        if win.p is None:
            return CCY, "no power record with connected=0 after sample A"
        if win.w0 is None:
            return CCY, "no screen off after unplugging"
        if win.w1 is None:
            return CCY, "no screen on or replug after W0"
        span = (win.w1 - win.w0) / NS
        if not cov:
            return no_cov, "W1-W0 %.1f s, samples do not cover the window" % span
        unlocked = sum(1 for r in win.samples("state_sample") if r.get("locked") != 1)
        value = "W1-W0 %.1f s (minimum %d s), %d state samples, %d unlocked" % (span, min_window, len(win.samples("state_sample")), unlocked)
        if span < min_window or unlocked:
            return CCY, value
        return PASS, value

    def heard_row():
        answers = [(heard_before, sa), (heard_after, sb)]
        value = "before %s, after %s" % (heard_before or "missing", heard_after or "missing")
        if any(h == "no" and st is not None and st["state"] == "playing" for h, st in answers):
            return FAIL, value
        if all(h == "yes" for h, _ in answers):
            return PASS, value
        return CCY, value

    def route_row():
        if not (trusted and win.found):
            return CCY, "no window"
        if not cov:
            return no_cov, "samples do not cover the window"
        routes = [r for r in recs if r.get("k") == "route" and r["t"] <= win.w1]
        before = [r for r in routes if r["t"] < win.w0]
        other = sorted(set(r.get("type") for r in routes if r.get("type") != SPEAKER), key=str)
        off = sum(1 for r in win.samples("state_sample") if r.get("route_type") != SPEAKER)
        value = "route records %d (%d before W0), other types %s, samples off speaker %d" % (len(routes), len(before), other or "none", off)
        if not any(r.get("type") == SPEAKER for r in before) or other or off:
            return CCY, value
        return PASS, value

    def volume_row():
        if not (trusted and win.found):
            return CCY, "no window"
        if not cov:
            return no_cov, "samples do not cover the window"
        # The engine must render sound: every render_stats of the window has its peak above the
        # floor, and no two of them (or a window edge) are more than 10 s apart.
        stats = win.samples("render_stats")
        peaks = [num(r, "peak_mdb") for r in stats]
        lowest = min((x for x in peaks if x is not None), default=None)
        ts = [win.w0 + 10 * NS] + [r["t"] for r in stats] + [win.w1]
        gap = max(y - x for x, y in zip(ts, ts[1:]))
        peak = "peak lowest %s dBFS (floor %.0f)" % ("%.1f" % (lowest / 1000.0) if lowest is not None else "none", PEAK_FLOOR_MDB / 1000.0)
        if any(x is None or x < PEAK_FLOOR_MDB for x in peaks) and stats:
            return FAIL, "%d render_stats, %s: the engine rendered silence" % (len(stats), peak)
        if gap > RENDER_STATS_GAP_S * NS:
            return no_cov, "%d render_stats, largest gap %.1f s: render_stats missing" % (len(stats), gap / NS)
        before = [r for r in recs if r.get("k") == "state_sample" and r["t"] < win.w0]
        v = num(before[-1], "music_volume") if before else None
        if v is None or v <= 0:
            return CCY, "volume before W0 %s, %s" % (v, peak)
        changed = sum(1 for r in win.samples("state_sample") if r.get("music_volume") != v)
        after = next((r for r in recs if r.get("k") == "state_sample" and t_b is not None and r["t"] >= t_b), None)
        at_b = after.get("music_volume") if after else None
        value = "v=%d, other values in window %d, at sample B %s, %s" % (v, changed, at_b, peak)
        if changed or at_b != v:
            return CCY, value
        return PASS, value

    def survival_row():
        if a is None or b is None:
            return CCY, "sample A or B missing"
        fails = []
        if not same_pid:
            fails.append("sample B is run %s pid %s, A was run %s pid %s" % (sb["run_id"], sb["pid"], sa["run_id"], sa["pid"]))
        before_n, after_n = line_count(crash_before), line_count(crash_after)
        if before_n is not None and after_n is not None and after_n > before_n:
            fails.append("crash lines %d before, %d after" % (before_n, after_n))
        if trusted and win.found:
            if not cov and same_pid:
                fails.append("samples do not cover the window")
            # Below Android 10 fgs_type is -1, so only foreground and playing are judged there.
            old = sdk is not None and sdk < MIN_FGS_SDK
            bad = sum(1 for r in win.samples("state_sample") if r.get("foreground") != 1 or (not old and r.get("fgs_type") != FGS_MEDIA_PLAYBACK) or r.get("playing") != 1)
            if bad:
                fails.append("%d samples not foreground, media playback and playing" % bad)
            svc = [r.get("state") for r in win.between("service", win.w0, win.w1) if r.get("state") != "foreground"]
            if svc:
                fails.append("service records %s in the window" % svc)
        if fails:
            return FAIL, "; ".join(fails)
        if before_n is None or after_n is None:
            return CCY, "a crash file is missing"
        if not (trusted and win.found):
            return CCY, "same run and pid, no window to read"
        if sdk is None or sdk < MIN_FGS_SDK:
            return CCY, "same run and pid, but the trial needs Android 10 (SDK %d) or later; the device record says SDK %s" % (MIN_FGS_SDK, sdk)
        return PASS, "same run and pid, crash lines %d before and after" % before_n

    def continuity_row():
        if a is None or b is None:
            return CCY, "sample A or B missing"
        de = int(sb["elapsed_ns"]) - int(sa["elapsed_ns"])
        df = int(sb["frames_rendered"]) - int(sa["frames_rendered"])
        # The emulator's audio sink may drain slower than its boot clock. Only when both samples
        # say emulator, Underruns reads Pass, and the window's audio clock e is known over at
        # least 180 s and within 0.5 %, the expected rate is 48 000 x (1 + e). The phone rule is
        # the uncorrected one.
        rate, note = RATE, ""
        if emulator and underruns[0] == PASS:
            e = clock_error(EMULATOR_CLOCK_MIN_S)
            if e is not None and abs(e) <= EMULATOR_CLOCK_MAX:
                rate, note = RATE * (1 + e), ", e %+.0f ppm, corrected for the emulator's audio clock" % (e * 1e6)
        need = 0.999 * rate * de / NS
        value = "states %s and %s, %d frames over %.1f s (need %.0f)%s" % (sa["state"], sb["state"], df, de / NS, need, note)
        fails = sa["state"] != "playing" or sb["state"] != "playing" or df * NS * 1000 < 999 * rate * de
        if trusted:
            hi = t_b if same_pid else (recs[-1]["t"] if recs else t_a)
            neg = [r for r in win.between("write_short", t_a, hi) if (num(r, "written") or 0) < 0]
            ends = win.between("loop_ended", t_a, hi)
            if neg or ends:
                fails = True
                value += ", %d failed writes, %d loop ends" % (len(neg), len(ends))
        if fails:
            return FAIL, value
        if not trusted:
            return CCY, value + ", export not usable"
        return PASS, value

    def underruns_row():
        if not (trusted and win.found):
            return CCY, "no window"
        u = win.samples("underrun_sample")
        delta = sum(1 for r in u if (num(r, "delta") or 0) > 0)
        failed = sum(1 for r in u if r.get("ok") != 1)
        gap = 0
        for kind in ("underrun_sample", "state_sample"):
            ts = [r["t"] for r in win.samples(kind)]
            gap = max([gap] + [y - x for x, y in zip(ts, ts[1:])])
        # The status rows count every underrun of the track from sample A to sample B, the lock
        # and the replug included, which the window samples (from W0 + 10 s) do not cover.
        ua = num(sa, "underruns") if same_pid else None
        ub = num(sb, "underruns") if same_pid else None
        between = ub - ua if ua is not None and ub is not None and ua >= 0 and ub >= 0 else None
        value = "%d samples, %d with delta above 0, %d failed reads, largest gap %.1f s, %s between A and B" % (
            len(u), delta, failed, gap / NS, "n/a" if between is None else between)
        if delta or (gap > 2 * NS and same_pid) or (between is not None and between > 0):
            return FAIL, value
        if not cov:
            return no_cov, value + ", samples do not cover the window"
        if failed or gap > 2 * NS or between is None:
            return CCY, value
        return PASS, value

    def hardening_row():
        if not trusted:
            return CCY, "export not usable"
        if sdk is None:
            return CCY, "no device record"
        if sdk < 37:
            return PASS, "n/a (SDK %d)" % sdk
        if not complete_dumpsys(dumpsys):
            return CCY, "SDK %d, dumpsys audio file after the run missing, empty or incomplete" % sdk
        if not complete_dumpsys(dumpsys_before):
            return CCY, "SDK %d, dumpsys audio file before the install missing, empty or incomplete" % sdk
        # Only lines that the dump before the install did not hold count: the hardening log keeps
        # lines of earlier installs, and each line carries its own time to the millisecond.
        old = set(hardening_lines(dumpsys_before))
        new = [x for x in hardening_lines(dumpsys) if x not in old]
        value = "SDK %d, %d dumpsys lines, %d new AudioHardening lines name the package (%d before the install)" % (sdk, line_count(dumpsys), len(new), len(old))
        return (FAIL if new else PASS), value

    def system_clock_row():
        if a is None or b is None:
            return CCY, "sample A or B missing"
        mid = lambda s: (int(s["mac_before_ns"]) + int(s["mac_after_ns"])) / 2.0
        rtt = lambda s: (int(s["mac_after_ns"]) - int(s["mac_before_ns"])) / float(NS)
        d = (float(b["uptime_s"]) - float(a["uptime_s"])) - (mid(b) - mid(a)) / NS
        u = (rtt(a) + rtt(b)) / 2 + 0.02
        value = "d %.3f s, u %.3f s" % (d, u)
        if abs(d) + u <= 1 + 1e-9:
            return PASS, value
        if abs(d) - u > 1 + 1e-9:
            return FAIL, value
        return CCY, value

    def clock_error(min_s):
        """e from the first and last ok timestamp in the window, None without two of them min_s apart."""
        if not (trusted and win.found):
            return None
        ts = [r for r in win.between("timestamp", win.w0, win.w1) if r.get("ok") == 1 and num(r, "frame_position") is not None and num(r, "ts_ns") is not None]
        if len(ts) < 2 or ts[-1]["ts_ns"] - ts[0]["ts_ns"] < min_s * NS:
            return None
        dts = ts[-1]["ts_ns"] - ts[0]["ts_ns"]
        return ((ts[-1]["frame_position"] - ts[0]["frame_position"]) / float(RATE)) / (dts / float(NS)) - 1

    def audio_clock_row():
        if not (trusted and win.found):
            return CCY, "no window"
        ts = [r for r in win.between("timestamp", win.w0, win.w1) if r.get("ok") == 1 and num(r, "frame_position") is not None and num(r, "ts_ns") is not None]
        if len(ts) < 2 or ts[-1]["ts_ns"] - ts[0]["ts_ns"] < 3000 * NS:
            span = (ts[-1]["ts_ns"] - ts[0]["ts_ns"]) / NS if len(ts) >= 2 else 0
            return CCY, "%d valid timestamps over %.0f s" % (len(ts), span)
        dts = ts[-1]["ts_ns"] - ts[0]["ts_ns"]
        dfp = ts[-1]["frame_position"] - ts[0]["frame_position"]
        e = (dfp / float(RATE)) / (dts / float(NS)) - 1
        value = "%.1f ppm, %.3f s per hour over %.0f s" % (e * 1e6, e * 3600, dts / NS)
        return (PASS if abs(e * 3600) <= 1 else FAIL), value

    underruns = underruns_row()  # Continuity's emulator correction is trusted only with Underruns Pass.
    fns = [window_row, heard_row, route_row, volume_row, survival_row, continuity_row, lambda: underruns, hardening_row, system_clock_row, audio_clock_row]
    rows = []
    for name, fn in zip(ROWS, fns):
        result, value = fn()
        if b_problem and result == PASS and name in ("Continuity", "Volume", "System clock"):
            result, value = CCY, value + ", " + b_problem
        rows.append((name, result, value))
    results = [r for _, r, _ in rows]
    if FAIL in results:
        run, code = FAIL, 1
    elif all(r == PASS for r in results):
        run, code = PASS, 0
    else:
        run, code = CCY, 2
    return Reading(rows, notes, code, run)


# ---------------------------------------------------------------- the sample command


def parse_status(out):
    """The status row from `adb shell content query` ("Row: 0 state=playing, run_id=..., ...")."""
    line = next((x for x in out.replace("\r", "").splitlines() if x.startswith("Row:")), None)
    if line is None:
        raise ValueError("no status row in the content query output")
    body = line.split(" ", 2)[2] if line.count(" ") >= 2 else ""
    status = {}
    for part in body.split(", "):
        key, sep, value = part.partition("=")
        if not sep:
            raise ValueError("status column without a value: %r" % part)
        status[key.strip()] = int(value) if key.strip() in STATUS_INTS else value.strip()
    return status


def adb(flag, *args):
    return subprocess.run(["adb", flag] + list(args), check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, timeout=60).stdout


def take_sample(target, out):
    # An existing --out is refused before any adb call, so a typo cannot overwrite sample A and a
    # failed retry cannot leave an older file to be read. The file is written only at the end.
    if os.path.lexists(out):
        raise FileExistsError("%s already exists; give a new --out" % out)
    flag = "-d" if target == "device" else "-e"
    before = time.clock_gettime_ns(time.CLOCK_MONOTONIC_RAW)
    uptime = adb(flag, "shell", "cat", "/proc/uptime")
    after = time.clock_gettime_ns(time.CLOCK_MONOTONIC_RAW)
    status = parse_status(adb(flag, "shell", "content", "query", "--uri", STATUS_URI))
    data = {"target": target, "mac_before_ns": before, "uptime_s": float(uptime.split()[0]), "mac_after_ns": after, "status": status}
    with open(out, "x") as f:
        f.write(json.dumps(data) + "\n")
    for key in ("state", "run_id", "pid", "frames_rendered", "fgs_type"):
        print("%s=%s" % (key, status.get(key)))


# ---------------------------------------------------------------- main


class Args(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage(sys.stderr)
        sys.stderr.write("trial_read: %s\n" % message)
        sys.exit(USAGE)


def read_text(path):
    if path is None:
        return None
    try:
        with open(path) as f:
            return f.read()
    except (OSError, UnicodeDecodeError):
        return None


def read_json(path):
    text = read_text(path)
    if text is None:
        return None
    try:
        data = json.loads(text)
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def main(argv):
    ap = Args(prog="trial_read")
    sub = ap.add_subparsers(dest="cmd")
    s = sub.add_parser("sample")
    s.add_argument("--target", choices=["device", "emulator"], required=True)
    s.add_argument("--out", required=True)
    r = sub.add_parser("read")
    r.add_argument("--export", required=True)
    r.add_argument("--sample-a", required=True)
    r.add_argument("--sample-b", required=True)
    r.add_argument("--min-window", type=int, default=DEFAULT_MIN_WINDOW)
    r.add_argument("--heard-before", choices=["yes", "no"])
    r.add_argument("--heard-after", choices=["yes", "no"])
    r.add_argument("--crash-before", required=True)
    r.add_argument("--crash-after", required=True)
    r.add_argument("--dumpsys-audio-before")
    r.add_argument("--dumpsys-audio")
    # Subparsers inherit the parent's class only from Python 3.11; make every error exit 3.
    for p in (s, r):
        p.error = ap.error
    args = ap.parse_args(argv)
    if args.cmd == "sample":
        try:
            take_sample(args.target, args.out)
        except (OSError, subprocess.SubprocessError, ValueError, IndexError) as e:
            sys.stderr.write("trial_read: sample failed: %s\n" % e)
            return USAGE
        return 0
    if args.cmd != "read":
        ap.error("choose sample or read")
    reading = evaluate(
        export_text=read_text(args.export),
        sample_a=read_json(args.sample_a),
        sample_b=read_json(args.sample_b),
        heard_before=args.heard_before,
        heard_after=args.heard_after,
        crash_before=read_text(args.crash_before),
        crash_after=read_text(args.crash_after),
        dumpsys=read_text(args.dumpsys_audio),
        min_window=args.min_window,
        dumpsys_before=read_text(args.dumpsys_audio_before),
    )
    out = sys.stderr if reading.code == USAGE else sys.stdout
    for line in reading.lines():
        out.write(line + "\n")
    return reading.code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
