// EventRingTest: the render event ring (render thread only) and the main-thread event queue.
// Engineering evidence only: JVM results on a desktop machine. They do not count for QN-01,
// QN-02 or any M0 threshold; those need a physical phone.
package quietnook.probe.engine

import quietnook.probe.engine.instrument.EventKind
import quietnook.probe.engine.instrument.EventSink
import quietnook.probe.engine.instrument.MainEventQueue
import quietnook.probe.engine.instrument.RenderEventRing
import java.util.concurrent.atomic.AtomicReference
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertFalse
import kotlin.test.assertNotNull
import kotlin.test.assertNull
import kotlin.test.assertTrue

class EventRingTest {
    /** Collects drained records as (kind, time, eight values). */
    private class Collector : EventSink {
        val records = ArrayList<LongArray>()
        override fun accept(kind: Long, t: Long, v: LongArray, off: Int) {
            val r = LongArray(10)
            r[0] = kind
            r[1] = t
            System.arraycopy(v, off, r, 2, 8)
            records += r
        }
    }

    private fun record(ring: RenderEventRing, seq: Long): Boolean = ring.record(
        EventKind.RENDER_STATS, seq, seq + 1, seq + 2, seq + 3, seq + 4, seq + 5, seq + 6, seq + 7, seq + 8,
    )

    @Test
    fun fullRingDropsAndCountsWithoutBlocking() {
        val ring = RenderEventRing()
        for (seq in 0L until ProbeAudioConfig.RENDER_RING_RECORDS) assertTrue(record(ring, seq))
        val start = System.nanoTime()
        assertFalse(record(ring, 99_999))
        assertTrue(System.nanoTime() - start < 50_000_000L, "a full ring drops at once")
        assertEquals(1L, ring.dropped)
        val c = Collector()
        assertEquals(ProbeAudioConfig.RENDER_RING_RECORDS, ring.drain(c, Int.MAX_VALUE))
        assertEquals(0L, c.records.first()[1], "the oldest record is kept, the newest dropped")

        val main = MainEventQueue()
        repeat(ProbeAudioConfig.MAIN_QUEUE_CAPACITY) { assertTrue(main.offer(EventKind.SCREEN, it.toLong(), 0, 1)) }
        assertFalse(main.offer(EventKind.SCREEN, 9_999, 1, 0))
        assertEquals(1L, main.dropped)
    }

    @Test
    fun recordsArriveInOrderAcrossThreads() {
        val ring = RenderEventRing()
        val n = 200_000L
        val error = AtomicReference<String?>(null)
        var received = 0L
        val sink = object : EventSink {
            override fun accept(kind: Long, t: Long, v: LongArray, off: Int) {
                val s = received
                var ok = kind == EventKind.RENDER_STATS && t == s
                for (i in 0 until 8) ok = ok && v[off + i] == s + 1 + i
                if (!ok && error.get() == null) error.set("record $s arrived as kind=$kind t=$t")
                received++
            }
        }
        val consumer = Thread({
            val deadline = System.nanoTime() + 30_000_000_000L
            while (received < n && System.nanoTime() < deadline) {
                if (ring.drain(sink, 256) == 0) Thread.onSpinWait()
            }
        }, "logger")
        val producer = Thread({
            var seq = 0L
            while (seq < n) if (record(ring, seq)) seq++ else Thread.onSpinWait()
        }, "render")
        consumer.start()
        producer.start()
        producer.join(31_000)
        consumer.join(31_000)
        assertNull(error.get())
        assertEquals(n, received)
    }

    @Test
    fun everyRenderKindRoundTripsAllFields() {
        val ring = RenderEventRing()
        for ((i, kind) in EventKind.RENDER_KINDS.withIndex()) {
            val base = 1_000L * (i + 1)
            assertTrue(ring.record(kind, base, base + 1, -(base + 2), base + 3, Long.MAX_VALUE - i, Long.MIN_VALUE + i, base + 6, base + 7, base + 8))
        }
        val c = Collector()
        assertEquals(EventKind.RENDER_KINDS.size, ring.drain(c, Int.MAX_VALUE))
        for ((i, kind) in EventKind.RENDER_KINDS.withIndex()) {
            val base = 1_000L * (i + 1)
            val expected = longArrayOf(kind, base, base + 1, -(base + 2), base + 3, Long.MAX_VALUE - i, Long.MIN_VALUE + i, base + 6, base + 7, base + 8)
            assertEquals(expected.toList(), c.records[i].toList(), "kind $kind")
        }
    }

    @Test
    fun secondProducerThreadIsRefused() {
        val ring = RenderEventRing()
        assertTrue(record(ring, 0))
        val thrown = onThread("second render thread") { record(ring, 1) }
        assertNotNull(thrown)
        assertTrue(thrown is IllegalStateException, "got $thrown")
        assertEquals(1, ring.size, "the ring is unchanged")
    }

    @Test
    fun mainThreadEventsNeverEnterTheRenderRing() {
        val ring = RenderEventRing()
        for (kind in EventKind.MAIN_KINDS + EventKind.LOGGER_KINDS) {
            assertFailsWith<IllegalStateException>("kind $kind") { ring.record(kind, 1, 0, 0, 0, 0, 0, 0, 0, 0) }
        }
        assertEquals(0, ring.size, "the ring is unchanged")
        assertEquals(0L, ring.dropped)

        // The main queue takes main kinds only.
        val main = MainEventQueue()
        for (kind in EventKind.RENDER_KINDS) assertFailsWith<IllegalArgumentException> { main.offer(kind, 1) }
        assertTrue(main.offer(EventKind.PLAY, 5, 77))
        assertEquals(1, main.size)
    }
}
