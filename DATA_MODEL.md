# QuietNook proposed local model

One device-local record, singleton ID settings, schema 1, nonnegative monotonically increasing revision. Settings are required once introduced at M1. The checkpoint is optional and exists only for an unfinished session including completion awaiting Restart or End. M0 needs only the recovery checkpoint. Mix defaults below are illustrative. Freeze candidate defaults before testing. Use stable codes independent of translations.

| Field | Domain | Default |
|---|---|---|
| locale | vi or en | vi |
| room | R, C or L | R |
| focusMinutes | integer 10, 25, 45, 60 | 25 |
| breakMinutes | integer 3, 5, 10, 15 | 5 |
| hideDigits, muted | booleans | false, false |
| mixes | exactly one vector per room, five integers each 0–100 by slot | R [64,38,33,12,47], C [65,40,45,40,60], L [58,44,46,34,70] |

Active levels derive from mixes[room]. Bind each control to a stable localized role. When roles change, migrate by meaning or reset affected slots to documented defaults. Native slider values stay integer through save, load and display. Gains and break multipliers are derived. Example from revision 8 in C, set C1 to 30, select L, set L1 to 70. After three committed edits revision 11 opens L at 70. Returning to C reads 30. Selecting a quick break changes neither vector nor breakMinutes.

Propose one atomic DataStore record containing settings and an optional checkpoint. Serialize updates, flush final slider releases and sheet dismissal, persist normal break choice directly. Use revision for ordering only. Unit-test write failures, retries and unsupported versions with a fake store. Do not overwrite unknown schemas. On unreadable data disclose reset and use silent defaults. Disable cloud backup by proposal. Clearing app data, uninstall and device loss remove local state.

Checkpoint session ID, interval sequence, mode, phase, verified boot identity, elapsed and wall samples (ms), elapsed deadline for running or overtime, frozen remainder for paused intervals and last handled cue. Commit transitions before acknowledgement, atomically clear on End. Track failed writes internally and retry latest state. Only durable checkpoints support recovery. No tick writes. Same boot uses elapsed time including sleep. Wall sample is diagnostic only. Reboot or unverifiable boot identity invalidates session, preserves preferences and returns silent Ready with explanation. Validate access to boot identity on target devices. Never persist system Pause, preview, graph, sheet or playback authorization.
