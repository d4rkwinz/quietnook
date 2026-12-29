# QuietNook proposed runtime

S1 and sheets render immutable snapshots. UI sends typed intents to one serialized native session owner. Only that owner advances time and changes accepted settings. It calls a local preferences adapter, clock, audio controller and platform lifecycle adapter. UI animation can stop without stopping time. Keep these boundaries in one app. No remote service or separate database server.

## Change room while focusing · QN-10 to QN-12

1. P1 sends a room ID, intent ID and current session generation. Owner settles elapsed time, rejects stale commands and treats same-room selection as dismissal.
2. Validate room and saved five-slot vector together. Publish new active room and unchanged deadline to S1. Enqueue one atomic [settings revision](DATA_MODEL.md). Track pending writes internally until durable.
3. Audio owner captures current envelope, cancels outgoing event producers, fades old bus and brings up the new room according to the candidate transition profile. Tag each callback by generation. Release retired sources even after rapid taps. Route hold and mute gate the final output across both buses and cues.
4. Track failed writes internally. Retry latest revision only. Audio failure independently gates output, keeps selected art and timer and offers Retry. Recreate the latest graph once after focus grant. A stale success cannot clear a newer fault. Reopen after death uses last committed selection.

## Time and lifecycle

HTML checks wall-clock deadlines every 200 ms and on visibility return. Native proposal uses a monotonic elapsed clock including sleep. Display ceiling of positive remaining seconds, floor of elapsed overtime with + prefix and unbounded minutes. Pause stores exact remaining milliseconds. Resume creates a fresh deadline. Overtime uses the original goal instant even after late wake. Break starts only on selection. Completion never schedules focus.

Use one session ID plus interval sequence and boundary kind to deduplicate cues. Process each crossed boundary once, suppress missed cues while held or muted and cancel tails on End. Proposed cutoff for late alerts is one second pending listening review. A running owner serves fresh snapshots on rotation and foreground return. Attach to a surviving service before considering cold reset. Schedule output on the audio clock with preallocated buffers. Avoid disk, locks and UI calls on render callbacks.

## Proposed recovery and controls

Send deadline snapshots with native elapsed sample on changes and foreground return. JS interpolates locally between snapshots without tick messages. Reattach to live service before reading disk. Recents dismissal removes the view, leaves authorized ongoing playback and checkpoint intact. Confirm process death by absent prior owner and new process instance after recorded termination. Restore [checkpoint](DATA_MODEL.md) silently, settle elapsed boundaries without replay, keep paused time fixed and require visible user action before sound. Never depend on silent playback or service survival for timekeeping.

- In-app Pause freezes focus or break only. Ambience continues. Overtime cannot pause. End tears down timers, buffers, service and focus even though HTML merely attenuates sound. Stop Ready preview on background.
- System Pause silences this session only. The clock keeps its state and the saved in-app mute remains unchanged. End clears the temporary hold. If playback teardown removes the media session, headset Pause can be one-way until the user resumes visibly in the app. When available, Play clears only that transient pause with valid route, focus and lifecycle. Never override in-app mute. After a hold, process death or expired service require visible retry instead. System Stop means End. Omit digits from lock metadata when reading is hidden.
- On duck allow system attenuation without duplicate gain changes. Transient loss suspends sound. Resume on gain only for a previously playing, still eligible session on unchanged route without intervening mute or hold. Permanent loss or private route loss gates cues and mixer, releases playback resources and requires visible confirmation. Never alter device volume. Timer continues independently. Measure residual exposure per M0.
- At proposed M4 compare Apple playback versus ambient behavior under silent switch and lock, verify background audio mode, route removal, sleep-inclusive clock and interruption resume eligibility including shouldResume before restoring sound.
