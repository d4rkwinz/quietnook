# Design: probe-audio-service

**Type**: Feature · **Change-id**: probe-audio-service · **Size**: Large · **Path**: Architectural (new subsystem: the first Android modules)

Revised 2026-12-30 after the critique of 062fe0e, the lead's decisions, the Owner's decision on publication and the tester's review of the draft criteria.

## Overview
Change 2 of the M0 plan puts the change 1 signal core on an Android device. The AAR owns everything both M0 shells will share: render thread, command hand-off, media session service, instruments, log and export. The APK is a bare platform Activity with plain Views: Play, Stop, a status line and one fixed preset. CI builds and checks both and publishes nothing. The tester builds the APK once per head, and the emulator checks, the AVD rehearsal and the Owner's phone use that one file. Details, tables and phases are in [blueprint](blueprint.md); the phone procedure is in [trial](../../../probe/trial/trial.md).

## Components

| Component | Thread | Role |
|---|---|---|
| `ProbeActivity` (app) | Main | Play, Stop, status; reports visibility |
| `ProbeCommandReceiver` (engine) | Main | adb PLAY and STOP, `DUMP` only |
| `ProbeController` (engine) | Main | Refuses background Play and Play before the last loop ended; drives the `MediaController`; sends the preset into a new ring at Play |
| `CommandQueue` | Main to render | Lock-free SPSC ring, 256 records of 5 longs; records its producer and consumer threads and refuses others |
| `ProbeSessionService`, `ProbePlayer` | Main | Media3 session; one-item playlist, `STATE_READY` with `playWhenReady` while playing; foreground timeout 0 |
| `RenderSession`, `RenderThread`, `RenderLoop`, `AudioTrackSink`, core `Mixer` | Render | One loop per Play: create the track, drain, render, write, release in `finally`, post "ended" |
| `RenderEventRing` | Render to logger | Lock-free SPSC ring, 4 096 records of 10 longs, render kinds only, drop and count |
| `MainEventQueue` | Main to logger | Locked bounded queue for lifecycle and command events |
| `LoggerThread`, `PeriodicSampler`, `AndroidProbes`, `ExitReasons` | Logger | Drains both sources, samples by elapsed time, writes each batch through the allowlist |
| `ProbeExportProvider` | Binder | Status row and `run/<id>`, `DUMP` only |

## Data Flow
Screen or adb → `ProbeController` (main) → Media3 player → `RenderSession` starts a render thread with a new `Mixer` and a new `CommandQueue` holding the preset → the render thread applies commands between blocks → `Mixer.render` → `AudioTrack.write` (blocking). Render thread → `RenderEventRing`; main thread → `MainEventQueue`; both → logger thread, which adds its own samples (underruns, state, timestamps, device) → `files/probe-runs/<run id>.jsonl` → provider → `adb shell content read`.

Stop: main sets the stop flag and calls `pause()` → the render thread leaves its loop, releases the track, records `loop_ended` → posts "ended" → main accepts the next Play.

## Key Decisions
1. **Only the render thread calls the `Mixer`.** Every `Mixer` call, construction and any later chirp scheduling included, happens on the render thread; the main thread reaches it only through commands in the ring, applied between blocks.
2. **Single producer per ring, checked.** The command ring has one producer (main) and one consumer (the render thread of the current loop), both recorded; the render ring has one producer (the render thread). Main-thread events take a locked queue the render thread never touches. A wrong thread throws, tested.
3. **The render thread owns its track.** Only it creates, writes and releases the `AudioTrack`; Stop never joins on main; Play waits for "ended". This rules out a release during a write and two live loops (critique B5).
4. **Play only while visible.** Starting the foreground service from the background fails on API 31+ and Android 17 audio needs a visible Activity or a foreground service; refusing early makes the failure a logged event, not a crash.
5. **Unexported session service with one action.** Narrowest declaration that lets the app's own `MediaController` find the session; no playback resumption (Q3).
6. **A run is a process lifetime.** The run ID and the log file start with the process, so survival reads as "same run ID and PID", and a run is still exported from a new process by its ID. The logger writes after every drain, so a kill loses at most the last second.
7. **Samples by elapsed time, not by frames.** A stalled render thread still produces underrun and state samples, so a stall shows as a gap in frames, not as missing evidence.
8. **Positive evidence for every trial result.** The phone procedure needs records that show the process alive, in the foreground, rendering in real time on the built-in speaker, plus the Owner hearing it; a missing record never passes, and zero samples in the window never pass. The reader takes every judged value from a collected file (samples, export, crash logs, `dumpsys audio`); only the Owner's two listening answers are typed. It ends with one RUN line and exit code, and its rules are proven by unit cases before any device run.
9. **Exact manifest checked on the built APK.** Library manifests add a network permission and an exported activity; the check reads the merged result, not the source, and CI runs the same rules.
10. **No APK on GitHub.** The Owner allows no artifact or release because the repository is public. CI prints SHA-256 values only; the tester's one build per head is the file every APK check and the phone use, checked by version name and SHA-256. The lead copies that file to a lasting folder right after the evaluation passes; if it is lost, a new build needs a new evaluation first.
11. **Plain Views now, Compose in change 2b.** The trial needs two buttons; Compose arrives with the screen that has the sliders (lead decision Q14).
