package quietnook.probe.engine.instrument

/**
 * Event kind codes. Each kind has one writer thread (blueprint, "Threads and sources"):
 * render kinds go through the render ring, main kinds through the main event queue, and logger
 * kinds straight from the logger thread to the export.
 */
object EventKind {
    const val COMMAND_APPLIED = 1L
    const val RENDER_STATS = 2L
    const val WRITE_SHORT = 3L
    const val TRACK = 4L
    const val LOOP_ENDED = 5L

    const val RUN_START = 10L
    const val PREV_EXIT = 11L
    const val SERVICE = 12L
    const val SCREEN = 13L
    const val POWER = 14L
    const val ROUTE = 15L
    const val PLAY = 16L
    const val STOP = 17L
    const val COMMAND_REFUSED = 18L
    const val PLAY_REFUSED_BACKGROUND = 19L

    const val UNDERRUN_SAMPLE = 20L
    const val STATE_SAMPLE = 21L
    const val TIMESTAMP = 22L
    const val DEVICE_SAMPLE = 23L
    const val EVENTS_DROPPED = 24L

    val RENDER_KINDS: List<Long> = listOf(COMMAND_APPLIED, RENDER_STATS, WRITE_SHORT, TRACK, LOOP_ENDED)
    val MAIN_KINDS: List<Long> = listOf(
        RUN_START, PREV_EXIT, SERVICE, SCREEN, POWER, ROUTE, PLAY, STOP, COMMAND_REFUSED, PLAY_REFUSED_BACKGROUND,
    )
    val LOGGER_KINDS: List<Long> = listOf(UNDERRUN_SAMPLE, STATE_SAMPLE, TIMESTAMP, DEVICE_SAMPLE, EVENTS_DROPPED)

    /** Without a collection lookup, so the render thread allocates nothing. */
    fun isRender(kind: Long): Boolean = kind >= COMMAND_APPLIED && kind <= LOOP_ENDED
    fun isMain(kind: Long): Boolean = kind >= RUN_START && kind <= PLAY_REFUSED_BACKGROUND
    fun isLogger(kind: Long): Boolean = kind >= UNDERRUN_SAMPLE && kind <= EVENTS_DROPPED
}

/** Receives records as (kind, time, eight values starting at [off] in [v]). */
fun interface EventSink {
    fun accept(kind: Long, t: Long, v: LongArray, off: Int)
}
