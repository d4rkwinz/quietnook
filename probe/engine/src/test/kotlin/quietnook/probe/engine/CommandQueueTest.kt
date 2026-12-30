// CommandQueueTest: the lock-free command ring from the main thread to the render thread.
// Engineering evidence only: JVM results on a desktop machine. They do not count for QN-01,
// QN-02 or any M0 threshold; those need a physical phone. Run on an arm64 machine, where a
// missing memory barrier shows more often than on x86.
package quietnook.probe.engine

import quietnook.probe.engine.command.CommandQueue
import quietnook.probe.engine.command.CommandSink
import java.util.concurrent.atomic.AtomicReference
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertNotNull
import kotlin.test.assertNull
import kotlin.test.assertTrue

class CommandQueueTest {
    // Every field is derived from the sequence number, so a torn or stale record shows.
    private fun op(seq: Long) = seq % 7
    private fun a(seq: Long) = seq * 3
    private fun b(seq: Long) = seq xor 0x5555L
    private fun intent(seq: Long) = seq + 1_000_000_000L
    private fun received(seq: Long) = seq * 11

    private fun offer(q: CommandQueue, seq: Long) = q.offer(op(seq), a(seq), b(seq), intent(seq), received(seq))

    /** Checks each drained record against the next expected sequence number. */
    private inner class Checker : CommandSink {
        var next = 0L
        var error: String? = null

        override fun accept(op: Long, a: Long, b: Long, intentId: Long, receivedNs: Long) {
            val s = next
            if (error == null && (op != op(s) || a != a(s) || b != b(s) || intentId != intent(s) || receivedNs != received(s))) {
                error = "record $s arrived as op=$op a=$a b=$b intent=$intentId received=$receivedNs"
            }
            next++
        }
    }

    private fun twoThreads(n: Long, slowProducer: Boolean, slowConsumer: Boolean) {
        val q = CommandQueue()
        val checker = Checker()
        val failure = AtomicReference<Throwable?>(null)
        val deadline = System.nanoTime() + 60_000_000_000L
        val consumer = Thread({
            try {
                while (checker.next < n && System.nanoTime() < deadline) {
                    val got = q.drain(checker, 64)
                    if (got == 0) Thread.onSpinWait()
                    if (slowConsumer && checker.next % 1_000 == 0L) busyWait(50_000)
                }
            } catch (e: Throwable) {
                failure.set(e)
            }
        }, "consumer")
        val producer = Thread({
            try {
                var seq = 0L
                while (seq < n && System.nanoTime() < deadline) {
                    if (offer(q, seq)) {
                        seq++
                        if (slowProducer && seq % 1_000 == 0L) busyWait(50_000)
                    } else {
                        Thread.onSpinWait()
                    }
                }
            } catch (e: Throwable) {
                failure.set(e)
            }
        }, "producer")
        consumer.start()
        producer.start()
        producer.join(61_000)
        consumer.join(61_000)
        assertNull(failure.get())
        assertNull(checker.error)
        assertEquals(n, checker.next, "the consumer must receive every command exactly once")
        assertEquals(0, q.size)
    }

    @Test
    fun twoThreadsDeliverEveryCommandOnceInOrder() = twoThreads(1_000_000, slowProducer = false, slowConsumer = false)

    @Test
    fun twoThreadsWithSlowProducer() = twoThreads(1_000_000, slowProducer = true, slowConsumer = false)

    @Test
    fun twoThreadsWithSlowConsumer() = twoThreads(1_000_000, slowProducer = false, slowConsumer = true)

    @Test
    fun fullQueueRefusesWithoutBlocking() {
        val q = CommandQueue()
        for (seq in 0L until ProbeAudioConfig.COMMAND_RING_RECORDS) assertTrue(offer(q, seq))
        assertEquals(ProbeAudioConfig.COMMAND_RING_RECORDS, q.size)
        val start = System.nanoTime()
        assertFalse(offer(q, 999))
        assertTrue(System.nanoTime() - start < 50_000_000L, "a refused offer returns at once")
        assertEquals(1L, q.refused)
        val checker = Checker()
        assertEquals(1, q.drain(checker, 1))
        assertNull(checker.error, "the next drained command is the oldest one")
        assertEquals(1L, checker.next)
    }

    @Test
    fun secondProducerThreadIsRefused() {
        val q = CommandQueue()
        assertTrue(offer(q, 0))
        val thrown = onThread("second producer") { offer(q, 1) }
        assertNotNull(thrown)
        assertTrue(thrown is IllegalStateException, "got $thrown")
        assertEquals(1, q.size, "the ring is unchanged")
        assertTrue(offer(q, 1), "the recorded producer still offers")
    }

    @Test
    fun secondConsumerThreadIsRefused() {
        val q = CommandQueue()
        assertTrue(offer(q, 0))
        assertTrue(offer(q, 1))
        val checker = Checker()
        assertEquals(1, q.drain(checker, 1))
        val thrown = onThread("second consumer") { q.drain(Checker(), 1) }
        assertNotNull(thrown)
        assertTrue(thrown is IllegalStateException, "got $thrown")
        assertEquals(1, q.size, "the ring is unchanged")
    }

    @Test
    fun drainAllocatesNothing() {
        Alloc.assertTestJvmFlags()
        val q = CommandQueue()
        val checker = Checker()
        // Warm-up, then measure the drains only; this thread is producer and consumer.
        for (round in 0 until 200) {
            for (i in 0 until 100) offer(q, checker.next + i)
            q.drain(checker, 100)
        }
        val readCost = Alloc.readCost()
        var allocated = 0L
        for (round in 0 until 2_000) {
            for (i in 0 until 100) offer(q, checker.next + i)
            val before = Alloc.current()
            q.drain(checker, 100)
            allocated += Alloc.current() - before - readCost
        }
        assertNull(checker.error)
        println("drain: 200 000 commands drained, $allocated bytes allocated beyond the counter reads")
        assertTrue(allocated <= 0, "drain allocated $allocated bytes")
    }
}
