package quietnook.probe.engine.instrument

import android.util.Log
import quietnook.probe.engine.export.DeviceHeader
import quietnook.probe.engine.export.ExportWriter
import java.io.File
import java.io.FileOutputStream
import java.util.concurrent.CopyOnWriteArrayList

/**
 * The logger thread of one run. Every second, and at once when [flush] asks, it samples through
 * [sampler], drains the main event queue and every registered render ring, and writes the batch
 * to `<dir>/<run id>.jsonl` through an unbuffered stream, so a kill loses at most the last
 * undrained second. The first batch holds the header and the `device` record.
 */
class LoggerThread(
    private val file: File,
    private val runId: String,
    private val runStartNs: Long,
    private val engine: String,
    private val source: String,
    private val device: DeviceHeader,
    private val events: MainEventQueue,
    samples: SampleSource,
    private val clock: () -> Long,
) : Thread("probe-logger") {
    private class Ring(val ring: RenderEventRing) {
        @Volatile var ended = false
    }

    private val rings = CopyOnWriteArrayList<Ring>()
    private val batch = StringBuilder()
    private val writer = ExportWriter(batch, runStartNs)
    private val sampler = PeriodicSampler(samples, ::write)
    private val lock = Object()
    private var requested = 0L
    private var done = 0L

    /** Render drops of rings already removed. */
    private var droppedEarlier = 0L
    private var lastRenderDropped = 0L
    private var lastMainDropped = 0L

    /** Records refused by the writer, logged and counted. */
    @Volatile
    var writeErrors = 0L
        private set

    @Volatile
    var renderDropped = 0L
        private set

    init {
        isDaemon = true
    }

    /** Called on the main thread when a loop starts. */
    fun register(ring: RenderEventRing) {
        rings.add(Ring(ring))
    }

    /** Called on the main thread when the live loop has ended: its ring is removed once drained. */
    fun loopEnded() {
        for (r in rings) r.ended = true
    }

    /** Asks for a batch now and waits up to [timeoutMs] for it; true when it was written. */
    fun flush(timeoutMs: Long): Boolean {
        val deadline = System.currentTimeMillis() + timeoutMs
        synchronized(lock) {
            val ticket = ++requested
            lock.notifyAll()
            while (done < ticket) {
                val left = deadline - System.currentTimeMillis()
                if (left <= 0) return false
                lock.wait(left)
            }
            return true
        }
    }

    override fun run() {
        val out = try {
            file.parentFile?.mkdirs()
            FileOutputStream(file, true)
        } catch (e: Exception) {
            Log.w(TAG, "the run file cannot be opened; records are not kept")
            null
        }
        guarded { writer.header(runId, engine, source) }
        guarded { writer.device(device) }
        sampler.start(clock())
        while (true) {
            val ticket: Long
            synchronized(lock) {
                // Until the next sample is due, so the samples stay on the 1 s grid.
                if (requested == done) lock.wait(sampler.millisUntilDue(clock()))
                ticket = requested
            }
            sampler.tick(clock())
            events.drain(::write, Int.MAX_VALUE)
            for (r in rings) {
                val ended = r.ended
                r.ring.drain(::write, Int.MAX_VALUE)
                if (ended && r.ring.size == 0) {
                    droppedEarlier += r.ring.dropped
                    rings.remove(r)
                }
            }
            recordDrops()
            if (batch.isNotEmpty() && out != null) {
                try {
                    out.write(batch.toString().toByteArray(Charsets.UTF_8))
                } catch (e: Exception) {
                    Log.w(TAG, "a batch could not be written; playback continues")
                }
            }
            batch.setLength(0)
            synchronized(lock) {
                done = ticket
                lock.notifyAll()
            }
        }
    }

    private fun recordDrops() {
        var render = droppedEarlier
        for (r in rings) render += r.ring.dropped
        renderDropped = render
        val main = events.dropped
        if (render != lastRenderDropped || main != lastMainDropped) {
            lastRenderDropped = render
            lastMainDropped = main
            val v = LongArray(8)
            v[0] = render
            v[1] = main
            write(EventKind.EVENTS_DROPPED, clock(), v, 0)
        }
    }

    private fun write(kind: Long, t: Long, v: LongArray, off: Int) {
        guarded { writer.event(kind, t, v, off) }
    }

    private inline fun guarded(block: () -> Unit) {
        try {
            block()
        } catch (e: IllegalArgumentException) {
            writeErrors++
            Log.w(TAG, "a record was refused by the export allowlist")
        }
    }

    private companion object {
        const val TAG = "QuietNookProbe"
    }
}
