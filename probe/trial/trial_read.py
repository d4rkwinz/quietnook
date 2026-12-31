"""Trial reader for the early device check (trial.md sections 3, 4 and 5). Standard library only.

    python3 -I trial_read.py sample (--transport <id> | --target emulator) --out <file>
    python3 -I trial_read.py pick --model <model> --sdk <sdk> [--transport <id> --record <file> | --compare <file>]
    python3 -I trial_read.py dump --transport <id> --out <file> [--pid <pid>]
    python3 -I trial_read.py read --export <file> --sample-a <file> --sample-b <file>
        [--min-window <s>] --crash-before <file> --crash-after <file>
        [--dumpsys-audio-before <file> --dumpsys-audio <file>]
        [--heard-before yes|no] [--heard-after yes|no] [--heard-min20 yes|no] [--heard-min40 yes|no]
        [--hand-mute-seen yes|no]
    python3 -I trial_read.py inspect --export <file> --sample-a <file> --sample-b <file>
        --crash-before <file> --crash-after <file> --dumpsys-audio-before <file> --dumpsys-audio <file>

`pick` finds the one USB phone (or takes --transport), checks its model and SDK and prints its
transport id. With --record it also writes the probe's install time, the boot count and the uptime
to a new file; with --compare it stops when the phone got another install or restarted since that
record. `sample` reads the probe's status from the device of --transport (or from the one emulator)
into --out. `dump` writes a filtered `dumpsys audio` to --out: the read sections only, with counts
of the lines it dropped; with --pid it keeps the details of that process's players. `sample` and
`dump` refuse an --out that already exists and leave no file when they fail.

`read` prints the 10 result rows of trial.md section 4 and a RUN line, and exits 0 (Pass),
1 (Fail) or 2 (Can't check yet). It exits 3 with no RUN line on a usage error, including a
--min-window below 3 600 s when the run is not proven to be on the emulator. `inspect` is the tool
check of trial.md 3.1b: it lists which files it can read, prints the trace report of the filtered
dumps and judges nothing; it never prints a result row or a RUN line, and exits 0 (all readable)
or 2. Every command exits 3 on Ctrl-C, with the kind of stop only.
"""

import argparse
import datetime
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
# A complete Android 17 `dumpsys audio` prints the hardening log and, near its end, the native state
# (read in real qn-probe-37 dumps and in AudioService.java of android-17.0.0_r2).
DUMPSYS_HEADINGS = ("## Hardening enforcement", "# Native state caching")
# The record kinds of the engine's export schema (ExportSchema.kt).
EXPORT_KINDS = ("device", "run_start", "prev_exit", "service", "screen", "power", "route", "play", "stop", "command_applied",
                "command_refused", "play_refused_background", "track", "render_stats", "write_short", "loop_ended",
                "underrun_sample", "state_sample", "timestamp", "device_sample", "events_dropped")
PLAYERS_HEADING = "players:"
ACTIVITY_HEADING = "### Playback activity"
HARDENING_LOG_EVENTS = 50  # AudioService keeps the last 50 hardening lines; the oldest goes first
# The three line forms of the hardening log; "would be" marks a step Android only reports.
HARDENING_FORM = re.compile(
    r"AudioHardening (?:background playback (would be )?muted|volume control for api \S+ (would be )?ignored"
    r"|focus request for req \S+ (would be )?ignored) for (\S+) \((\d+)\)")
PLAYER_LINE = re.compile(r"AudioPlaybackConfiguration piid:(\d+) .*?\bu/pid:(\d+)/(\d+) ")
NEW_PLAYER = re.compile(r"\bnew player piid:(\d+) uid/pid:(\d+)/(\d+) ")
MUTE_EVENT = re.compile(r"\bplayer piid:(\d+) event:muted updated source:(.*)$")
CALL_MUTE = re.compile(r"\bcall: muting piid:(\d+)\b")
BAN = re.compile(r"(?<!un)banning uid:(\d+)\b")
# Android refuses the start of a player whose uid is banned and logs it in the playback activity log.
REFUSED_START = re.compile(r"\bnot starting piid:(\d+), is banned\b")
MUTED_STATE = re.compile(r"\bmutedState:(.*?)(?:\s+FormatInfo|$)")
UNMUTE = re.compile(r"\bcall: unmuting piid:\d+")
# The list of banned uids under the players (Android pauses the players of a banned uid). Android
# logs "banning uid:" only in debug builds; a normal phone shows a ban in this list and, when a
# player of that uid tries to start, in a "not starting piid:<n>, is banned" line (REFUSED_START).
BANNED_HEADING = "banned uids:"
# The dump's own time near its top (java.util.Date: "Wed Dec 30 20:25:23 GMT+07:00 2026") and the
# time of a playback activity line ("12-30 20:23:59:845 ..."), both in the phone's local time.
CURRENT_TIME = re.compile(r"Current time: [A-Z][a-z]{2} ([A-Z][a-z]{2}) +(\d{1,2}) (\d{2}):(\d{2}):(\d{2}) \S+ (\d{4})")
LOG_TIME = re.compile(r"(\d{2})-(\d{2}) (\d{2}):(\d{2}):(\d{2}):(\d{3}) ")
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
DUMP_AFTER_W1_SLACK_S = 2  # the dump after the run must come at or after W1, less 2 s (whole seconds in Current time)
# The reader never prints text from a dump: a reason gives the file, the section, the line number
# and the kind of problem, so the Owner looks at that line on the Mac and decides what to share.
CONTROL = re.compile("[\x00-\x1f\x7f-\x9f\u2028\u2029]")


def clean(x):
    """A line as the reader prints it: each control character reads ?, so no value can start a line."""
    return CONTROL.sub("?", x)



class Reading(object):
    def __init__(self, rows, notes, code, run):
        self.rows = rows  # [(name, result, value)]
        self.notes = notes
        self.code = code
        self.run = run

    def lines(self):
        out = [clean(x) for x in self.notes]
        for name, result, value in self.rows:
            out.append(clean("%-13s %-16s %s" % (name + ":", result, value)))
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


class Dump(object):
    """What the reader takes from one `dumpsys audio` file, or why it cannot read it (`problem`).

    hardening: the lines of the hardening log, and at_hardening their line numbers; players:
    (piid, uid, pid, line, line number) listed under players:; activity and at_activity: the
    lines of the playback activity log and their line numbers; banned: the banned uids; now: the
    dump's Current time, or None. A form the reader does not know is a problem, never an empty
    section. A problem names a line by its number, never by its text.
    """

    def __init__(self, text):
        self.problem = None
        self.hardening, self.players, self.activity, self.banned = [], [], [], []
        self.at_hardening, self.at_activity = [], []
        self.now = None
        if not text or not text.strip():
            self.problem = "missing or empty"
            return
        # Lines end at "\n" only, as `sed -n '<n>p'` counts them, so a reason's line number is the
        # line sed prints (splitlines() would also end a line at a form feed, U+2028 and others).
        lines = [x.rstrip() for x in text.replace("\r", "").split("\n")]
        # read_dump() keeps a byte that is not UTF-8 as a lone surrogate, so it can be found here.
        bad = next((i for i, x in enumerate(lines) if any("\udc80" <= ch <= "\udcff" for ch in x)), None)
        if bad is not None:
            self.problem = "not UTF-8 text (line %d)" % (bad + 1)
            return
        if any("DUMP TIMEOUT" in x for x in lines):
            self.problem = "cut short (DUMP TIMEOUT)"
            return
        at = {}
        for h in DUMPSYS_HEADINGS + (PLAYERS_HEADING, ACTIVITY_HEADING):
            found = [i for i, x in enumerate(lines) if x.strip() == h]
            if len(found) != 1:
                self.problem = "cannot read this form: the heading %r is there %d times, not once" % (h, len(found))
                return
            at[h] = found[0]
        if not at[DUMPSYS_HEADINGS[0]] < at[DUMPSYS_HEADINGS[1]]:
            self.problem = "cannot read this form: %r is not before %r" % DUMPSYS_HEADINGS
            return

        def section(i):
            """The lines after heading i up to a blank line or a heading, with their line numbers (from 1)."""
            out = []
            for n, x in enumerate(lines[i + 1:], i + 2):
                if not x.strip() or x.lstrip().startswith("#"):
                    break
                out.append((n, x.strip()))
            return out

        h = section(at[DUMPSYS_HEADINGS[0]])
        self.at_hardening, self.hardening = [n for n, _ in h], [x for _, x in h]
        a = section(at[ACTIVITY_HEADING])
        self.at_activity, self.activity = [n for n, _ in a], [x for _, x in a]
        for n, x in section(at[PLAYERS_HEADING]):
            m = PLAYER_LINE.search(x)
            if m is None:
                self.problem = "cannot read this form: line %d under players: is not a player line the reader knows" % n
                return
            self.players.append((int(m.group(1)), int(m.group(2)), int(m.group(3)), x, n))
        # banned uids: the uids follow on the heading line or on the next lines, up to the next heading.
        found = [i for i, x in enumerate(lines) if x.strip().startswith(BANNED_HEADING)]
        if len(found) != 1:
            self.problem = "cannot read this form: the heading %r is there %d times, not once" % (BANNED_HEADING, len(found))
            return
        held = [(found[0] + 1, lines[found[0]].strip()[len(BANNED_HEADING):])]
        for n, x in enumerate(lines[found[0] + 1:], found[0] + 2):
            if x.strip() and not re.fullmatch(r"[\d\s]+", x):
                if not (x.endswith(":") or x.lstrip().startswith("#")):  # only a heading may end the uids
                    self.problem = "cannot read this form: line %d, after the banned uids list, is not a heading" % n
                    return
                break
            held.append((n, x))
        for n, x in held:
            for token in x.split():
                if not token.isdigit():
                    self.problem = "cannot read this form: line %d of the banned uids list holds something other than numbers" % n
                    return
                self.banned.append(int(token))
        # Current time: read here, judged by the Hardening row (a missing time cannot read Pass there).
        times = [x.strip() for x in lines if x.strip().startswith("Current time:")]
        m = CURRENT_TIME.fullmatch(times[0]) if len(times) == 1 else None
        if m and m.group(1) in MONTHS:
            try:
                self.now = datetime.datetime(int(m.group(6)), MONTHS.index(m.group(1)) + 1, int(m.group(2)), int(m.group(3)), int(m.group(4)), int(m.group(5)))
            except ValueError:
                self.now = None

    def log_time(self, x):
        """The time of a playback activity line, in the year of the dump's Current time, or None."""
        m = LOG_TIME.match(x)
        if m is None or self.now is None:
            return None
        mo, d, h, mi, s, ms = (int(g) for g in m.groups())
        try:
            t = datetime.datetime(self.now.year, mo, d, h, mi, s, ms * 1000)
            if t > self.now + datetime.timedelta(days=1):  # a line of December in a dump of January
                t = t.replace(year=self.now.year - 1)
        except ValueError:
            return None
        return t


class DumpPair(object):
    """The dump before the install and the dump after the run, read for the run's process `pid`.

    problem: why the pair cannot be read at all. Otherwise acted, reported and muted hold the lines
    of the run, and unread holds (line number, what it is) of each line of the run the reader cannot
    read; waits holds, in order, why Hardening cannot read Pass when nothing of the
    run is muted; elapsed is the time in seconds from the start of the run's listed player to the
    dump after the run (both in the dump's local time), or None.
    """

    def __init__(self, before_text, after_text, pid):
        self.after, self.before = Dump(after_text), Dump(before_text)
        self.problem = None
        self.mine, self.piids, self.uids, self.old = [], set(), set(), set()
        self.acted, self.reported, self.unread, self.muted, self.waits = [], [], [], [], []
        self.others = 0  # new hardening lines of other apps in a form the reader does not know: counted, not read
        self.elapsed = None
        if self.after.problem:
            self.problem = "dumpsys audio file after the run: %s" % self.after.problem
        elif self.before.problem:
            self.problem = "dumpsys audio file before the install: %s" % self.before.problem
        elif after_text.replace("\r", "").strip() == before_text.replace("\r", "").strip():
            self.problem = "the two dumpsys audio files are identical"
        elif pid is None:
            self.problem = "sample A missing: the run's process is unknown"
        if self.problem:
            return
        after, before = self.after, self.before
        # The run's players: u/pid with sample A's PID under players:, and the "new player" lines
        # of that PID in the playback activity log (a player released before the dump).
        mine = [p for p in after.players if p[2] == pid]
        begun = [(m, x) for m, x in ((NEW_PLAYER.search(x), x) for x in after.activity) if m and int(m.group(3)) == pid]
        uids = set(p[1] for p in mine) | set(int(m.group(2)) for m, _ in begun)
        piids = set(p[0] for p in mine) | set(int(m.group(1)) for m, _ in begun)
        self.mine, self.uids, self.piids = mine, uids, piids
        # Every piid tied to a player in either dump, and the highest piid of the dump before the
        # install: Android numbers players upwards, so a piid at or below it is not the run's.
        new_piids = [int(m.group(1)) for d in (after, before) for m in (NEW_PLAYER.search(x) for x in d.activity) if m]
        known = set(p[0] for d in (after, before) for p in d.players) | set(new_piids)
        before_piids = [p[0] for p in before.players] + [int(m.group(1)) for m in (NEW_PLAYER.search(x) for x in before.activity) if m]
        before_max = max(before_piids) if before_piids else None
        # Hardening log: only lines the dump before the install did not hold count (each carries
        # its own time to the millisecond). A line is the run's when it names the package or the
        # run's uid; "would be" lines report a step Android did not take, the others it took.
        # A line in a form the reader does not know is the run's when it holds the package or the
        # run's uid as a whole number, in any notation; lines of other apps are counted only.
        old = self.old = set(before.hardening)
        for n, x in ((n, x) for n, x in zip(after.at_hardening, after.hardening) if x not in old):
            m = HARDENING_FORM.search(x)
            if m is None:
                if PKG in x or any(re.search(r"(?<![0-9])%d(?![0-9])" % u, x) for u in uids):
                    self.unread.append((n, "a hardening log line of the run in a form the reader does not know"))
                else:
                    self.others += 1
                continue
            if m.group(4) != PKG and int(m.group(5)) not in uids:
                continue
            (self.reported if (m.group(1) or m.group(2) or m.group(3)) else self.acted).append(x)
        # The run's player line under players: shows its mute state now ("mutedState:none" when
        # it plays unmuted). The playback activity log shows every mute of the run's players,
        # from any source, with or without a hardening line; "source:none" and "call: unmuting"
        # are unmutes. The banned uids list shows a ban of the run's uid, and "not starting piid:<n>,
        # is banned" a start of the run's player that Android refused.
        for p in mine:
            m = MUTED_STATE.search(p[3])
            state = m.group(1).split() if m else []
            if not state:
                self.unread.append((p[4], "the run's player line under players: without a mute state the reader can read"))
            elif state != ["none"]:
                self.muted.append(p[3])
        for n, x in zip(after.at_activity, after.activity):
            m = MUTE_EVENT.search(x)
            if m and int(m.group(1)) in piids:
                src = m.group(2).split()
                if not src:
                    self.unread.append((n, "a mute event of the run's player without a source"))
                elif src != ["none"]:
                    self.muted.append(x)
                continue
            c, b, s = CALL_MUTE.search(x), BAN.search(x), REFUSED_START.search(x)
            if (c and int(c.group(1)) in piids) or (b and int(b.group(1)) in uids) or (s and int(s.group(1)) in piids):
                self.muted.append(x)
            elif s and int(s.group(1)) not in known and (before_max is None or int(s.group(1)) > before_max):
                self.unread.append((n, "a refused start of a banned player that no player line ties to an app, which may be the run's"))
            elif ("mut" in x or "banned" in x) and not UNMUTE.search(x) and any(re.search(r"\bpiid:%d\b" % q, x) for q in piids):
                self.unread.append((n, "a playback activity line about a mute or a ban of the run's player in a form the reader does not know"))
        for u in sorted(uids & set(after.banned)):
            self.muted.append("banned uids: %d" % u)
        # Each file must be of its moment: the dump after the run (3.9, before Stop) lists the
        # run's own player; the dump before the install shows nothing of that PID.
        if not mine:
            self.waits.append("the dump after the run lists no player of the run's process: wrong file, or taken after Stop")
        if any(p[2] == pid for p in before.players) or any(m and int(m.group(3)) == pid for m in (NEW_PLAYER.search(x) for x in before.activity)):
            self.waits.append("the dump before the install already shows pid %d: the two files may be swapped" % pid)
        if self.unread:
            self.waits.append("cannot read %d line(s) of the run in the dump after the run, first: line %d, %s" % ((len(self.unread),) + self.unread[0]))
        # The hardening log holds 50 lines, oldest out first: a full log that shares no line with
        # the dump before the install may have pushed out lines of the run.
        if len(after.hardening) >= HARDENING_LOG_EVENTS and not (set(after.hardening) & old):
            self.waits.append("the hardening log is full (%d lines) and shares no line with the dump before the install: lines of the run may have been pushed out" % HARDENING_LOG_EVENTS)
        # The playback activity log holds 100 events, oldest out first: while it still holds the
        # "new player" line of each listed player, no later event of that player was pushed out.
        lost = sorted(p[0] for p in mine if p[0] not in set(int(m.group(1)) for m, _ in begun))
        if lost:
            self.waits.append("the playback activity log no longer holds the start of player %s: events of the run may have been pushed out" % ",".join(str(q) for q in lost))
        # The time from the start of the run's listed player (the latest, if several) to the dump.
        if mine and not lost:
            listed = set(p[0] for p in mine)
            starts = [after.log_time(x) for m, x in begun if int(m.group(1)) in listed]
            if after.now is None:
                self.waits.append("the dump after the run has no Current time line the reader can read")
            elif not starts or None in starts:
                self.waits.append("cannot read the time of the start of the run's player")
            else:
                self.elapsed = (after.now - max(starts)).total_seconds()


# ---------------------------------------------------------------- Android 15: the filtered dump (format 1)
#
# `dump` runs `dumpsys audio` on the phone and writes only this filtered file; the raw text is never
# saved. A kept line is matched in full and rebuilt from its matched parts, so no text of the dump is
# copied: another process keeps only its numbers, the run's player its state and mute words. Every
# other line of a read section is dropped and counted. The forms are those of AOSP android-15.0.0_r1
# (the early form, which qn-probe-35 prints) and android-15.0.0_r36 (the late form):
# PlaybackActivityMonitor.java dump() and its events, AudioPlaybackConfiguration.java toString(),
# FadeOutManager.java FadedOutApp.dump() and HardeningEnforcer.java.

FILTERED_MAGIC = "QN filtered dumpsys audio 1"
A15_HARDENING = "Events log: Hardening enforcement"
A15_PLAYERS = "  players:"
A15_BANNED = "  banned uids:"
A15_ACTIVITY = "Events log: playback activity as reported through PlayerBase"
A15_END = "  allowed capture policies:"
A15_FADED = "  faded out players piids:"
A15_CALLRING = "  muted player piids due to call/ring:"
A15_AWAITING = "  muted players (piids) awaiting device connection:"
# The read sections, in the order the filtered file writes them, with their headings there.
SECTIONS = ("hardening", "players", "faded", "callring", "banned", "awaiting", "activity")
SECTION_HEADING = {
    "hardening": A15_HARDENING, "players": A15_PLAYERS.strip(), "faded": A15_FADED.strip(), "callring": A15_CALLRING.strip(),
    "banned": A15_BANNED.strip(), "awaiting": A15_AWAITING.strip(), "activity": A15_ACTIVITY,
}
LISTS = ("faded", "callring", "banned", "awaiting")
# Mute words: AudioPlaybackConfiguration.toString() (mutedState) and PlaybackActivityMonitor
# PlayerEvent (source); early r1, late r36.
MUTE_WORDS = frozenset(("none", "master", "masterMute", "streamVolume", "streamMute", "appOps", "clientVolume", "volumeShaper",
                        "opPlayAudio", "portVolume", "opControlAudio"))
UNKNOWN_WORD = "(unknown)"
RUN_EVENTS = ("started", "paused", "stopped", "idle", "released")
T = r"(\d{2}-\d{2} \d{2}:\d{2}:\d{2}:\d{3}) "  # an event log line's own time
RAW_FOCUS = re.compile(T + r"Focus request DENIED for uid:(\d+) clientId:.* req:-?\d+ procState:-?\d+")
RAW_PLAYER = re.compile(r"(?:\(not logged\))?  AudioPlaybackConfiguration piid:(\d+) (deviceId:-?\d+|deviceIds:\[[-\d, ]*\]) type:.*? "
                        r"u/pid:(\d+)/(\d+) state:([a-z]+) attr:.* sessionId:-?\d+ mutedState:((?:\S+ )+) FormatInfo\{[^{}]*\}")
RAW_FADED = re.compile(r"\t uid:(\d+) piids:((?:piid: \d+ Volume shaper: .*)?)")
RAW_NEW_PLAYER = re.compile(T + r"new player piid:(\d+) uid/pid:(\d+)/(\d+) (?:package:\S* )?type:.* attr:.* session:-?\d+")
RAW_MUTED = re.compile(T + r"player piid:(\d+) event:muted updated source:((?:\S+ )+)")
RAW_EVENT = re.compile(T + r"player piid:(\d+) event:(started|paused|stopped|idle|released|device updated(?: deviceId:-?\d+)?)")
RAW_FADE_OUT = re.compile(T + r"fading out player piid:(\d+) uid/pid:(\d+)/(\d+) .*")
# Event lines rebuilt from their time and numbers only (PlaybackActivityMonitor.java).
RAW_SIMPLE = [
    (re.compile(T + r"call: muting piid:(\d+) uid:(\d+)"), "call: muting piid:%s uid:%s"),
    (re.compile(T + r"call: unmuting piid:(\d+)"), "call: unmuting piid:%s"),
    (re.compile(T + r"not starting piid:(\d+), is banned"), "not starting piid:%s, is banned"),
    (re.compile(T + r"banning uid:(\d+)"), "banning uid:%s"),
    (re.compile(T + r"unbanning uid:(\d+)"), "unbanning uid:%s"),
    (re.compile(T + r"releasing player piid:(\d+), uid:(\d+)"), "releasing player piid:%s, uid:%s"),
]
PHONE_TIME = re.compile(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}")
WHOLE_NUMBER = re.compile(r"(?<![0-9])[0-9]+(?![0-9])")
ABOUT_A_MUTE = ("mut", "ban", "fad")


def mute_words(raw):
    """The words of a mutedState or a source, a word in neither Android 15 list written as (unknown)."""
    return [w if w in MUTE_WORDS else UNKNOWN_WORD for w in raw.split()]


class Filtered(object):
    """The filtered text of one raw Android 15 `dumpsys audio`, and the summary `dump` prints."""

    def __init__(self, text, phone_time, pid):
        lines = (text or "").replace("\r", "").split("\n")
        self.headings = self.find_headings(lines)
        self.form = "unknown"
        self.phone_time = phone_time if self.readable_time(phone_time) else None
        self.kept = dict((s, []) for s in SECTIONS)
        self.counts = dict((s, [0, 0, 0, 0]) for s in SECTIONS)  # dropped, of the run, about a mute, unread
        self.outside = 0
        self.unknown_why = None
        if self.headings is None:
            self.unknown_why = self.heading_report(lines)
            return
        at = self.headings
        spans = {}
        for s, i in at.items():
            if s != "end":  # the end marker's section (the allowed capture policies) is not read
                spans[s] = self.section(lines, i, s in ("callring", "banned", "awaiting"))
        for s in SECTIONS:
            spans.setdefault(s, [])
        in_section = set(n for span in spans.values() for n in span) | set(at.values())
        # The activity log ends at its first blank line. AOSP prints the end marker right after it; any
        # other line there may be more of the log, hidden behind a blank line: the section is unread.
        act = spans["activity"]
        after_act = next((n for n in range((act[-1] if act else at["activity"]) + 1, len(lines)) if lines[n].strip()), None)
        if after_act != at["end"]:
            self.counts["activity"][3] += 1
        # The run's numbers: --pid, and the uids and piids of the lines that hold it.
        players = [(n, RAW_PLAYER.fullmatch(lines[n])) for n in spans["players"]]
        news = [RAW_NEW_PLAYER.fullmatch(lines[n]) for n in spans["activity"]]
        self.run_piids, self.run_uids = set(), set()
        if pid is not None:
            for _, m in players:
                if m and int(m.group(4)) == pid:
                    self.run_piids.add(int(m.group(1)))
                    self.run_uids.add(int(m.group(3)))
            for m in news:
                if m and int(m.group(4)) == pid:
                    self.run_piids.add(int(m.group(2)))
                    self.run_uids.add(int(m.group(3)))
        self.run_ids = (set([pid]) if pid is not None else set()) | self.run_uids  # the hardening log's numbers of an app
        self.run_numbers = self.run_ids | self.run_piids
        forms = [m.group(2) for _, m in players if m]
        self.form = "android15" if not forms else ("late" if forms[0].startswith("deviceIds:") else "early")
        for n, x in enumerate(lines):
            if x.strip() and n not in in_section:
                self.outside += 1
        self.read_hardening(lines, spans["hardening"])
        self.read_players(lines, players, pid)
        self.read_faded(lines, spans["faded"])
        for s in ("callring", "banned", "awaiting"):
            self.read_list(lines, s, at.get(s), spans[s])
        self.read_activity(lines, spans["activity"])

    @staticmethod
    def readable_time(t):
        if not isinstance(t, str) or not PHONE_TIME.fullmatch(t):
            return False
        try:
            datetime.datetime.strptime(t, "%Y-%m-%d %H:%M:%S")
        except ValueError:
            return False
        return True

    @staticmethod
    def find_headings(lines):
        """The line of each heading, or None when the dump is in no Android 15 form."""
        if any("DUMP TIMEOUT" in x for x in lines) or any(x.strip() == "## Hardening enforcement" for x in lines):
            return None
        exact = {"hardening": A15_HARDENING, "players": A15_PLAYERS, "faded": A15_FADED, "activity": A15_ACTIVITY, "end": A15_END}
        start = {"callring": A15_CALLRING, "banned": A15_BANNED, "awaiting": A15_AWAITING}
        at = {}
        for s, h in list(exact.items()) + list(start.items()):
            found = [n for n, x in enumerate(lines) if (x.rstrip() == h if s in exact else x.startswith(h))]
            if len(found) > 1:
                return None
            at[s] = found[0] if found else None
        order = ["hardening", "players", "banned", "activity", "end"]
        if any(at[s] is None for s in order) or not all(at[a] < at[b] for a, b in zip(order, order[1:])):
            return None
        for s in ("faded", "callring", "awaiting"):  # read where they are, between players: and the activity log
            if at[s] is not None and not at["players"] < at[s] < at["activity"]:
                return None
        return dict((s, n) for s, n in at.items() if n is not None)

    @staticmethod
    def heading_report(lines):
        """For a dump in no Android 15 form: how often each heading was found, in fixed words and numbers only."""
        found = {}
        for s, h in (("hardening", A15_HARDENING), ("players", A15_PLAYERS), ("banned", A15_BANNED), ("activity", A15_ACTIVITY), ("end", A15_END),
                     ("faded", A15_FADED), ("call/ring", A15_CALLRING), ("awaiting", A15_AWAITING)):
            found[s] = [n for n, x in enumerate(lines) if (x.startswith(h) if s in ("banned", "call/ring", "awaiting") else x.rstrip() == h)]
        five = ("hardening", "players", "banned", "activity", "end")
        out = ["%s %d" % (s, len(found[s])) for s in five]
        if all(len(found[s]) == 1 for s in five):
            at = [found[s][0] for s in five]
            out.append("order of the five %s" % ("wrong" if at != sorted(at) else "right"))
        out.extend("%s %d" % (s, len(found[s])) for s in ("faded", "call/ring", "awaiting"))
        out.append("Android 17 heading %d" % sum(1 for x in lines if x.strip() == "## Hardening enforcement"))
        out.append("DUMP TIMEOUT %d" % sum(1 for x in lines if "DUMP TIMEOUT" in x))
        return "headings found: " + ", ".join(out)

    @staticmethod
    def section(lines, i, with_heading):
        """The line numbers of a read section: from heading i (included for the lists) to the first blank line."""
        out = [i] if with_heading else []
        for n in range(i + 1, len(lines)):
            if not lines[n].strip():
                break
            out.append(n)
        return out

    def drop(self, s, x, unread=False):
        c = self.counts[s]
        c[0] += 1
        body = x[LOG_TIME.match(x).end():] if LOG_TIME.match(x) else x
        # The hardening log names apps by package, uid and pid, never by player: a piid there is a
        # chance number of another app (api 103 of another app beside run piid 103).
        numbers = self.run_ids if s == "hardening" else self.run_numbers
        mine = PKG in body or any(int(v) in numbers for v in WHOLE_NUMBER.findall(body))
        if mine:
            c[1] += 1
            if any(w in body.lower() for w in ABOUT_A_MUTE):
                c[2] += 1
        if unread:
            c[3] += 1
        return mine

    def read_hardening(self, lines, span):
        for n in span:
            m = RAW_FOCUS.fullmatch(lines[n])
            if m:
                self.kept["hardening"].append("%s focus denied uid:%s%s" % (m.group(1), m.group(2), " (run)" if int(m.group(2)) in self.run_uids else ""))
            else:
                mine = self.drop("hardening", lines[n])
                at = LOG_TIME.match(lines[n])
                self.kept["hardening"].append("%s line in another form%s" % (lines[n][:at.end() - 1] if at else "no time", " (run)" if mine else ""))

    def read_players(self, lines, players, pid):
        for n, m in players:
            if m is None:
                self.drop("players", lines[n], unread=True)
            elif pid is not None and int(m.group(4)) == pid:
                self.kept["players"].append("AudioPlaybackConfiguration piid:%s u/pid:%s/%s state:%s mutedState:%s" % (
                    m.group(1), m.group(3), m.group(4), m.group(5), " ".join(mute_words(m.group(6)))))
            else:
                self.kept["players"].append("AudioPlaybackConfiguration piid:%s u/pid:%s/%s" % (m.group(1), m.group(3), m.group(4)))

    def read_faded(self, lines, span):
        if self.headings.get("faded") is None:
            self.counts["faded"][3] += 1  # the list is not there: whether the run is in it cannot be read
            return
        for n in span:
            m = RAW_FADED.fullmatch(lines[n])
            if m:
                piids = re.findall(r"piid: (\d+) Volume shaper: ", m.group(2))
                self.kept["faded"].append("uid:%s piids:%s" % (m.group(1), ",".join(piids)))
            else:
                self.drop("faded", lines[n], unread=True)

    def read_list(self, lines, s, at, span):
        if at is None:
            self.counts[s][3] += 1
            return
        heading = {"callring": A15_CALLRING, "banned": A15_BANNED, "awaiting": A15_AWAITING}[s]
        for n in span:
            x = lines[n]
            tail = x[len(heading):].rstrip() if n == at else None
            if tail is not None and re.fullmatch(r"(?: \d+)*", tail):
                self.kept[s].extend(tail.split())
            elif tail is not None:
                self.drop(s, tail, unread=True)
            else:
                self.drop(s, x, unread=True)

    def read_activity(self, lines, span):
        for n in span:
            x = lines[n]
            m = RAW_NEW_PLAYER.fullmatch(x)
            if m:
                self.kept["activity"].append("%s new player piid:%s uid/pid:%s/%s" % m.group(1, 2, 3, 4))
                continue
            m = RAW_MUTED.fullmatch(x)
            if m:
                self.kept["activity"].append("%s player piid:%s event:muted updated source:%s" % (m.group(1), m.group(2), " ".join(mute_words(m.group(3)))))
                continue
            m = RAW_FADE_OUT.fullmatch(x)
            if m:
                self.kept["activity"].append("%s fading out player piid:%s uid/pid:%s/%s" % m.group(1, 2, 3, 4))
                continue
            m = RAW_EVENT.fullmatch(x)
            if m and int(m.group(2)) in self.run_piids:
                self.kept["activity"].append("%s player piid:%s event:%s" % m.group(1, 2, 3))
                continue
            for rx, form in RAW_SIMPLE:
                m = rx.fullmatch(x)
                if m:
                    self.kept["activity"].append(m.group(1) + " " + form % m.groups()[1:])
                    break
            else:
                self.drop("activity", x)

    def text(self):
        out = [FILTERED_MAGIC, "phone time: %s" % (self.phone_time or "unknown"), "form: %s" % self.form]
        if self.headings is None:
            return "\n".join(out) + "\n"
        for s in SECTIONS:
            out.append("dropped: %s %d of the run %d about a mute %d unread %d" % ((s,) + tuple(self.counts[s])))
        out.append("dropped: outside %d" % self.outside)
        out.append("")
        for s in SECTIONS:
            out.append(SECTION_HEADING[s])
            out.extend(self.kept[s])
            out.append("")
        return "\n".join(out) + "\n"

    def summary(self):
        if self.headings is None:
            return "form unknown: no Android 15 form, only the header is written; " + self.unknown_why
        return "form %s; %s; outside the read sections %d" % (self.form, ", ".join(
            "%s kept %d dropped %d run %d mute %d unread %d" % ((s, len(self.kept[s])) + tuple(self.counts[s])) for s in SECTIONS), self.outside)


def filter_dump(text, phone_time, pid):
    """The format 1 text of a raw Android 15 `dumpsys audio`, for the run's process `pid` (None before the install)."""
    return Filtered(text, phone_time, pid).text()


# The lines of a filtered file (format 1), as Filtered writes them.
F_DROPPED = re.compile(r"dropped: (%s) (\d+) of the run (\d+) about a mute (\d+) unread (\d+)" % "|".join(SECTIONS))
F_OUTSIDE = re.compile(r"dropped: outside (\d+)")
F_FOCUS = re.compile(T + r"focus denied uid:(\d+)(?: \(run\))?")
F_OTHER = re.compile(r"(\d{2}-\d{2} \d{2}:\d{2}:\d{2}:\d{3}|no time) line in another form( \(run\))?")
F_RUN_PLAYER = re.compile(r"AudioPlaybackConfiguration piid:(\d+) u/pid:(\d+)/(\d+) state:([a-z]+) mutedState:(\S+(?: \S+)*)")
F_PLAYER = re.compile(r"AudioPlaybackConfiguration piid:(\d+) u/pid:(\d+)/(\d+)")
F_FADED = re.compile(r"uid:(\d+) piids:(\d+(?:,\d+)*)?")
F_EVENTS = [
    ("new", re.compile(T + r"new player piid:(\d+) uid/pid:(\d+)/(\d+)")),
    ("muted", re.compile(T + r"player piid:(\d+) event:muted updated source:(\S+(?: \S+)*)")),
    ("fadeout", re.compile(T + r"fading out player piid:(\d+) uid/pid:(\d+)/(\d+)")),
    ("event", re.compile(T + r"player piid:(\d+) event:(?:started|paused|stopped|idle|released|device updated(?: deviceId:-?\d+)?)")),
    ("callmute", re.compile(T + r"call: muting piid:(\d+) uid:(\d+)")),
    ("callunmute", re.compile(T + r"call: unmuting piid:(\d+)")),
    ("refused", re.compile(T + r"not starting piid:(\d+), is banned")),
    ("ban", re.compile(T + r"banning uid:(\d+)")),
    ("unban", re.compile(T + r"unbanning uid:(\d+)")),
    ("release", re.compile(T + r"releasing player piid:(\d+), uid:(\d+)")),
]


class FilteredDump(object):
    """What the reader takes from one filtered file, or why it cannot read it (`problem`).

    A problem names a line by its number, never by its text.
    """

    def __init__(self, text):
        self.problem = None
        self.form = None
        self.now = None
        self.dropped = {}
        self.outside = None
        self.focus, self.players, self.faded, self.events = [], [], [], []
        self.other = []  # hardening lines in another form: (log time or None, of the run)
        self.lists = dict((s, []) for s in ("callring", "banned", "awaiting"))
        if not text or not text.strip():
            self.problem = "missing or empty"
            return
        lines = text.replace("\r", "").split("\n")
        if lines[0] != FILTERED_MAGIC:
            self.problem = "not a filtered file (format 1): give the file that the reader's dump command wrote"
            return
        try:
            self.read(lines)
        except ValueError as e:
            self.problem = str(e)

    def read(self, lines):
        def bad(n, what):
            return ValueError("line %d of the filtered file %s" % (n + 1, what))

        if len(lines) < 3 or not lines[1].startswith("phone time: ") or not lines[2].startswith("form: "):
            raise bad(1, "has no phone time and form lines")
        t = lines[1][len("phone time: "):]
        if t != "unknown":
            if not Filtered.readable_time(t):
                raise bad(1, "holds a phone time the reader cannot read")
            self.now = datetime.datetime.strptime(t, "%Y-%m-%d %H:%M:%S")
        self.form = lines[2][len("form: "):]
        if self.form == "unknown":
            raise ValueError("not an Android 15 dump (form unknown)")
        if self.form not in ("early", "late", "android15"):
            raise bad(2, "names a form the reader does not know")
        n = 3
        while n < len(lines) and lines[n].startswith("dropped: "):
            m, o = F_DROPPED.fullmatch(lines[n]), F_OUTSIDE.fullmatch(lines[n])
            if m and m.group(1) not in self.dropped:
                self.dropped[m.group(1)] = tuple(int(g) for g in m.groups()[1:])
            elif o and self.outside is None:
                self.outside = int(o.group(1))
            else:
                raise bad(n, "is a dropped line the reader cannot read, or a second one for its section")
            n += 1
        if set(self.dropped) != set(SECTIONS) or self.outside is None:
            raise bad(n, "follows a dropped block that lacks a section")
        if n >= len(lines) or lines[n] != "":
            raise bad(n, "should be blank")
        n += 1
        heading_of = dict((h, s) for s, h in SECTION_HEADING.items())
        seen = []
        while n < len(lines):
            if lines[n] == "" and n == len(lines) - 1:
                break
            s = heading_of.get(lines[n])
            if s is None:
                raise bad(n, "is not a section heading the reader knows")
            if s in seen:
                raise ValueError("the heading %r is there twice in the filtered file" % SECTION_HEADING[s])
            seen.append(s)
            n += 1
            while n < len(lines) and lines[n] != "":
                if not self.line(s, lines[n]):
                    raise bad(n, "is not a kept line the reader knows for its section")
                n += 1
            n += 1
        missing = [s for s in SECTIONS if s not in seen]
        if missing:
            raise ValueError("the filtered file has no %s section" % missing[0])
        order = [s for s in seen if s in ("hardening", "players", "banned", "activity")]
        if order != ["hardening", "players", "banned", "activity"]:
            raise ValueError("cannot read this form: the headings of the filtered file are not in their order")

    def line(self, s, x):
        if s == "hardening":
            m = F_FOCUS.fullmatch(x)
            if m:
                self.focus.append((m.group(1), int(m.group(2))))
                return True
            m = F_OTHER.fullmatch(x)
            if m:
                self.other.append((None if m.group(1) == "no time" else m.group(1), bool(m.group(2))))
            return bool(m)
        if s == "players":
            m = F_RUN_PLAYER.fullmatch(x)
            if m:
                words = m.group(5).split()
                if not all(w in MUTE_WORDS or w == UNKNOWN_WORD for w in words):
                    return False
                self.players.append((int(m.group(1)), int(m.group(2)), int(m.group(3)), m.group(4), words))
                return True
            m = F_PLAYER.fullmatch(x)
            if m:
                self.players.append((int(m.group(1)), int(m.group(2)), int(m.group(3)), None, None))
            return bool(m)
        if s == "faded":
            m = F_FADED.fullmatch(x)
            if m:
                self.faded.append((int(m.group(1)), [int(q) for q in (m.group(2) or "").split(",") if q]))
            return bool(m)
        if s in self.lists:
            if not x.isdigit():
                return False
            self.lists[s].append(int(x))
            return True
        for kind, rx in F_EVENTS:
            m = rx.fullmatch(x)
            if m:
                g = m.groups()
                if kind == "muted":
                    words = g[2].split()
                    if not all(w in MUTE_WORDS or w == UNKNOWN_WORD for w in words):
                        return False
                    self.events.append((g[0], kind, (int(g[1]),), words))
                else:
                    self.events.append((g[0], kind, tuple(int(v) for v in g[1:]), None))
                return True
        return False

    def log_time(self, t):
        """The time of an event line, in the year of the phone time, or None."""
        m = LOG_TIME.match(t + " ")
        if m is None or self.now is None:
            return None
        mo, d, h, mi, s, ms = (int(v) for v in m.groups())
        try:
            when = datetime.datetime(self.now.year, mo, d, h, mi, s, ms * 1000)
            if when > self.now + datetime.timedelta(days=1):  # a line of December in a dump of January
                when = when.replace(year=self.now.year - 1)
        except ValueError:
            return None
        return when


class Sdk35Pair(object):
    """The two filtered dumps at SDK 35, read for the run's process `pid`.

    problem: why the dump after the run cannot be read at all. muted: the run's mute traces, each a
    fixed phrase with numbers; waits: why Hardening cannot read Pass when nothing is muted.
    """

    def __init__(self, before_text, after_text, pid):
        self.after, self.before = FilteredDump(after_text), FilteredDump(before_text)
        self.problem = None
        self.mine, self.piids, self.uids = [], set(), set()
        self.muted, self.waits, self.sources = [], [], {}
        self.elapsed = None
        self.lost = []
        self.hardening_new = 0
        if self.after.problem:
            self.problem = "dumpsys audio file after the run: %s" % self.after.problem
        elif pid is None:
            self.problem = "sample A missing: the run's process is unknown"
        if self.problem:
            return
        after, before = self.after, self.before
        self.mine = mine = [p for p in after.players if p[2] == pid and p[3] is not None]
        begun = [e for e in after.events if e[1] == "new" and e[2][2] == pid]
        self.uids = uids = set(p[1] for p in mine) | set(e[2][1] for e in begun)
        self.piids = piids = set(p[0] for p in mine) | set(e[2][0] for e in begun)
        # Fail: a readable mute trace of the run in the dump after the run.
        for p in mine:
            if p[4] != ["none"]:
                self.muted.append("the run's player %d has mutedState %s" % (p[0], " ".join(p[4])))
        for t, kind, nums, words in after.events:
            if kind == "muted" and nums[0] in piids:
                for w in words:
                    self.sources[w] = self.sources.get(w, 0) + 1
                if words != ["none"]:
                    self.muted.append("a mute event of the run's player %d, source %s" % (nums[0], " ".join(words)))
            elif kind == "callmute" and nums[0] in piids:
                self.muted.append("call: muting of the run's player %d" % nums[0])
            elif kind == "refused" and nums[0] in piids:
                self.muted.append("a refused start of the run's player %d, its uid banned" % nums[0])
            elif kind == "ban" and nums[0] in uids:
                self.muted.append("banning of the run's uid %d" % nums[0])
            elif kind == "fadeout" and nums[0] in piids:
                self.muted.append("fading out of the run's player %d" % nums[0])
        for u in sorted(uids & set(after.lists["banned"])):
            self.muted.append("the run's uid %d in banned uids" % u)
        for name, s in (("muted player piids due to call/ring", "callring"), ("muted players awaiting device connection", "awaiting")):
            for q in sorted(piids & set(after.lists[s])):
                self.muted.append("the run's player %d in %s" % (q, name))
        for q in sorted(piids & set(q for _, qs in after.faded for q in qs)):
            self.muted.append("the run's player %d in faded out players" % q)
        # Can't check yet: nothing of the run is muted, but the files cannot show that it was not.
        if before.problem:
            self.waits.append("dumpsys audio file before the install: %s" % before.problem)
        elif after_text.replace("\r", "").strip() == before_text.replace("\r", "").strip():
            self.waits.append("the two dumpsys audio files are identical")
        if not mine:
            self.waits.append("the dump after the run lists no player of the run's process: wrong file, taken after Stop, or taken without --pid")
        if not before.problem and (any(p[2] == pid for p in before.players) or any(e[1] in ("new", "fadeout") and e[2][2] == pid for e in before.events)):
            self.waits.append("the dump before the install already shows pid %d: the two files may be swapped" % pid)
        self.lost = lost = sorted(p[0] for p in mine if p[0] not in set(e[2][0] for e in begun))
        if lost:
            self.waits.append("the playback activity log no longer holds the start of player %s: events of the run may have been pushed out" % ",".join(str(q) for q in lost))
        unread = [(s, after.dropped[s][3]) for s in ("players",) + LISTS + ("activity",) if after.dropped[s][3]]
        if unread:
            self.waits.append("the dump after the run has %d unread lines in %s" % (sum(c for _, c in unread), ", ".join(s for s, _ in unread)))
        about = [(s, after.dropped[s][2]) for s in SECTIONS if s != "hardening" and after.dropped[s][2]]
        if about:
            self.waits.append("the dump after the run dropped %d lines of the run about a mute, a ban or a fade, in %s" % (sum(c for _, c in about), ", ".join(s for s, _ in about)))
        old = set(before.focus) if not before.problem else set()
        focus_new = sum(1 for f in after.focus if f[1] in uids and f not in old)
        if focus_new:
            self.waits.append("%d new hardening lines of the run's uid in the dump after the run" % focus_new)
        # A hardening line of the run in a form the reader does not know: new unless the dump before
        # the install holds a hardening line of the same log time (to the millisecond).
        old_times = set(o[0] for o in before.other if o[0]) if not before.problem else set()
        other_new = sum(1 for o in after.other if o[1] and (o[0] is None or o[0] not in old_times))
        if other_new:
            self.waits.append("%d new hardening lines of the run in a form the reader does not know, in the dump after the run" % other_new)
        self.hardening_new = focus_new + other_new
        if mine and not lost:
            starts = [after.log_time(e[0]) for e in begun if e[2][0] in set(p[0] for p in mine)]
            if after.now is None:
                self.waits.append("the dump after the run has no phone time")
            elif not starts or None in starts:
                self.waits.append("cannot read the time of the start of the run's player")
            else:
                self.elapsed = (after.now - max(starts)).total_seconds()

    def value(self, sdk):
        return "SDK %d, form %s, run player piid %s, %d mute traces of the run, %d new hardening lines of the run" % (
            sdk, self.after.form, ",".join(str(q) for q in sorted(self.piids)) or "none", len(self.muted), self.hardening_new)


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


def evaluate(export_text, sample_a, sample_b, heard_before, heard_after, crash_before, crash_after, dumpsys, min_window=DEFAULT_MIN_WINDOW, dumpsys_before=None,
             heard_min20=None, heard_min40=None, hand_mute_seen=None):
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

    # Dropped records (a full ring or a stalled logger): a lost screen, power, route or loop_ended
    # record would hide what the rows look for, so any drop leaves Window at Can't check yet.
    drops = [int(s[k]) for s in (sa, sb) if s is not None for k in ("events_dropped",) if isinstance(s.get(k), int) and not isinstance(s.get(k), bool)]
    drops += [(num(r, "render") or 0) + (num(r, "main") or 0) for r in recs if r.get("k") == "events_dropped"]
    dropped = "%d records dropped" % max(drops) if drops and max(drops) > 0 else None
    # A sample whose events_dropped is missing, null, a bool or not a whole number proves no count.
    unproven = [name for name, s in (("A", sa), ("B", sb)) if s is not None and (not isinstance(s.get("events_dropped"), int) or isinstance(s.get("events_dropped"), bool))]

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
        if dropped:
            return CCY, "W1-W0 %.1f s, %s: a missing record proves nothing" % (span, dropped)
        if unproven:
            return CCY, "W1-W0 %.1f s, sample %s has no whole number of dropped records" % (span, " and ".join(unproven))
        if not cov:
            return no_cov, "W1-W0 %.1f s, samples do not cover the window" % span
        unlocked = sum(1 for r in win.samples("state_sample") if r.get("locked") != 1)
        value = "W1-W0 %.1f s (minimum %d s), %d state samples, %d unlocked" % (span, min_window, len(win.samples("state_sample")), unlocked)
        if span < min_window or unlocked:
            return CCY, value
        return PASS, value

    def heard_row():
        answers = [(heard_before, sa), (heard_after, sb)]
        during = [heard_min20, heard_min40]
        below = sdk is not None and sdk < 37
        value = "before %s, after %s" % (heard_before or "missing", heard_after or "missing")
        if below or any(h is not None for h in during):
            value += ", min20 %s, min40 %s" % (heard_min20 or "missing", heard_min40 or "missing")
        # A no during the hour fails whatever the samples say; before and after only while playing.
        if any(h == "no" for h in during) or any(h == "no" and st is not None and st["state"] == "playing" for h, st in answers):
            return FAIL, value
        if all(h == "yes" for h, _ in answers) and (not below or all(h == "yes" for h in during)):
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
        if before_n is not None and after_n is not None and after_n != before_n:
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
        if delta or (gap > 2 * NS and same_pid) or (between is not None and between != 0):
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
        if sdk == 35:
            return hardening_sdk35()
        if sdk < 37:
            return CCY, "not judged at SDK %d: only SDK 35 and SDK 37 or later are read" % sdk
        pair = DumpPair(dumpsys_before, dumpsys, int(sa["pid"]) if a else None)
        if pair.problem:
            return CCY, "SDK %d, %s" % (sdk, pair.problem)
        value = "SDK %d, run player piid %s (u/pid %s/%d); hardening log: %d new lines of the run, %d acted, %d would be (%d lines before the install), %d new lines of other apps in a form the reader does not know, not read; playback activity and banned uids: %d mutes of the run; %d lines of the run the reader cannot read" % (
            sdk, ",".join(str(q) for q in sorted(pair.piids)) or "none", ",".join(str(u) for u in sorted(pair.uids)) or "?", int(sa["pid"]),
            len(pair.acted) + len(pair.reported) + sum(1 for _, k in pair.unread if k.startswith("a hardening")), len(pair.acted), len(pair.reported), len(pair.old), pair.others,
            len(pair.muted), len(pair.unread))
        # A mute Android took is a Fail, whichever file it came from.
        if pair.acted or pair.muted:
            return FAIL, value
        if pair.waits:
            return CCY, value + "; " + pair.waits[0]
        # The dump after the run must be of the end of the window: from the start of the run's
        # player to the dump at least as long as from the export's track record (the last before
        # W0) to W1, less 2 s. A dump taken earlier in the same run cannot show a later mute.
        if not win.found:
            return CCY, value + "; no window to place the dump after the run in"
        track = [r["t"] for r in recs if r.get("k") == "track" and r["t"] <= win.w0]
        if not track:
            return CCY, value + "; no track record before W0 to place the dump after the run in"
        need = (win.w1 - track[-1]) / NS - DUMP_AFTER_W1_SLACK_S
        value += "; dump %.1f s after the run player's start, W1 %.1f s after the track" % (pair.elapsed, need + DUMP_AFTER_W1_SLACK_S)
        if pair.elapsed < need:
            return CCY, value + ": the dump after the run was taken before the window ended"
        return PASS, value

    def dump_time_rule(elapsed):
        """Why the dump after the run cannot be of the end of the window, or None (the time rule above)."""
        if not win.found:
            return "no window to place the dump after the run in"
        track = [r["t"] for r in recs if r.get("k") == "track" and r["t"] <= win.w0]
        if not track:
            return "no track record before W0 to place the dump after the run in"
        need = (win.w1 - track[-1]) / NS - DUMP_AFTER_W1_SLACK_S
        if elapsed < need:
            return "dump %.1f s after the run player's start, W1 %.1f s after the track: the dump after the run was taken before the window ended" % (
                elapsed, need + DUMP_AFTER_W1_SLACK_S)
        return None

    def hardening_sdk35():
        """SDK 35: the two filtered Android 15 dumps (trial.md section 4, At SDK 35)."""
        pair = Sdk35Pair(dumpsys_before, dumpsys, int(sa["pid"]) if a else None)
        if pair.problem:
            return CCY, "SDK %d, %s" % (sdk, pair.problem)
        value = pair.value(sdk)
        if pair.muted:
            return FAIL, value + "; " + pair.muted[0]
        if pair.waits:
            return CCY, value + "; " + pair.waits[0]
        late = dump_time_rule(pair.elapsed)
        if late:
            return CCY, value + "; " + late
        if hand_mute_seen != "yes":
            return CCY, value + "; --hand-mute-seen %s: without the first phone run's hand mute seen as a mute, no hour can pass" % (hand_mute_seen or "missing")
        return PASS, value + "; dump %.1f s after the run player's start" % pair.elapsed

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


# ---------------------------------------------------------------- the tool check


def inspect(export_text, sample_a, sample_b, crash_before, crash_after, dumpsys_before, dumpsys):
    """trial.md 3.1b: list what the reader can and cannot read in one short run's files.

    It judges nothing: it prints no result row and no RUN line, and no window or clock rule runs.
    Exit 0 when every file is readable, 2 when one is not.
    """
    out, bad = ["TOOL CHECK ONLY: this is not the trial and judges nothing"], 0

    def line(name, problem, detail):
        out.append(clean("%-22s %s" % (name + ":", ("cannot read: " + problem) if problem else ("readable, " + detail))))
        return 1 if problem else 0

    parsed = parse_export(export_text)
    if parsed is None:
        bad += line("export", "missing or not JSON lines", "")
    else:
        header, recs = parsed
        kinds = {}
        for r in recs:
            kinds[r.get("k")] = kinds.get(r.get("k"), 0) + 1
        dev = next((r for r in recs if r.get("k") == "device"), None)
        known = set(EXPORT_KINDS)
        other = [k for k in kinds if k not in known]
        problem = None if dev else "no device record"
        if problem is None and other:
            first = next(n for n, x in enumerate(export_text.splitlines(), 1) if x.strip() and n > 1 and json.loads(x).get("k") in other)
            problem = "%d record kind(s) the reader does not know, first at line %d of the export" % (len(other), first)
        # No run id, maker or model: the report may be sent to the dev.
        bad += line("export", problem, "%d records, SDK %s" % (len(recs), dev.get("sdk") if dev else None))
    pid = None
    for name, s in (("sample A", sample_a), ("sample B", sample_b)):
        if s is None or not valid_sample(s):
            bad += line(name, "missing or not a sample file", "")
        else:
            pid = pid or int(s["status"]["pid"])
            bad += line(name, None, "target %s, state %s, pid %s" % (s.get("target"), s["status"]["state"], s["status"]["pid"]))
    for name, t in (("crash before", crash_before), ("crash after", crash_after)):
        bad += line(name, "missing" if t is None else None, "%d lines" % (line_count(t) or 0))
    if any(t is not None and t.startswith(FILTERED_MAGIC + "\n") for t in (dumpsys_before, dumpsys)):
        lines, more = trace_report(dumpsys_before, dumpsys, pid)
        out.extend(lines)
        return out, (2 if bad or more else 0)
    # The dumps, read as the Hardening row reads them: whatever would leave it at Can't check yet
    # is "cannot read" here, but no mute is judged and no time is set against the window.
    pair = DumpPair(dumpsys_before, dumpsys, pid)
    d = pair.before
    bad += line("dumpsys audio before", d.problem, "both headings, %d players, hardening log %d lines, playback activity %d lines" % (
        len(d.players), len(d.hardening), len(d.activity)))
    d = pair.after
    if d.problem:
        problem = d.problem
    elif pair.problem:
        problem = pair.problem if not pair.before.problem else "the dump before the install cannot be read, so nothing of the run can be read here"
    else:
        problem = "; ".join(pair.waits) or None
    bad += line("dumpsys audio after", problem, "both headings, Current time %s, %d players (%d of pid %s), hardening log %d lines (%d of other apps in a form the reader does not know: not read), playback activity %d lines, %d banned uids" % (
        d.now, len(d.players), len(pair.mine), pid, len(d.hardening), pair.others, len(d.activity), len(d.banned)))
    return out, (2 if bad else 0)


def trace_report(before_text, after_text, pid):
    """The trace report of trial.md 3.1b for filtered dumps: `trace:` lines of fixed words and numbers only.

    It judges nothing. The second value is 1 when a dump cannot be read, else 0.
    """
    out = []
    for name, t in (("before", before_text), ("after", after_text)):
        d = FilteredDump(t)
        out.append("trace: dump %s %s" % (name, "readable" if not d.problem else "cannot read"))
    pair = Sdk35Pair(before_text, after_text, pid)
    after = pair.after
    out.append("trace: form %s" % (after.form if after.form in ("early", "late", "android15", "unknown") else "unknown"))
    if after.problem:
        out.append("trace: headings not read")
        return out, 1
    for s in ("hardening", "players", "banned", "activity", "end"):
        out.append("trace: heading %s found" % s)
    if pair.problem:
        out.append("trace: run player none")
        return out, 1
    if not pair.mine:
        out.append("trace: run player none")
    for p in pair.mine:
        out.append("trace: run player piid %d state %s muted %s" % (p[0], p[3], " ".join(p[4])))
    # Whether the start of the run's player is in the playback activity log, and how long before the
    # dump it was (phone time against the log time): an hour on this phone needs both.
    if pair.mine:
        if pair.lost:
            out.append("trace: run player start not found")
        elif pair.elapsed is None:
            out.append("trace: run player start found, dump time not read")
        else:
            out.append("trace: run player start found, dump %d s after it" % int(round(pair.elapsed)))
    if not pair.sources:
        out.append("trace: run mute event none")
    for w in sorted(pair.sources):
        out.append("trace: run mute event source %s %d" % (w, pair.sources[w]))
    faded = set(q for _, qs in after.faded for q in qs)
    out.append("trace: run in banned %s" % ("yes" if pair.uids & set(after.lists["banned"]) else "no"))
    out.append("trace: run in call/ring %s" % ("yes" if pair.piids & set(after.lists["callring"]) else "no"))
    out.append("trace: run in faded out %s" % ("yes" if pair.piids & faded else "no"))
    out.append("trace: run in awaiting %s" % ("yes" if pair.piids & set(after.lists["awaiting"]) else "no"))
    out.append("trace: run hardening lines %d" % (sum(1 for f in after.focus if f[1] in pair.uids) + sum(1 for o in after.other if o[1])))
    out.append("trace: run hardening lines new %d" % pair.hardening_new)
    for s in SECTIONS:
        n, k, m, u = after.dropped[s]
        out.append("trace: dropped %s %d run %d mute %d unread %d" % (s, n, k, m, u))
    out.append("trace: dropped outside %d" % after.outside)
    out.append("trace: run mute seen %s" % ("yes" if pair.muted else "no"))
    return out, (1 if pair.before.problem else 0)


# ---------------------------------------------------------------- the adb commands: sample, pick and dump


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
            raise ValueError("a status column without a value")
        status[key.strip()] = int(value) if key.strip() in STATUS_INTS else value.strip()
    return status


class Stop(Exception):
    """A step that cannot go on. Its text is the step and the kind of error only: never adb's own text."""


ADB_KINDS = ("adb timed out", "adb could not be run", "adb failed")


def adb_run(args):
    """The one way the reader runs adb: `adb devices -l`, `adb -t <id> ...` or `adb -e ...` (the emulator).

    Its output is decoded as UTF-8 with replacement. A failure raises Stop with the kind of error only.
    """
    try:
        p = subprocess.run(["adb"] + list(args), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=120)
    except subprocess.TimeoutExpired:
        raise Stop(ADB_KINDS[0]) from None
    except OSError:
        raise Stop(ADB_KINDS[1]) from None
    if p.returncode != 0:
        raise Stop(ADB_KINDS[2])
    return p.stdout.decode("utf-8", "replace")


def mac_ns():
    return time.clock_gettime_ns(time.CLOCK_MONOTONIC_RAW)


def step(name, args):
    """adb_run for one named step: any error becomes Stop("<step>: <kind>"), with no text of the error."""
    try:
        return adb_run(args)
    except Stop as e:
        kind = e.args[0] if e.args and e.args[0] in ADB_KINDS else ADB_KINDS[2]
    except Exception:  # noqa: BLE001 - whatever the error says, only its kind is told
        kind = ADB_KINDS[2]
    raise Stop("%s: %s" % (name, kind))


def refuse_existing(out):
    # An existing --out is refused before any adb call, so a typo cannot overwrite a file and a
    # failed retry cannot leave an older file to be read. The file is written only at the end.
    if os.path.lexists(out):
        raise FileExistsError("an output file already exists")


def take_sample(prefix, target, out):
    refuse_existing(out)
    before = mac_ns()
    uptime = step("uptime", prefix + ["shell", "cat", "/proc/uptime"])
    after = mac_ns()
    raw = step("status", prefix + ["shell", "content", "query", "--uri", STATUS_URI])
    try:
        status = parse_status(raw)
        up = float(uptime.split()[0])
    except (ValueError, IndexError):
        raise Stop("status: the probe's status or the uptime cannot be read") from None
    data = {"target": target, "mac_before_ns": before, "uptime_s": up, "mac_after_ns": after, "status": status}
    with open(out, "x") as f:
        f.write(json.dumps(data) + "\n")
    for key in ("state", "run_id", "pid", "frames_rendered", "fgs_type"):
        print(clean("%s=%s" % (key, status.get(key))))


def the_one_phone(listing):
    """The transport id of the one authorised USB phone in `adb devices -l`, or Stop with the kind only."""
    entries = [x.split() for x in listing.replace("\r", "").split("\n")
               if x.strip() and not x.startswith("List of devices") and not x.startswith("* ")]
    if len(entries) > 1:
        raise Stop("devices: more than one device")
    if not entries:
        raise Stop("devices: no authorised USB phone")
    e = entries[0]
    if len(e) > 1 and e[1] == "unauthorized":
        raise Stop("devices: unauthorised")
    ids = [f[len("transport_id:"):] for f in e[2:] if f.startswith("transport_id:")]
    if (len(e) < 2 or e[1] != "device" or e[0].startswith("emulator-") or not any(f.startswith("usb:") for f in e[2:])
            or len(ids) != 1 or not ids[0].isdigit()):
        raise Stop("devices: no authorised USB phone")
    return ids[0]


def start_values(tid):
    """The probe's install time, the boot count, the phone's uptime and the Mac's time (pick --record and --compare)."""
    t = ["-t", tid]
    pkg = step("package", t + ["shell", "dumpsys", "package", PKG])
    times = set(m.group(1) for m in re.finditer(r"^\s*lastUpdateTime=(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})\s*$", pkg, re.M))
    if len(times) != 1:
        raise Stop("package: probe missing")
    boot = step("boot count", t + ["shell", "settings", "get", "global", "boot_count"]).strip()
    if not boot.isdigit():
        raise Stop("boot count: cannot be read")
    before = mac_ns()
    up = step("uptime", t + ["shell", "cat", "/proc/uptime"])
    after = mac_ns()
    try:
        uptime = float(up.split()[0])
    except (ValueError, IndexError):
        raise Stop("uptime: cannot be read") from None
    if not math.isfinite(uptime):
        raise Stop("uptime: cannot be read")
    return {"last_update_time": times.pop(), "boot_count": int(boot), "uptime_s": uptime, "mac_ns": (before + after) // 2}


def pick(model, sdk, transport=None, record=None, compare=None):
    """trial.md: find the one USB phone, check it, and return its transport id; Stop otherwise. Never retries."""
    start = None
    if compare is not None:
        try:
            with open(compare) as f:
                start = json.load(f)
            start = {"last_update_time": str(start["last_update_time"]), "boot_count": int(start["boot_count"]),
                     "uptime_s": float(start["uptime_s"]), "mac_ns": int(start["mac_ns"])}
        except (OSError, ValueError, KeyError, TypeError):
            raise Stop("compare: the start file cannot be read") from None
    if record is not None:
        refuse_existing(record)
    tid = transport if transport is not None else the_one_phone(step("devices", ["devices", "-l"]))
    if step("model", ["-t", tid, "shell", "getprop", "ro.product.model"]).strip() != model:
        raise Stop("model: model differs")
    if step("sdk", ["-t", tid, "shell", "getprop", "ro.build.version.sdk"]).strip() != str(sdk):
        raise Stop("sdk: SDK differs")
    if record is not None:
        now = start_values(tid)
        with open(record, "x") as f:
            f.write(json.dumps(now) + "\n")
    if start is not None:
        now = start_values(tid)
        if now["last_update_time"] != start["last_update_time"]:
            raise Stop("compare: another install")
        if now["boot_count"] != start["boot_count"]:
            raise Stop("compare: phone restarted (another boot count)")
        grown = now["uptime_s"] - start["uptime_s"]
        if abs(grown - (now["mac_ns"] - start["mac_ns"]) / float(NS)) > 5:
            raise Stop("compare: phone restarted (the uptime did not grow with the Mac's time)")
    return tid


def take_dump(tid, out, pid):
    """`dump`: run date and dumpsys audio on the phone, keep both in memory, write only the filtered file."""
    refuse_existing(out)
    t = ["-t", tid]
    now = step("date", t + ["shell", "date '+%Y-%m-%d %H:%M:%S'"]).strip()
    raw = step("dumpsys", t + ["shell", "dumpsys", "audio"])
    f = Filtered(raw, now, pid)
    with open(out, "x") as fh:
        fh.write(f.text())
    print("dump: " + f.summary())


# ---------------------------------------------------------------- main


def transport_id(x):
    if not x.isdigit():
        raise argparse.ArgumentTypeError("a transport id is a whole number")
    return x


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


def read_dump(path):
    """A `dumpsys audio` file; a byte that is not UTF-8 stays as a lone surrogate, which Dump reports."""
    if path is None:
        return None
    try:
        with open(path, errors="surrogateescape", newline="") as f:  # newline="": no line end is changed
            return f.read()
    except OSError:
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
    """The command line. Ctrl-C stops it with exit 3 and the kind only: a traceback would print the reader's path."""
    try:
        return run_command(argv)
    except KeyboardInterrupt:
        sys.stderr.write("trial_read: stopped: interrupted\n")
        return USAGE


def run_command(argv):
    ap = Args(prog="trial_read")
    sub = ap.add_subparsers(dest="cmd")
    s = sub.add_parser("sample")
    where = s.add_mutually_exclusive_group(required=True)
    where.add_argument("--transport", type=transport_id)
    where.add_argument("--target", choices=["emulator"])
    s.add_argument("--out", required=True)
    k = sub.add_parser("pick")
    k.add_argument("--model", required=True)
    k.add_argument("--sdk", type=int, required=True)
    k.add_argument("--transport", type=transport_id)
    k.add_argument("--record")
    k.add_argument("--compare")
    u = sub.add_parser("dump")
    u.add_argument("--transport", type=transport_id, required=True)
    u.add_argument("--out", required=True)
    u.add_argument("--pid", type=int)
    r = sub.add_parser("read")
    r.add_argument("--export", required=True)
    r.add_argument("--sample-a", required=True)
    r.add_argument("--sample-b", required=True)
    r.add_argument("--min-window", type=int, default=DEFAULT_MIN_WINDOW)
    r.add_argument("--heard-before", choices=["yes", "no"])
    r.add_argument("--heard-after", choices=["yes", "no"])
    r.add_argument("--heard-min20", choices=["yes", "no"])
    r.add_argument("--heard-min40", choices=["yes", "no"])
    r.add_argument("--hand-mute-seen", choices=["yes", "no"])
    r.add_argument("--crash-before", required=True)
    r.add_argument("--crash-after", required=True)
    r.add_argument("--dumpsys-audio-before")
    r.add_argument("--dumpsys-audio")
    i = sub.add_parser("inspect")
    for name in ("--export", "--sample-a", "--sample-b", "--crash-before", "--crash-after", "--dumpsys-audio-before", "--dumpsys-audio"):
        i.add_argument(name, required=True)
    # Subparsers inherit the parent's class only from Python 3.11; make every error exit 3.
    for p in (s, r, i, k, u):
        p.error = ap.error
    args = ap.parse_args(argv)
    if args.cmd == "pick" and ((args.record is not None) != (args.transport is not None) or (args.compare is not None and args.record is not None)):
        ap.error("pick takes --transport with --record only, and --compare without either")
    if args.cmd in ("sample", "pick", "dump"):
        # A reason gives the step and the kind of error only: never adb's text, a serial or a path.
        try:
            if args.cmd == "sample":
                take_sample(["-t", args.transport] if args.transport else ["-e"], "device" if args.transport else "emulator", args.out)
            elif args.cmd == "dump":
                take_dump(args.transport, args.out, args.pid)
            else:
                print(pick(args.model, args.sdk, args.transport, args.record, args.compare))
        except Stop as e:
            sys.stderr.write("trial_read: %s stopped at %s\n" % (args.cmd, e.args[0]))
            return USAGE
        except FileExistsError:
            sys.stderr.write("trial_read: %s refused: the output file already exists; give a new file\n" % args.cmd)
            return USAGE
        except Exception as e:  # noqa: BLE001 - every other error ends the same way, by its kind only
            sys.stderr.write("trial_read: %s stopped: %s\n" % (args.cmd, type(e).__name__))
            return USAGE
        return 0
    if args.cmd not in ("read", "inspect"):
        ap.error("choose sample, pick, dump, read or inspect")
    # A value the reader cannot handle (Infinity in a sample, for example) stops with exit 3 and
    # no RUN line, naming only the kind of error: never a traceback, a path or a line of a file.
    try:
        if args.cmd == "inspect":
            lines, code = inspect(read_text(args.export), read_json(args.sample_a), read_json(args.sample_b), read_text(args.crash_before),
                                  read_text(args.crash_after), read_dump(args.dumpsys_audio_before), read_dump(args.dumpsys_audio))
            out = sys.stdout
        else:
            reading = evaluate(
                export_text=read_text(args.export),
                sample_a=read_json(args.sample_a),
                sample_b=read_json(args.sample_b),
                heard_before=args.heard_before,
                heard_after=args.heard_after,
                crash_before=read_text(args.crash_before),
                crash_after=read_text(args.crash_after),
                dumpsys=read_dump(args.dumpsys_audio),
                min_window=args.min_window,
                dumpsys_before=read_dump(args.dumpsys_audio_before),
                heard_min20=args.heard_min20,
                heard_min40=args.heard_min40,
                hand_mute_seen=args.hand_mute_seen,
            )
            lines, code = reading.lines(), reading.code
            out = sys.stderr if code == USAGE else sys.stdout
        # Every line is encoded before the first is written, so a value the output cannot hold
        # (a lone surrogate in a sample, for example) stops here, with nothing printed.
        text = "".join(x + "\n" for x in lines)
        text.encode(out.encoding or "utf-8", out.errors or "strict")
    except Exception as e:  # noqa: BLE001 - every unexpected input ends the same way
        sys.stderr.write("trial_read: cannot read a value in the input files (%s); no result\n" % type(e).__name__)
        return USAGE
    out.write(text)
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
