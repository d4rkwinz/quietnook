# Design: probe-audio-service

**Type**: Feature · **Change-id**: probe-audio-service · **Size**: Large · **Path**: Architectural (new subsystem: the first Android modules)

## Overview
Change 2 of the M0 plan puts the change 1 signal core on an Android device. The AAR owns everything both M0 shells will share: render thread, command hand-off, media session service, instruments, log and export. The APK is a bare Compose screen over it. CI produces the one APK that the tester and the Owner's phone install. Details, tables and phases are in [blueprint](blueprint.md); the phone procedure is in [trial](trial.md).

## Components

| Component | Thread | Role |
|---|---|---|
| `ProbeActivity`, `ProbeScreen` (app) | Main | Controls and status; reports visibility |
| `ProbeCommandReceiver` (engine) | Main | adb commands, `DUMP` only |
| `ProbeController` (engine) | Main | Single producer: validates, refuses background Play, enqueues, drives the `MediaController` |
| `CommandQueue` | Main to render | Lock-free SPSC ring, 256 records |
| `ProbeSessionService`, `ProbePlayer` | Main | Media3 session and foreground state; start and stop the render thread |
| `RenderThread`, `RenderLoop`, `AudioTrackSink`, core `Mixer` | Render | Drain, render, write, instrument |
| `EventRing` | Render to logger | Lock-free SPSC ring, 4 096 records, drop and count |
| `LoggerThread`, `DeviceSampler`, `ExitReasons` | Logger | JSON lines through the allowlist, device samples |
| `ProbeExportProvider` | Binder | Status row and `run/<id>`, `DUMP` only |

## Data Flow
Screen or adb → `ProbeController` (main) → `CommandQueue` → render thread applies between blocks → `Mixer.render` → `AudioTrack.write` (blocking). Render thread → `EventRing` → logger thread → `files/probe-runs/<run id>.jsonl` → provider → `adb shell content read`.

## Key Decisions
1. **Single producer on the main thread.** The screen, the receiver and the service all run on the main looper, so one SPSC ring is enough and the render thread never locks. A second producer thread is an error, tested.
2. **Play only while visible.** Starting the foreground service from the background fails on API 31+ and Android 17 audio needs a visible Activity or a foreground service; refusing early makes the failure a logged event, not a crash.
3. **Unexported session service with one action.** Narrowest declaration that lets the app's own `MediaController` find the session; no playback resumption (Q3).
4. **A run is a process lifetime.** The run ID and the log file start with the process, so survival reads as "same run ID and PID", and a stopped run is still exported from a new process by its ID.
5. **Exact manifest checked on the built APK.** Library manifests add a network permission and an exported activity; the check reads the merged result, not the source.
6. **CI artifact named by head, debug-signed on the runner.** The tester and the phone use the same bytes; no key is stored anywhere.
7. **Compose BOM 2026.09.00.** The newest BOM whose AARs fit compileSdk 37.0 and AGP 9.2.1.
