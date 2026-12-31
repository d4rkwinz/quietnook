package quietnook.probe.engine.export

import quietnook.probe.engine.instrument.EventKind

/**
 * The export allowlist (blueprint, "Export"): schema `quietnook.probe.export/1`, the kinds and
 * their fields in order. Nothing outside it is written. Enum fields are written as strings.
 */
object ExportSchema {
    const val SCHEMA = "quietnook.probe.export/1"

    val FIELDS: Map<String, List<String>> = linkedMapOf(
        "device" to listOf("manufacturer", "model", "release", "sdk", "build_id", "security_patch"),
        "run_start" to emptyList(),
        "prev_exit" to listOf("reason", "status", "importance"),
        "service" to listOf("state", "fgs_type"),
        "screen" to listOf("on", "locked"),
        "power" to listOf("connected"),
        "route" to listOf("type"),
        "play" to listOf("intent_id"),
        "stop" to listOf("intent_id"),
        "command_applied" to listOf("op", "a", "b", "intent_id", "t_received"),
        "command_refused" to listOf("op", "reason"),
        "play_refused_background" to emptyList(),
        "track" to listOf("buffer_frames", "sample_rate"),
        "render_stats" to listOf("frames", "cpu_ns", "wall_ns", "worst_block_ns", "peak_mdb", "rms_mdb", "active_buses", "buses_started"),
        "write_short" to listOf("requested", "written"),
        "loop_ended" to listOf("reason"),
        "underrun_sample" to listOf("ok", "count", "delta"),
        "state_sample" to listOf("foreground", "fgs_type", "locked", "music_volume", "route_type", "playing"),
        "timestamp" to listOf("ok", "frame_position", "ts_ns"),
        "device_sample" to listOf("battery_pct", "charge_uah", "temp_dc", "plugged", "pss_kb", "gc_count", "gc_bytes"),
        "events_dropped" to listOf("render", "main"),
    )

    /** Strings of `op` by `Op` code; `play` appears only in `command_refused`. */
    private val OPS = listOf("level", "room", "mute", "preset", "play")

    /** Enum fields by "kind.field": the value at index n is the string for code n. */
    val ENUMS: Map<String, List<String>> = mapOf(
        "service.state" to listOf("created", "foreground", "background", "destroyed"),
        "command_applied.op" to OPS,
        "command_refused.op" to OPS,
        "command_refused.reason" to listOf("invalid", "queue_full", "not_visible", "not_ended"),
        "loop_ended.reason" to listOf("stopped", "write_error", "start_failed"),
    )

    private val KIND_NAMES: Map<Long, String> = mapOf(
        EventKind.COMMAND_APPLIED to "command_applied",
        EventKind.RENDER_STATS to "render_stats",
        EventKind.WRITE_SHORT to "write_short",
        EventKind.TRACK to "track",
        EventKind.LOOP_ENDED to "loop_ended",
        EventKind.RUN_START to "run_start",
        EventKind.PREV_EXIT to "prev_exit",
        EventKind.SERVICE to "service",
        EventKind.SCREEN to "screen",
        EventKind.POWER to "power",
        EventKind.ROUTE to "route",
        EventKind.PLAY to "play",
        EventKind.STOP to "stop",
        EventKind.COMMAND_REFUSED to "command_refused",
        EventKind.PLAY_REFUSED_BACKGROUND to "play_refused_background",
        EventKind.UNDERRUN_SAMPLE to "underrun_sample",
        EventKind.STATE_SAMPLE to "state_sample",
        EventKind.TIMESTAMP to "timestamp",
        EventKind.DEVICE_SAMPLE to "device_sample",
        EventKind.EVENTS_DROPPED to "events_dropped",
    )

    fun kindName(code: Long): String? = KIND_NAMES[code]
}
