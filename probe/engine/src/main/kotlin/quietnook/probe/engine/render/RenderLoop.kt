package quietnook.probe.engine.render

import quietnook.probe.core.RoomId
import quietnook.probe.engine.ProbeAudioConfig
import quietnook.probe.engine.command.CommandQueue
import quietnook.probe.engine.command.CommandSink
import quietnook.probe.engine.command.CommandValidator
import quietnook.probe.engine.command.Op
import quietnook.probe.engine.instrument.EventKind
import quietnook.probe.engine.instrument.RenderEventRing
import java.util.concurrent.atomic.AtomicBoolean
import kotlin.math.log10
import kotlin.math.sqrt

/**
 * One render loop, run on the render thread. Per block: drain the command ring and apply each
 * command to [target], render one block, and write it to [sink], completing short writes. Every
 * [statsFrames] frames it records `render_stats`. A negative write, or three writes in a row that
 * return 0 without Stop, records `write_short` and ends the loop with `write_error`; the [stop]
 * flag ends it with `stopped`. The sink is released in
 * `finally`, then `loop_ended` is recorded. Nothing is allocated per block.
 */
class RenderLoop(
    private val target: MixTarget,
    private val sink: AudioSink,
    private val commands: CommandQueue,
    private val events: RenderEventRing,
    private val wallClock: NanoClock,
    private val cpuClock: NanoClock,
    private val stop: AtomicBoolean,
    private val blockFrames: Int = ProbeAudioConfig.BLOCK_FRAMES,
    private val statsFrames: Long = ProbeAudioConfig.RENDER_STATS_FRAMES,
) : CommandSink {
    private val buf = FloatArray(blockFrames)
    private val presetLevels = ProbeAudioConfig.PRESET_LEVELS.toIntArray()
    private val rooms = RoomId.values()

    /** Short writes in this loop, including the write that returned an error. */
    @Volatile
    var shortWrites = 0L
        private set

    @Volatile
    var framesWritten = 0L
        private set

    private var intervalFrames = 0L
    private var intervalWallStart = 0L
    private var intervalCpuStart = 0L
    private var worstBlockNs = 0L
    private var peak = 0f
    private var sumSquares = 0.0

    fun run(): LoopEnd {
        var end = LoopEnd.WRITE_ERROR
        try {
            startInterval()
            end = blocks()
        } finally {
            sink.release()
            events.record(EventKind.LOOP_ENDED, wallClock.now(), end.code, 0, 0, 0, 0, 0, 0, 0)
        }
        return end
    }

    private fun blocks(): LoopEnd {
        var zeroWrites = 0
        while (!stop.get()) {
            commands.drain(this, ProbeAudioConfig.COMMAND_RING_RECORDS)

            val before = wallClock.now()
            target.render(buf, blockFrames)
            val took = wallClock.now() - before
            if (took > worstBlockNs) worstBlockNs = took
            measure()

            var off = 0
            while (off < blockFrames) {
                val requested = blockFrames - off
                val n = sink.write(buf, off, requested)
                if (n < 0) {
                    shortWrites++
                    events.record(EventKind.WRITE_SHORT, wallClock.now(), requested.toLong(), n.toLong(), 0, 0, 0, 0, 0, 0)
                    return LoopEnd.WRITE_ERROR
                }
                if (n < requested) {
                    shortWrites++
                    events.record(EventKind.WRITE_SHORT, wallClock.now(), requested.toLong(), n.toLong(), 0, 0, 0, 0, 0, 0)
                    // A write returned by pause() is short; the rest is dropped only when stopping.
                    if (stop.get()) {
                        framesWritten += n
                        return LoopEnd.STOPPED
                    }
                    // A blocking write returns 0 only after pause; without Stop, a few in a row
                    // would spin at audio priority and fill the event ring, so the loop ends.
                    if (n == 0 && ++zeroWrites >= MAX_ZERO_WRITES) return LoopEnd.WRITE_ERROR
                }
                if (n > 0) zeroWrites = 0
                off += n
                framesWritten += n
            }

            intervalFrames += blockFrames
            if (intervalFrames >= statsFrames) {
                recordStats()
                startInterval()
            }
        }
        return LoopEnd.STOPPED
    }

    /** Applies one command between blocks; a command with values out of range is skipped. */
    override fun accept(op: Long, a: Long, b: Long, intentId: Long, receivedNs: Long) {
        when (op) {
            Op.LEVEL -> {
                if (!CommandValidator.validLevel(a, b)) return
                target.setLevel(a.toInt(), b.toInt())
            }
            Op.ROOM -> {
                if (!CommandValidator.validRoom(a)) return
                target.switchRoom(rooms[a.toInt()])
            }
            Op.MUTE -> {
                if (!CommandValidator.validMute(a)) return
                target.setMuted(a == 1L)
            }
            Op.PRESET -> {
                target.switchRoom(ProbeAudioConfig.PRESET_ROOM)
                for (slot in presetLevels.indices) target.setLevel(slot, presetLevels[slot])
                target.setMuted(ProbeAudioConfig.PRESET_MUTED)
            }
            else -> return
        }
        events.record(EventKind.COMMAND_APPLIED, wallClock.now(), op, a, b, intentId, receivedNs, 0, 0, 0)
    }

    private fun measure() {
        var p = peak
        var s = sumSquares
        for (i in 0 until blockFrames) {
            val x = buf[i]
            val m = if (x < 0f) -x else x
            if (m > p) p = m
            s += (x * x).toDouble()
        }
        peak = p
        sumSquares = s
    }

    private fun startInterval() {
        intervalFrames = 0
        intervalWallStart = wallClock.now()
        intervalCpuStart = cpuClock.now()
        worstBlockNs = 0
        peak = 0f
        sumSquares = 0.0
    }

    private fun recordStats() {
        val rms = sqrt(sumSquares / intervalFrames)
        events.record(
            EventKind.RENDER_STATS,
            wallClock.now(),
            target.framesRendered,
            cpuClock.now() - intervalCpuStart,
            wallClock.now() - intervalWallStart,
            worstBlockNs,
            milliDb(peak.toDouble()),
            milliDb(rms),
            target.activeBusCount.toLong(),
            target.busesStarted.toLong(),
        )
    }

    /** dBFS times 1 000, floored at -200 dB for silence. */
    private fun milliDb(x: Double): Long = if (x <= 1e-10) SILENCE_MDB else (20_000.0 * log10(x)).toLong()

    private companion object {
        const val SILENCE_MDB = -200_000L

        /** Writes that return 0 in a row, without Stop, after which the loop ends with `write_error`. */
        const val MAX_ZERO_WRITES = 3
    }
}
