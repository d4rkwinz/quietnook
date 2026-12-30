package quietnook.probe.engine.command

import quietnook.probe.engine.ProbeAudioConfig
import java.util.concurrent.atomic.AtomicLong
import java.util.concurrent.atomic.AtomicReference

/**
 * The lock-free command ring from the main thread to the render thread: one producer thread,
 * one consumer thread, [capacity] records of five longs (opcode, argument a, argument b, intent
 * ID, received time). The first thread that offers is the producer and the first that drains is
 * the consumer; any other thread gets [IllegalStateException] before the ring is touched.
 *
 * The producer writes the record fields, then publishes the tail with an ordered store; the
 * consumer reads the tail, then the fields. A full ring refuses at once and never waits.
 */
class CommandQueue(private val capacity: Int = ProbeAudioConfig.COMMAND_RING_RECORDS) {
    private val data = LongArray(capacity * ProbeAudioConfig.COMMAND_RECORD_LONGS)

    /** Next record to read; written only by the consumer. */
    private val head = AtomicLong()

    /** Next record to write; written only by the producer. */
    private val tail = AtomicLong()
    private val producer = AtomicReference<Thread?>()
    private val consumer = AtomicReference<Thread?>()

    /** Offers refused because the ring was full. Written by the producer only. */
    @Volatile
    var refused = 0L
        private set

    val size: Int get() = (tail.get() - head.get()).toInt()

    /** Appends one command, or returns false at once when the ring is full. */
    fun offer(op: Long, a: Long, b: Long, intentId: Long, receivedNs: Long): Boolean {
        claim(producer, "producer")
        val t = tail.get()
        if (t - head.get() >= capacity) {
            refused++
            return false
        }
        val i = (t % capacity).toInt() * ProbeAudioConfig.COMMAND_RECORD_LONGS
        data[i] = op
        data[i + 1] = a
        data[i + 2] = b
        data[i + 3] = intentId
        data[i + 4] = receivedNs
        tail.lazySet(t + 1)
        return true
    }

    /** Hands at most [max] waiting commands to [sink] in order and returns how many. */
    fun drain(sink: CommandSink, max: Int): Int {
        claim(consumer, "consumer")
        var h = head.get()
        val t = tail.get()
        var n = 0
        while (h < t && n < max) {
            val i = (h % capacity).toInt() * ProbeAudioConfig.COMMAND_RECORD_LONGS
            sink.accept(data[i], data[i + 1], data[i + 2], data[i + 3], data[i + 4])
            h++
            n++
            head.lazySet(h)
        }
        return n
    }

    private fun claim(owner: AtomicReference<Thread?>, role: String) {
        val me = Thread.currentThread()
        val current = owner.get()
        if (current === me) return
        if (current == null && owner.compareAndSet(null, me)) return
        throw IllegalStateException("the command ring has one $role thread")
    }
}
