// RenderSessionTest: Play and Stop on the main thread keep at most one live render loop, release
// each sink once on the thread that created it, and refuse Play until the last loop has ended.
// Engineering evidence only: JVM results on a desktop machine with fake sinks. They do not count
// for QN-01, QN-02 or any M0 threshold; those need a physical phone.
package quietnook.probe.engine

import quietnook.probe.core.RoomId
import quietnook.probe.engine.render.AudioSink
import quietnook.probe.engine.render.LoopEnd
import quietnook.probe.engine.render.MixTarget
import quietnook.probe.engine.render.NanoClock
import quietnook.probe.engine.render.PlayResult
import quietnook.probe.engine.render.RenderSession
import java.util.concurrent.CopyOnWriteArrayList
import java.util.concurrent.CountDownLatch
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicInteger
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertNotNull
import kotlin.test.assertSame
import kotlin.test.assertTrue

class RenderSessionTest {
    /** Counts live loops: a loop is live from its target's construction until its sink's release. */
    private val live = AtomicInteger()
    private val maxLive = AtomicInteger()
    private val wrongThreadCalls = AtomicInteger()
    private val sinks = CopyOnWriteArrayList<BlockingSink>()

    /** The session under test, so that a sink can look at it while it is released. */
    @Volatile private var current: RenderSession? = null

    /** For each release, whether the session's live sink reference was already cleared. */
    private val clearedAtRelease = CopyOnWriteArrayList<Boolean>()

    /** The main thread of the test: posted work runs only when the test runs it. */
    private val posted = LinkedBlockingQueue<Runnable>()
    private val ended = CopyOnWriteArrayList<LoopEnd>()

    private inner class ThreadTarget : MixTarget {
        private val owner = Thread.currentThread()
        private var frames = 0L

        init {
            maxLive.accumulateAndGet(live.incrementAndGet(), ::maxOf)
        }

        private fun check() {
            if (Thread.currentThread() !== owner) wrongThreadCalls.incrementAndGet()
        }

        override fun setLevel(slot: Int, level: Int) = check()
        override fun switchRoom(room: RoomId) = check()
        override fun setMuted(muted: Boolean) = check()
        override fun render(out: FloatArray, frames: Int) { check(); this.frames += frames }
        override val framesRendered: Long get() { check(); return frames }
        override val activeBusCount: Int get() { check(); return 1 }
        override val busesStarted: Int get() { check(); return 1 }
    }

    /** A sink whose write blocks until pause, and whose release waits for [releaseGate]. */
    inner class BlockingSink(private val releaseGate: CountDownLatch) : AudioSink {
        val creator: Thread = Thread.currentThread()
        val writing = CountDownLatch(1)
        private val paused = CountDownLatch(1)
        val releases = AtomicInteger()
        @Volatile var releasedBy: Thread? = null

        override fun write(buf: FloatArray, off: Int, frames: Int): Int {
            writing.countDown()
            paused.await()
            return 0
        }
        override fun pause() = paused.countDown()
        override fun release() {
            clearedAtRelease += current?.liveSink == null
            releaseGate.await(10, TimeUnit.SECONDS)
            releasedBy = Thread.currentThread()
            releases.incrementAndGet()
            live.decrementAndGet()
        }
    }

    /** A sink that accepts [fullWrites] whole writes, then blocks until pause and returns 0. */
    inner class CountingSink(private val fullWrites: Int) : AudioSink {
        val blocked = CountDownLatch(1)
        private val paused = CountDownLatch(1)
        private var calls = 0

        override fun write(buf: FloatArray, off: Int, frames: Int): Int {
            if (calls++ < fullWrites) return frames
            blocked.countDown()
            paused.await()
            return 0
        }
        override fun pause() = paused.countDown()
        override fun release() { live.decrementAndGet() }
    }

    private fun session(releaseGate: () -> CountDownLatch) = RenderSession(
        newTarget = { ThreadTarget() },
        newSink = { BlockingSink(releaseGate()).also { sinks += it } },
        post = { posted.put(it) },
        wallClock = NanoClock { System.nanoTime() },
        cpuClock = NanoClock { 0L },
        onEnded = { ended += it },
    )

    /** Runs the next posted task on the test thread, as the main looper would. */
    private fun runNextPosted() {
        val task = posted.poll(10, TimeUnit.SECONDS)
        assertNotNull(task, "the render thread posted ended")
        task.run()
    }

    @Test
    fun stopThenPlayKeepsOneLiveLoopAndOneRelease() {
        val gates = ArrayList<CountDownLatch>()
        val s = session { CountDownLatch(1).also { synchronized(gates) { gates += it } } }
        current = s

        assertEquals(PlayResult.STARTED, s.play())
        assertTrue(waitFor { sinks.size == 1 } && sinks[0].writing.await(10, TimeUnit.SECONDS))
        val first = sinks[0]
        assertSame(s.liveSink, first, "the live sink is published while the loop writes")

        s.stop()
        // The first loop is now leaving: its write returned, its release waits on the gate.
        assertEquals(PlayResult.NOT_ENDED, s.play(), "Play while the first loop is stopping")
        Thread.sleep(50)
        assertEquals(1, sinks.size, "no second sink while the first loop is stopping")
        synchronized(gates) { gates[0].countDown() }
        runNextPosted()
        assertEquals(listOf(LoopEnd.STOPPED), ended.toList())

        assertEquals(PlayResult.STARTED, s.play())
        assertTrue(waitFor { sinks.size == 2 } && sinks[1].writing.await(10, TimeUnit.SECONDS))
        s.stop()
        synchronized(gates) { gates.forEach { it.countDown() } }
        runNextPosted()
        assertEquals(listOf(LoopEnd.STOPPED, LoopEnd.STOPPED), ended.toList())

        assertEquals(1, maxLive.get(), "never more than one live loop")
        assertEquals(0, live.get())
        assertEquals(0, wrongThreadCalls.get(), "every mixer call ran on the thread that built the mixer")
        for (sink in sinks) {
            assertEquals(1, sink.releases.get(), "each sink is released once")
            assertSame(sink.creator, sink.releasedBy, "each sink is released by the thread that created it")
        }
        assertEquals(null, s.liveSink, "the reference is cleared before release")
        assertEquals(listOf(true, true), clearedAtRelease.toList(), "inside each release, the live sink reference is already cleared")
    }

    @Test
    fun framesWrittenCountsEveryLoopOnce() {
        val block = ProbeAudioConfig.BLOCK_FRAMES.toLong()
        val counting = CopyOnWriteArrayList<CountingSink>()
        val s = RenderSession(
            newTarget = { ThreadTarget() },
            newSink = { CountingSink(5).also { counting += it } },
            post = { posted.put(it) },
            wallClock = NanoClock { System.nanoTime() },
            cpuClock = NanoClock { 0L },
            onEnded = { ended += it },
        )
        assertEquals(0L, s.framesWritten)

        assertEquals(PlayResult.STARTED, s.play())
        assertTrue(waitFor { counting.size == 1 } && counting[0].blocked.await(10, TimeUnit.SECONDS))
        assertEquals(5 * block, s.framesWritten, "the live loop's frames")
        s.stop()
        runNextPosted()
        assertEquals(5 * block, s.framesWritten, "the ended loop is counted once")

        assertEquals(PlayResult.STARTED, s.play())
        assertTrue(waitFor { counting.size == 2 } && counting[1].blocked.await(10, TimeUnit.SECONDS))
        assertEquals(10 * block, s.framesWritten, "the ended loop and the live one")
        s.stop()
        runNextPosted()
        assertEquals(10 * block, s.framesWritten, "two ended loops, each counted once")
        assertEquals(listOf(LoopEnd.STOPPED, LoopEnd.STOPPED), ended.toList())
    }

    @Test
    fun aThrowAfterTheTrackIsCreatedReleasesIt() {
        val released = AtomicInteger()
        val sink = object : AudioSink {
            override fun write(buf: FloatArray, off: Int, frames: Int): Int = error("no write: the loop never ran")
            override fun pause() {}
            override fun release() {
                released.incrementAndGet()
                live.decrementAndGet()
            }
            override val bufferFrames: Int get() = throw IllegalStateException("the track died after its creation")
        }
        val s = RenderSession(
            newTarget = { ThreadTarget() },
            newSink = { sink },
            post = { posted.put(it) },
            wallClock = NanoClock { System.nanoTime() },
            cpuClock = NanoClock { 0L },
            onEnded = { ended += it },
        )
        assertEquals(PlayResult.STARTED, s.play())
        runNextPosted()
        assertEquals(listOf(LoopEnd.START_FAILED), ended.toList())
        assertEquals(1, released.get(), "the track that was created is released once")
        assertEquals(null, s.liveSink)
        assertEquals(0, live.get())
        assertEquals(PlayResult.STARTED, s.play().also { runNextPosted() }, "Play works again after start_failed")
    }

    @Test
    fun mixerIsBuiltBeforeTheTrackAndAFailedBuildEndsAsStartFailed() {
        // Building the core Mixer takes longer than one block (PR #4's oracle: about 16 ms of CPU),
        // and it throws for rates other than 48 kHz. So it is built on the render thread before
        // the track exists and plays, never between blocks, and a failed build is start_failed.
        val order = CopyOnWriteArrayList<String>()
        val gate = CountDownLatch(1)
        val ok = RenderSession(
            newTarget = { order += "mixer"; ThreadTarget() },
            newSink = { order += "track"; BlockingSink(gate).also { sinks += it } },
            post = { posted.put(it) },
            wallClock = NanoClock { System.nanoTime() },
            cpuClock = NanoClock { 0L },
            onEnded = { ended += it },
        )
        assertEquals(PlayResult.STARTED, ok.play())
        assertTrue(waitFor { sinks.size == 1 } && sinks[0].writing.await(10, TimeUnit.SECONDS))
        assertEquals(listOf("mixer", "track"), order.toList(), "the mixer is complete before the track is created")
        ok.stop()
        gate.countDown()
        runNextPosted()

        order.clear()
        val failing = RenderSession(
            newTarget = { order += "mixer"; throw IllegalArgumentException("sample rate 44100 is not supported") },
            newSink = { order += "track"; BlockingSink(gate).also { sinks += it } },
            post = { posted.put(it) },
            wallClock = NanoClock { System.nanoTime() },
            cpuClock = NanoClock { 0L },
            onEnded = { ended += it },
        )
        assertEquals(PlayResult.STARTED, failing.play())
        runNextPosted()
        assertEquals(listOf(LoopEnd.STOPPED, LoopEnd.START_FAILED), ended.toList())
        assertEquals(listOf("mixer"), order.toList(), "no track is created after a failed mixer build")
        assertEquals(1, sinks.size)
        assertEquals(PlayResult.STARTED, failing.play().also { runNextPosted() }, "Play works again after start_failed")
    }

    @Test
    fun playIsRefusedUntilEnded() {
        val gate = CountDownLatch(1)
        val s = session { gate }
        s.stop() // Stop while idle does nothing.
        assertTrue(posted.isEmpty())

        assertEquals(PlayResult.STARTED, s.play())
        assertTrue(waitFor { sinks.size == 1 } && sinks[0].writing.await(10, TimeUnit.SECONDS))
        assertEquals(PlayResult.ALREADY_PLAYING, s.play(), "a second Play while playing starts nothing")
        s.stop()
        repeat(3) { assertEquals(PlayResult.NOT_ENDED, s.play()) }

        // The loop has ended once release returns, but until "ended" runs on the main thread,
        // Play stays refused.
        gate.countDown()
        assertTrue(waitFor { sinks[0].releases.get() == 1 })
        assertEquals(PlayResult.NOT_ENDED, s.play())
        runNextPosted()
        assertEquals(1, sinks.size)

        assertEquals(PlayResult.STARTED, s.play())
        assertTrue(waitFor { sinks.size == 2 } && sinks[1].writing.await(10, TimeUnit.SECONDS))
        s.stop()
        runNextPosted()
        assertEquals(1, maxLive.get())
    }

    private fun waitFor(condition: () -> Boolean): Boolean {
        val deadline = System.nanoTime() + 10_000_000_000L
        while (System.nanoTime() < deadline) {
            if (condition()) return true
            Thread.sleep(1)
        }
        return condition()
    }
}
