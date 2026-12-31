// PeriodicSamplerTest: the logger samples underruns and state every second, the timestamp every
// 10 s and the device at start and every 60 s, by elapsed time, and records failed reads.
// Engineering evidence only: JVM results on a desktop machine with a manual clock and fake
// readings. They do not count for QN-01, QN-02 or any M0 threshold; those need a physical phone.
package quietnook.probe.engine

import quietnook.probe.engine.command.CommandQueue
import quietnook.probe.engine.instrument.EventKind
import quietnook.probe.engine.instrument.EventSink
import quietnook.probe.engine.instrument.PeriodicSampler
import quietnook.probe.engine.instrument.RenderEventRing
import quietnook.probe.engine.instrument.SampleSource
import quietnook.probe.engine.render.AudioSink
import quietnook.probe.engine.render.NanoClock
import quietnook.probe.engine.render.RenderLoop
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertTrue

class PeriodicSamplerTest {
    private val second = 1_000_000_000L
    private val start = 7 * second

    private class Records : EventSink {
        val all = ArrayList<LongArray>()
        override fun accept(kind: Long, t: Long, v: LongArray, off: Int) {
            all += LongArray(10).also { it[0] = kind; it[1] = t; System.arraycopy(v, off, it, 2, 8) }
        }
        fun of(kind: Long) = all.filter { it[0] == kind }
    }

    /** Fake readings: underrun counts in order, timestamps that fail on the listed calls. */
    private open class FakeSource(
        private val counts: List<Long> = emptyList(),
        private val failingTimestampCalls: Set<Int> = emptySet(),
    ) : SampleSource {
        var underrunCalls = 0
        var timestampCalls = 0
        var stateCalls = 0
        var deviceCalls = 0
        override fun underrunCount(): Long = counts.getOrElse(underrunCalls++) { -1L }
        override fun timestamp(out: LongArray): Boolean {
            val call = timestampCalls++
            if (call in failingTimestampCalls) return false
            out[0] = 480L * (call + 1)
            out[1] = 1_000L * (call + 1)
            return true
        }
        override fun state(out: LongArray) {
            stateCalls++
            for (i in 0 until 6) out[i] = i.toLong()
        }
        override fun device(out: LongArray) {
            deviceCalls++
            for (i in 0 until 7) out[i] = 100L + i
        }
    }

    @Test
    fun underrunDeltaIsRecordedEverySecondOfElapsedTime() {
        val source = FakeSource(counts = listOf(0, 0, 3, -1, 5))
        val out = Records()
        val sampler = PeriodicSampler(source, out)
        sampler.start(start)
        // Ticks more often than once a second sample only when a second of elapsed time is due.
        for (ms in listOf(250L, 500, 999, 1_000, 1_400, 2_000, 2_999, 3_000)) sampler.tick(start + ms * 1_000_000)
        // A late tick takes one sample and leaves a gap: no catch-up burst.
        sampler.tick(start + 5_500_000_000L)
        sampler.tick(start + 6_000_000_000L)

        val u = out.of(EventKind.UNDERRUN_SAMPLE)
        assertEquals(listOf(1_000L, 2_000, 3_000, 5_500, 6_000).map { start + it * 1_000_000 }, u.map { it[1] }, "no sample at 4 s, one at the late tick")
        assertEquals(listOf(1L, 1, 1, 0, 1), u.map { it[2] }, "ok")
        assertEquals(listOf(0L, 0, 3, -1, 5), u.map { it[3] }, "count")
        assertEquals(listOf(0L, 0, 3, 0, 2), u.map { it[4] }, "delta from the last good count")
        assertEquals(5, out.of(EventKind.STATE_SAMPLE).size, "state is sampled with every underrun sample")
        assertEquals(listOf(0L, 1, 2, 3, 4, 5), out.of(EventKind.STATE_SAMPLE)[0].slice(2..7))
        assertEquals(1L, sampler.failedUnderrunReads)
    }

    @Test
    fun waitingUntilDueKeepsOneSamplePerSecondWhenEachTickTakesTime() {
        val out = Records()
        val sampler = PeriodicSampler(FakeSource(), out)
        var now = start
        sampler.start(now)
        // The logger's loop: wait as the sampler says, tick, then 5 ms of draining and writing.
        // A fixed 1 s wait after that work would fall behind and skip a grid second about every
        // 200 s, too few samples for the trial reader's coverage rule over a 3 700 s window.
        val end = start + 3_700 * second
        while (now < end) {
            now += sampler.millisUntilDue(now) * 1_000_000
            sampler.tick(now)
            now += 5_000_000
        }
        val s = out.of(EventKind.STATE_SAMPLE)
        assertTrue(s.size >= 3_699, "one state sample per second, got ${s.size}")
        assertTrue(s.zipWithNext().all { (a, b) -> b[1] - a[1] <= second + 10_000_000 }, "no gap above 1.01 s")
        val fresh = PeriodicSampler(FakeSource(), Records()).also { it.start(start) }
        assertEquals(1_000L, fresh.millisUntilDue(start), "at most 1 s")
        assertEquals(1L, fresh.millisUntilDue(start + 999_999_999), "rounded up")
        assertEquals(1L, fresh.millisUntilDue(start + 3 * second), "overdue: at least 1 ms, never 0, which would wait forever")
    }

    @Test
    fun samplesContinueWhileRenderStalls() {
        // A render loop that stalls inside its first write and never comes back until the end.
        val stall = CountDownLatch(1)
        val writing = CountDownLatch(1)
        val stop = AtomicBoolean(false)
        val sink = object : AudioSink {
            override fun write(buf: FloatArray, off: Int, frames: Int): Int {
                writing.countDown()
                stall.await()
                return frames
            }
            override fun pause() {}
            override fun release() {}
        }
        val target = object : quietnook.probe.engine.render.MixTarget {
            override fun setLevel(slot: Int, level: Int) {}
            override fun switchRoom(room: quietnook.probe.core.RoomId) {}
            override fun setMuted(muted: Boolean) {}
            override fun render(out: FloatArray, frames: Int) {}
            override val framesRendered = 0L
            override val activeBusCount = 1
            override val busesStarted = 1
        }
        val ring = RenderEventRing()
        val render = Thread({
            RenderLoop(target, sink, CommandQueue(), ring, NanoClock { System.nanoTime() }, NanoClock { 0L }, stop).run()
        }, "render")
        render.start()
        assertTrue(writing.await(10, TimeUnit.SECONDS))

        // The logger thread samples 30 s of elapsed time while render is stalled.
        val out = Records()
        val source = FakeSource(counts = List(30) { 4L })
        val done = CountDownLatch(1)
        val logger = Thread({
            val sampler = PeriodicSampler(source, out)
            sampler.start(start)
            for (s in 1..30) {
                sampler.tick(start + s * second)
                ring.drain(out, Int.MAX_VALUE)
            }
            done.countDown()
        }, "logger")
        logger.start()
        val finished = done.await(5, TimeUnit.SECONDS)
        val stillStalled = render.isAlive && render.state == Thread.State.WAITING
        stop.set(true)
        stall.countDown()
        render.join(10_000)
        logger.join(10_000)

        assertTrue(finished, "the logger finished while render was stalled")
        assertTrue(stillStalled, "render was still stalled in write")
        assertEquals(30, out.of(EventKind.UNDERRUN_SAMPLE).size)
        assertEquals(30, out.of(EventKind.STATE_SAMPLE).size)
        assertEquals(3, out.of(EventKind.TIMESTAMP).size)
        assertTrue(out.of(EventKind.UNDERRUN_SAMPLE).all { it[2] == 1L && it[4] == 0L })
    }

    @Test
    fun timestampEveryTenSecondsCountsFailedReads() {
        val source = FakeSource(counts = List(200) { 0L }, failingTimestampCalls = setOf(1, 3))
        val out = Records()
        val sampler = PeriodicSampler(source, out)
        sampler.start(start)
        for (s in 1..125) sampler.tick(start + s * second)

        val ts = out.of(EventKind.TIMESTAMP)
        assertEquals((1..12).map { start + it * 10 * second }, ts.map { it[1] }, "one timestamp every 10 s")
        assertEquals(listOf(1L, 0, 1, 0, 1, 1, 1, 1, 1, 1, 1, 1), ts.map { it[2] }, "failed reads are recorded with ok 0")
        assertEquals(listOf(-1L, -1L, -1L, -1L), ts.filter { it[2] == 0L }.flatMap { it.slice(3..4) }, "a failed read has no position or time")
        assertEquals(480L, ts[0][3])
        assertEquals(1_000L, ts[0][4])
        assertEquals(2L, sampler.failedTimestampReads)

        val dev = out.of(EventKind.DEVICE_SAMPLE)
        assertEquals(listOf(0L, 60, 120).map { start + it * second }, dev.map { it[1] }, "device at start and every 60 s")
        assertEquals((0 until 7).map { 100L + it }, dev[0].slice(2..8))
    }
}
