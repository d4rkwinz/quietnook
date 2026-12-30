package quietnook.probe.engine.instrument

import quietnook.probe.engine.ProbeAudioConfig
import java.util.concurrent.atomic.AtomicLong
import java.util.concurrent.atomic.AtomicReference

/**
 * The lock-free ring of render events: the render thread records, the logger thread drains.
 * Records are ten longs (kind, time, eight values). Only render kinds are accepted, and only
 * from the first thread that records; anything else gets [IllegalStateException] before the
 * ring is touched. A full ring drops the record and counts it in [dropped]; it never waits.
 * Each loop gets a new ring.
 */
class RenderEventRing(private val capacity: Int = ProbeAudioConfig.RENDER_RING_RECORDS) {
    private val width = ProbeAudioConfig.RENDER_RECORD_LONGS
    private val data = LongArray(capacity * width)
    private val head = AtomicLong()
    private val tail = AtomicLong()
    private val producer = AtomicReference<Thread?>()

    @Volatile
    var dropped = 0L
        private set

    val size: Int get() = (tail.get() - head.get()).toInt()

    fun record(kind: Long, t: Long, v0: Long, v1: Long, v2: Long, v3: Long, v4: Long, v5: Long, v6: Long, v7: Long): Boolean {
        check(EventKind.isRender(kind)) { "kind $kind is not a render kind" }
        val me = Thread.currentThread()
        val owner = producer.get()
        if (owner !== me && !(owner == null && producer.compareAndSet(null, me))) {
            throw IllegalStateException("the render ring has one producer thread")
        }
        val tl = tail.get()
        if (tl - head.get() >= capacity) {
            dropped++
            return false
        }
        val i = (tl % capacity).toInt() * width
        data[i] = kind
        data[i + 1] = t
        data[i + 2] = v0
        data[i + 3] = v1
        data[i + 4] = v2
        data[i + 5] = v3
        data[i + 6] = v4
        data[i + 7] = v5
        data[i + 8] = v6
        data[i + 9] = v7
        tail.lazySet(tl + 1)
        return true
    }

    /** Hands at most [max] records to [sink] in order and returns how many. */
    fun drain(sink: EventSink, max: Int): Int {
        var h = head.get()
        val t = tail.get()
        var n = 0
        while (h < t && n < max) {
            val i = (h % capacity).toInt() * width
            sink.accept(data[i], data[i + 1], data, i + 2)
            h++
            n++
            head.lazySet(h)
        }
        return n
    }
}
