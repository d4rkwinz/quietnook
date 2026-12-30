"""In-memory cases for trial_read.py (trial.md section 4). Standard library only.

Run with: python3 -I .dev/changes/probe-audio-service/trial_read_test.py
It loads the reader from its own folder, so a copy of both files tests the copy. It prints
TRIAL READER CASES OK <n> only when all n cases pass, and exits non-zero otherwise.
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


def run(w0=T_W0, w1=T_W1, t_b=T_B, sdk=37, volume=7, route=2, ts_ppm=0.0, end=None, device=PHONE, peak=-12000):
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
        {"k": "power", "t": T_P * S, "connected": 0},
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


def dump(*lines):
    """A complete `dumpsys audio` file: both headings, the given hardening lines between them."""
    return "\n".join(["AudioService state", "## Hardening enforcement"] + list(lines) + ["", "## MediaFocusControl", "", "Audio routes:", "  mMainType=0x0", ""])


OLD_LINE = "12-30 18:45:25:081 AudioHardening background playback muted for " + PKG + " (10231), level: partial, reason: 6, usage: USAGE_MEDIA"
NEW_LINE = "12-30 19:45:25:081 AudioHardening background playback muted for " + PKG + " (10233), level: partial, reason: 6, usage: USAGE_MEDIA"
OTHER_LINE = "12-30 18:48:52:991 AudioHardening volume control for api 100 would be ignored for com.android.server.media (2000), level: partial usage: 0 exemption: 2"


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
        dumpsys_before=dump(),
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
        self.expect(r, F, Window=C, Route=C, Volume=C, Survival=F, Continuity=F, Underruns=C, Audio_clock=C)

    def test_restarted(self):
        recs = [x for x in GOOD if x.get("t", -1) < 3000 * S]
        b = sample(T_B, run_id=RUN_X, pid=999, state="playing", frames=RATE * 30)
        b["status"]["run_elapsed_ns"] = 30 * S
        r = self.check(export_text=text(recs), sample_b=b)
        self.expect(r, F, Window=C, Route=C, Volume=C, Survival=F, Continuity=F, Underruns=C, Audio_clock=C)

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
        r = self.check(dumpsys_before=dump(OLD_LINE), dumpsys=dump(OLD_LINE, OTHER_LINE))
        self.expect(r, P)

    def test_hardening_new_line_beside_an_old_one_fails(self):
        r = self.check(dumpsys_before=dump(OLD_LINE), dumpsys=dump(OLD_LINE, NEW_LINE))
        self.expect(r, F, Hardening=F)

    def test_hardening_dump_with_an_error_text_cannot_pass(self):
        r = self.check(dumpsys="Can't find service: audio\n")
        self.expect(r, C, Hardening=C)

    def test_hardening_dump_that_timed_out_cannot_pass(self):
        r = self.check(dumpsys=dump(OTHER_LINE) + "*** SERVICE 'audio' DUMP TIMEOUT (10000ms) EXPIRED ***\n")
        self.expect(r, C, Hardening=C)

    def test_hardening_cut_before_audio_routes_cannot_pass(self):
        r = self.check(dumpsys="AudioService state\n## Hardening enforcement\n")
        self.expect(r, C, Hardening=C)

    def test_hardening_without_the_dump_before_the_install_cannot_pass(self):
        r = self.check(dumpsys_before=None)
        self.expect(r, C, Hardening=C)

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
        self.expect(r, C, Window=C, Route=C, Volume=C, Survival=C, Underruns=C, Audio_clock=C)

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

    # Sample command parsing

    def test_status_row_parsing(self):
        out = "Row: 0 state=playing, run_id=" + RUN_A + ", pid=4242, elapsed_ns=12, run_elapsed_ns=7, frames_rendered=480, underruns=0, short_writes=0, fgs_type=2, events_dropped=0, commands_refused=0\r\n"
        st = tr.parse_status(out)
        self.assertEqual(st["state"], "playing")
        self.assertEqual(st["run_id"], RUN_A)
        self.assertEqual(st["frames_rendered"], 480)
        self.assertEqual(st["fgs_type"], 2)
        self.assertEqual(len(st), 11)


if __name__ == "__main__":
    result = unittest.TextTestRunner(verbosity=1).run(unittest.defaultTestLoader.loadTestsFromTestCase(Cases))
    if result.wasSuccessful() and result.testsRun >= 1:
        print("TRIAL READER CASES OK %d" % result.testsRun)
        sys.exit(0)
    sys.exit(1)
