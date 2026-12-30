"""Trial reader for the early device check (trial.md sections 3.6, 3.8 and 4). Standard library only.

    python3 -I trial_read.py sample --target device|emulator --out <file>
    python3 -I trial_read.py read --export <file> --sample-a <file> --sample-b <file>
        [--min-window <s>] [--heard-before yes|no] [--heard-after yes|no]
        --crash-before <file> --crash-after <file> [--dumpsys-audio <file>]

`read` prints the 10 result rows of trial.md section 4 and a RUN line, and exits 0 (Pass),
1 (Fail) or 2 (Can't check yet). It exits 3 with no RUN line on a usage error, including a
--min-window below 3 600 s when the samples are not both from the emulator. `sample` writes
only its --out file.
"""

import argparse
import json
import math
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


def evaluate(export_text, sample_a, sample_b, heard_before, heard_after, crash_before, crash_after, dumpsys, min_window=DEFAULT_MIN_WINDOW):
    a = sample_a if sample_a is not None and valid_sample(sample_a) else None
    b = sample_b if sample_b is not None and valid_sample(sample_b) else None
    if min_window < DEFAULT_MIN_WINDOW and not (a and b and a.get("target") == "emulator" and b.get("target") == "emulator"):
        return Reading([], ["--min-window below %d s needs two emulator samples" % DEFAULT_MIN_WINDOW], USAGE, None)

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
    win = Window(recs, t_a) if trusted else None
    cov = win.coverage() if win is not None and win.found else False
    no_cov = FAIL if same_pid else CCY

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
        before = [r for r in recs if r.get("k") == "state_sample" and r["t"] < win.w0]
        v = num(before[-1], "music_volume") if before else None
        if v is None or v <= 0:
            return CCY, "volume before W0 %s" % v
        changed = sum(1 for r in win.samples("state_sample") if r.get("music_volume") != v)
        after = next((r for r in recs if r.get("k") == "state_sample" and t_b is not None and r["t"] >= t_b), None)
        at_b = after.get("music_volume") if after else None
        value = "v=%d, other values in window %d, at sample B %s" % (v, changed, at_b)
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
            bad = sum(1 for r in win.samples("state_sample") if r.get("foreground") != 1 or r.get("fgs_type") != FGS_MEDIA_PLAYBACK or r.get("playing") != 1)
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
        value = "%d samples, %d with delta above 0, %d failed reads, largest gap %.1f s" % (len(u), delta, failed, gap / NS)
        if delta or (gap > 2 * NS and same_pid):
            return FAIL, value
        if not cov:
            return no_cov, value + ", samples do not cover the window"
        if failed or gap > 2 * NS:
            return CCY, value
        return PASS, value

    def hardening_row():
        if not trusted:
            return CCY, "export not usable"
        dev = next((r for r in recs if r.get("k") == "device"), None)
        sdk = num(dev, "sdk") if dev else None
        if sdk is None:
            return CCY, "no device record"
        if sdk < 37:
            return PASS, "n/a (SDK %d)" % sdk
        if not dumpsys or not dumpsys.strip():
            return CCY, "SDK %d, dumpsys audio file missing or empty" % sdk
        hits = sum(1 for x in dumpsys.splitlines() if "AudioHardening" in x and PKG in x)
        value = "SDK %d, %d dumpsys lines, %d AudioHardening lines name the package" % (sdk, line_count(dumpsys), hits)
        return (FAIL if hits else PASS), value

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

    emulator = bool(a and b and a.get("target") == "emulator" and b.get("target") == "emulator")
    underruns = underruns_row()  # Continuity's emulator correction is trusted only with Underruns Pass.
    fns = [window_row, heard_row, route_row, volume_row, survival_row, continuity_row, lambda: underruns, hardening_row, system_clock_row, audio_clock_row]
    rows = []
    for name, fn in zip(ROWS, fns):
        result, value = fn()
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
    flag = "-d" if target == "device" else "-e"
    before = time.clock_gettime_ns(time.CLOCK_MONOTONIC_RAW)
    uptime = adb(flag, "shell", "cat", "/proc/uptime")
    after = time.clock_gettime_ns(time.CLOCK_MONOTONIC_RAW)
    status = parse_status(adb(flag, "shell", "content", "query", "--uri", STATUS_URI))
    data = {"target": target, "mac_before_ns": before, "uptime_s": float(uptime.split()[0]), "mac_after_ns": after, "status": status}
    with open(out, "w") as f:
        json.dump(data, f)
        f.write("\n")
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
    )
    out = sys.stderr if reading.code == USAGE else sys.stdout
    for line in reading.lines():
        out.write(line + "\n")
    return reading.code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
