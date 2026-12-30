package quietnook.probe.engine.instrument

import quietnook.probe.engine.ProbeAudioConfig

/**
 * The main thread's event queue: locked, bounded at [capacity] records, drop and count when
 * full. It takes main kinds only; a render or logger kind is refused with
 * [IllegalArgumentException].
 */
class MainEventQueue(private val capacity: Int = ProbeAudioConfig.MAIN_QUEUE_CAPACITY) {
    private val width = ProbeAudioConfig.RENDER_RECORD_LONGS
    private val data = LongArray(capacity * width)
    private val out = LongArray(width)
    private var head = 0L
    private var tail = 0L
    private val lock = Any()

    @Volatile
    var dropped = 0L
        private set

    val size: Int get() = synchronized(lock) { (tail - head).toInt() }

    fun offer(kind: Long, t: Long, vararg values: Long): Boolean {
        require(EventKind.isMain(kind)) { "kind $kind is not a main-thread kind" }
        require(values.size <= width - 2) { "at most ${width - 2} values" }
        synchronized(lock) {
            if (tail - head >= capacity) {
                dropped++
                return false
            }
            val i = (tail % capacity).toInt() * width
            data.fill(0L, i, i + width)
            data[i] = kind
            data[i + 1] = t
            values.copyInto(data, i + 2)
            tail++
            return true
        }
    }

    /** Hands at most [max] records to [sink] in order, outside the lock, and returns how many. */
    fun drain(sink: EventSink, max: Int): Int {
        var n = 0
        while (n < max) {
            synchronized(lock) {
                if (head == tail) return n
                val i = (head % capacity).toInt() * width
                data.copyInto(out, 0, i, i + width)
                head++
            }
            sink.accept(out[0], out[1], out, 2)
            n++
        }
        return n
    }
}
