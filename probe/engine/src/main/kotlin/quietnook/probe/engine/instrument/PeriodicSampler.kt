package quietnook.probe.engine.instrument

import quietnook.probe.engine.ProbeAudioConfig

/** The readings the logger samples; the Android side reads them from the live track and the system. */
interface SampleSource {
    /** The live track's underrun count, or a negative value when there is no track or the read failed. */
    fun underrunCount(): Long

    /** Writes the frame position and the time (ns from run start) to [out]; false when the read failed. */
    fun timestamp(out: LongArray): Boolean

    /** Writes `foreground`, `fgs_type`, `locked`, `music_volume`, `route_type`, `playing` to [out]; -1 when unavailable. */
    fun state(out: LongArray)

    /** Writes `battery_pct`, `charge_uah`, `temp_dc`, `plugged`, `pss_kb`, `gc_count`, `gc_bytes` to [out]; -1 when unavailable. */
    fun device(out: LongArray)
}

/**
 * Logger-thread sampling by elapsed time: underruns and state every second, the timestamp
 * every 10 s, the device at start and every 60 s. Each [tick] takes at most one sample per
 * kind that is due; a late tick leaves a gap and does not catch up. A failed reading is
 * recorded with `ok` 0, never skipped. It never waits for the render thread.
 */
class PeriodicSampler(
    private val source: SampleSource,
    private val sink: EventSink,
    private val underrunIntervalNs: Long = ProbeAudioConfig.UNDERRUN_INTERVAL_NS,
    private val timestampIntervalNs: Long = ProbeAudioConfig.TIMESTAMP_INTERVAL_NS,
    private val deviceIntervalNs: Long = ProbeAudioConfig.DEVICE_INTERVAL_NS,
) {
    init {
        require(underrunIntervalNs > 0 && timestampIntervalNs > 0 && deviceIntervalNs > 0) { "intervals must be positive" }
    }

    // State is sampled with the underruns: the blueprint gives both the same 1 s interval.
    private val v = LongArray(8)
    private var nextUnderrun = 0L
    private var nextTimestamp = 0L
    private var nextDevice = 0L
    private var lastGoodCount = -1L

    var failedUnderrunReads = 0L
        private set
    var failedTimestampReads = 0L
        private set

    /** Starts the schedule at elapsed time [now] and samples the device at once. */
    fun start(now: Long) {
        nextUnderrun = now + underrunIntervalNs
        nextTimestamp = now + timestampIntervalNs
        nextDevice = now + deviceIntervalNs
        sampleDevice(now)
    }

    fun tick(now: Long) {
        if (now >= nextUnderrun) {
            sampleUnderrun(now)
            sampleState(now)
            nextUnderrun = following(nextUnderrun, underrunIntervalNs, now)
        }
        if (now >= nextTimestamp) {
            sampleTimestamp(now)
            nextTimestamp = following(nextTimestamp, timestampIntervalNs, now)
        }
        if (now >= nextDevice) {
            sampleDevice(now)
            nextDevice = following(nextDevice, deviceIntervalNs, now)
        }
    }

    /**
     * Milliseconds from [now] until the next sample is due, rounded up, at least 1 and at most
     * [maxMs]. The logger waits this long, not a fixed second: a fixed wait after the work of each
     * tick drifts behind the grid and skips one sample every few hundred ticks.
     */
    fun millisUntilDue(now: Long, maxMs: Long = 1_000L): Long {
        val ns = minOf(nextUnderrun, nextTimestamp, nextDevice) - now
        if (ns <= 0) return 1L
        return ((ns + 999_999L) / 1_000_000L).coerceIn(1L, maxMs)
    }

    /** The first time on the grid of [due] and [interval] after [now]. */
    private fun following(due: Long, interval: Long, now: Long): Long = due + ((now - due) / interval + 1) * interval

    private fun sampleUnderrun(now: Long) {
        v.fill(0L)
        val count = runCatching { source.underrunCount() }.getOrDefault(-1L)
        if (count >= 0) {
            v[0] = 1
            v[1] = count
            v[2] = if (lastGoodCount >= 0) count - lastGoodCount else 0
            lastGoodCount = count
        } else {
            failedUnderrunReads++
            v[1] = -1
        }
        sink.accept(EventKind.UNDERRUN_SAMPLE, now, v, 0)
    }

    private fun sampleState(now: Long) {
        v.fill(-1L)
        runCatching { source.state(v) }
        sink.accept(EventKind.STATE_SAMPLE, now, v, 0)
    }

    private fun sampleTimestamp(now: Long) {
        v.fill(0L)
        val ok = runCatching { source.timestamp(v) }.getOrDefault(false)
        if (ok) {
            v[2] = v[1]
            v[1] = v[0]
            v[0] = 1
        } else {
            failedTimestampReads++
            v[0] = 0
            v[1] = -1
            v[2] = -1
        }
        for (i in 3 until v.size) v[i] = 0
        sink.accept(EventKind.TIMESTAMP, now, v, 0)
    }

    private fun sampleDevice(now: Long) {
        v.fill(-1L)
        runCatching { source.device(v) }
        sink.accept(EventKind.DEVICE_SAMPLE, now, v, 0)
    }
}
