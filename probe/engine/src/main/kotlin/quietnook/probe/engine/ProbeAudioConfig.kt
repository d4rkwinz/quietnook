package quietnook.probe.engine

import quietnook.probe.core.ProbeProfile
import quietnook.probe.core.RoomId

/**
 * The declared audio values of the M0 probe engine (blueprint, "Declared audio values").
 * Probe values, not product values. This object holds no Android types, so the JVM tests read it.
 */
object ProbeAudioConfig {
    /** The core profile every loop's mixer is built from: 48 000 Hz, 480-frame blocks, bed on. */
    val profile: ProbeProfile = ProbeProfile()

    const val SAMPLE_RATE = 48_000
    const val CHANNEL_COUNT = 1

    /** A mono `ENCODING_PCM_FLOAT` frame is one 4-byte float. */
    const val BYTES_PER_FRAME = 4
    const val BLOCK_FRAMES = 480

    /** 9 600 frames (200 ms) of mono float. */
    const val MIN_BUFFER_BYTES = 9_600 * BYTES_PER_FRAME

    const val COMMAND_RING_RECORDS = 256
    const val COMMAND_RECORD_LONGS = 5
    const val RENDER_RING_RECORDS = 4_096
    const val RENDER_RECORD_LONGS = 10
    const val MAIN_QUEUE_CAPACITY = 1_024

    const val UNDERRUN_INTERVAL_NS = 1_000_000_000L
    const val STATE_INTERVAL_NS = 1_000_000_000L
    const val TIMESTAMP_INTERVAL_NS = 10_000_000_000L
    const val DEVICE_INTERVAL_NS = 60_000_000_000L
    const val RENDER_STATS_FRAMES = 48_000L

    val PRESET_ROOM: RoomId = RoomId.PORCH_STANDIN
    val PRESET_LEVELS: List<Int> = listOf(64, 38, 33, 12, 47)
    const val PRESET_MUTED = false

    /**
     * The track buffer in bytes: the larger of the platform minimum ([minBufferBytes], from
     * `AudioTrack.getMinBufferSize`, which returns bytes) and [MIN_BUFFER_BYTES].
     *
     * @throws IllegalArgumentException if [minBufferBytes] is negative (an error code).
     */
    fun bufferBytes(minBufferBytes: Int): Int {
        require(minBufferBytes >= 0) { "getMinBufferSize returned the error $minBufferBytes" }
        return maxOf(minBufferBytes, MIN_BUFFER_BYTES)
    }
}
