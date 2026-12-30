// RenderLoopTest: the render loop drains commands between blocks, completes short writes, ends on
// a write error, and allocates nothing in steady state with the real core Mixer.
// Engineering evidence only: JVM results on a desktop machine with a fake audio sink. They do not
// count for QN-01, QN-02 or any M0 threshold; those need a physical phone.
package quietnook.probe.engine

import quietnook.probe.core.RoomId
import quietnook.probe.core.mix.Mixer
import quietnook.probe.engine.command.CommandQueue
import quietnook.probe.engine.command.Op
import quietnook.probe.engine.instrument.EventKind
import quietnook.probe.engine.instrument.EventSink
import quietnook.probe.engine.instrument.RenderEventRing
import quietnook.probe.engine.render.AudioSink
import quietnook.probe.engine.render.CoreMixTarget
import quietnook.probe.engine.render.LoopEnd
import quietnook.probe.engine.render.MixTarget
import quietnook.probe.engine.render.NanoClock
import quietnook.probe.engine.render.RenderLoop
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicLong
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertNull
import kotlin.test.assertTrue

class RenderLoopTest {
    private val block = ProbeAudioConfig.BLOCK_FRAMES

    /**
     * A fake mixer that logs every call. Every call must come from the render thread the test
     * started; a call from any other thread is counted and fails the test.
     */
    private class FakeTarget : MixTarget {
        @Volatile var renderThread: Thread? = null
        @Volatile var wrongThreadCalls = 0
        val log = ArrayList<String>()
        var renderHook: ((Long) -> Unit)? = null
        private var frames = 0L

        private fun onRenderThread() {
            if (Thread.currentThread() !== renderThread) {
                wrongThreadCalls++
                throw AssertionError("Mixer call from ${Thread.currentThread().name}")
            }
        }

        override fun setLevel(slot: Int, level: Int) { onRenderThread(); log += "level $slot $level at $frames" }
        override fun switchRoom(room: RoomId) { onRenderThread(); log += "room $room at $frames" }
        override fun setMuted(muted: Boolean) { onRenderThread(); log += "mute $muted at $frames" }
        override fun render(out: FloatArray, frames: Int) {
            onRenderThread()
            log += "render $frames at ${this.frames}"
            renderHook?.invoke(this.frames)
            this.frames += frames
        }
        override val framesRendered: Long get() { onRenderThread(); return frames }
        override val activeBusCount: Int get() { onRenderThread(); return 1 }
        override val busesStarted: Int get() { onRenderThread(); return 1 }
    }

    /** A sink that answers each write with [answer] and stops the loop after [blocks] full blocks. */
    private class ScriptSink(private val stop: AtomicBoolean, private val blocks: Int, private val answer: (call: Int, frames: Int) -> Int) : AudioSink {
        val writes = ArrayList<String>()
        var framesWritten = 0L
        var releases = 0
        var calls = 0
        override fun write(buf: FloatArray, off: Int, frames: Int): Int {
            val n = answer(calls++, frames)
            writes += "write $frames -> $n"
            if (n > 0) framesWritten += n
            if (framesWritten >= blocks.toLong() * ProbeAudioConfig.BLOCK_FRAMES) stop.set(true)
            return n
        }
        override fun pause() {}
        override fun release() { releases++ }
    }

    private class Records : EventSink {
        val all = ArrayList<LongArray>()
        override fun accept(kind: Long, t: Long, v: LongArray, off: Int) {
            all += LongArray(10).also { it[0] = kind; it[1] = t; System.arraycopy(v, off, it, 2, 8) }
        }
        fun of(kind: Long) = all.filter { it[0] == kind }
    }

    private val wallClock = NanoClock { System.nanoTime() }
    private val noCpu = NanoClock { 0L }

    /** Runs [loop] on a new thread named render, set as the fake's render thread first. */
    private fun runOnRenderThread(target: FakeTarget?, loop: RenderLoop): LoopEnd? {
        var end: LoopEnd? = null
        var thrown: Throwable? = null
        val t = Thread({
            target?.renderThread = Thread.currentThread()
            try {
                end = loop.run()
            } catch (e: Throwable) {
                thrown = e
            }
        }, "render")
        t.start()
        t.join(30_000)
        assertNull(thrown)
        return end
    }

    @Test
    fun commandsApplyOnlyBetweenBlocks() {
        val target = FakeTarget()
        val queue = CommandQueue()
        val ring = RenderEventRing()
        val stop = AtomicBoolean(false)
        val sink = ScriptSink(stop, blocks = 4) { _, frames -> frames }

        // During block 2 a separate producer thread offers a level command, and the render call
        // waits until the offer is done: the command must apply before block 3, not inside block 2.
        val offered = CountDownLatch(1)
        val producer = Thread({
            queue.offer(Op.LEVEL, 2, 77, 5, 0)
            offered.countDown()
        }, "main")
        target.renderHook = { framesBefore ->
            if (framesBefore == 2L * block) {
                producer.start()
                assertTrue(offered.await(5, TimeUnit.SECONDS))
            }
        }
        val end = runOnRenderThread(target, RenderLoop(target, sink, queue, ring, wallClock, noCpu, stop))

        assertEquals(LoopEnd.STOPPED, end)
        assertEquals(0, target.wrongThreadCalls)
        assertEquals(
            listOf("render $block at 0", "render $block at $block", "render $block at ${2 * block}", "level 2 77 at ${3 * block}", "render $block at ${3 * block}"),
            target.log,
            "every render call is one whole block, and the command applies between blocks 2 and 3",
        )
        val r = Records().also { ring.drain(it, Int.MAX_VALUE) }
        val applied = r.of(EventKind.COMMAND_APPLIED)
        assertEquals(1, applied.size)
        assertEquals(listOf(Op.LEVEL, 2L, 77L, 5L), applied[0].slice(2..5))
    }

    @Test
    fun shortWriteIsCountedAndCompleted() {
        val target = FakeTarget()
        val ring = RenderEventRing()
        val stop = AtomicBoolean(false)
        // The second write call accepts 100 frames only; every other call accepts all.
        val sink = ScriptSink(stop, blocks = 3) { call, frames -> if (call == 1) 100 else frames }
        val loop = RenderLoop(target, sink, CommandQueue(), ring, wallClock, noCpu, stop)
        val end = runOnRenderThread(target, loop)

        assertEquals(LoopEnd.STOPPED, end)
        assertEquals(0, target.wrongThreadCalls)
        assertEquals(listOf("write $block -> $block", "write $block -> 100", "write ${block - 100} -> ${block - 100}", "write $block -> $block"), sink.writes)
        assertEquals(3L * block, sink.framesWritten, "the remainder of the short block was written")
        assertEquals(sink.framesWritten, loop.framesWritten, "the loop counts the frames the sink accepted, not the frames requested")
        assertEquals(1L, loop.shortWrites)
        val r = Records().also { ring.drain(it, Int.MAX_VALUE) }
        val short = r.of(EventKind.WRITE_SHORT)
        assertEquals(1, short.size)
        assertEquals(listOf(block.toLong(), 100L), short[0].slice(2..3), "requested and written")
        assertEquals(3, target.log.count { it.startsWith("render") }, "the next block renders only after the short one is complete")
        assertEquals(1, sink.releases)
    }

    @Test
    fun zeroWritesWithoutStopEndTheLoopAsWriteError() {
        val target = FakeTarget()
        val ring = RenderEventRing()
        val stop = AtomicBoolean(false)
        // From the third call on, every write returns 0. Stop comes only after 50 calls, so a loop
        // that kept retrying would end as stopped, not write_error, and fail this test.
        val sink = ScriptSink(stop, blocks = 100) { call, frames ->
            if (call > 50) stop.set(true)
            if (call >= 2) 0 else frames
        }
        val loop = RenderLoop(target, sink, CommandQueue(), ring, wallClock, noCpu, stop)
        val end = runOnRenderThread(target, loop)

        assertEquals(LoopEnd.WRITE_ERROR, end)
        assertEquals(5, sink.calls, "three writes of 0 in a row, then the loop ends")
        assertEquals(2L * block, loop.framesWritten)
        assertEquals(1, sink.releases)
        val r = Records().also { ring.drain(it, Int.MAX_VALUE) }
        assertEquals(3, r.of(EventKind.WRITE_SHORT).size)
        assertEquals(LoopEnd.WRITE_ERROR.code, r.of(EventKind.LOOP_ENDED).single()[2])
    }

    @Test
    fun zeroWritesBetweenProgressAreRetried() {
        val target = FakeTarget()
        val stop = AtomicBoolean(false)
        // Every other call returns 0 (calls 1, 3 and 5 before the fourth block is complete):
        // never three in a row, so the loop goes on to the end.
        val sink = ScriptSink(stop, blocks = 4) { call, frames -> if (call % 2 == 1) 0 else frames }
        val loop = RenderLoop(target, sink, CommandQueue(), RenderEventRing(), wallClock, noCpu, stop)

        assertEquals(LoopEnd.STOPPED, runOnRenderThread(target, loop))
        assertEquals(7, sink.calls)
        assertEquals(4L * block, loop.framesWritten)
        assertEquals(3L, loop.shortWrites)
    }

    @Test
    fun writeErrorEndsTheLoopAndIsRecorded() {
        val target = FakeTarget()
        val ring = RenderEventRing()
        val stop = AtomicBoolean(false)
        val sink = ScriptSink(stop, blocks = 100) { call, frames -> if (call == 2) -6 else frames }
        val end = runOnRenderThread(target, RenderLoop(target, sink, CommandQueue(), ring, wallClock, noCpu, stop))

        assertEquals(LoopEnd.WRITE_ERROR, end)
        assertEquals(0, target.wrongThreadCalls)
        assertEquals(3, sink.calls, "no write after the error")
        assertEquals(1, sink.releases, "the track is released once")
        val r = Records().also { ring.drain(it, Int.MAX_VALUE) }
        val short = r.of(EventKind.WRITE_SHORT)
        assertEquals(1, short.size)
        assertEquals(listOf(block.toLong(), -6L), short[0].slice(2..3))
        val ended = r.of(EventKind.LOOP_ENDED)
        assertEquals(1, ended.size)
        assertEquals(LoopEnd.WRITE_ERROR.code, ended[0][2])
        assertEquals(EventKind.LOOP_ENDED, r.all.last()[0], "loop_ended is the last record")
    }

    @Test
    fun steadyStateLoopAllocatesNothing() {
        Alloc.assertTestJvmFlags()
        val queue = CommandQueue()
        val ring = RenderEventRing()
        val stop = AtomicBoolean(false)
        val warmBlocks = 300
        val measuredBlocks = 1_000 // 10 s of audio
        var readCost = 0L
        var before = 0L
        var after = 0L
        var blocks = 0
        // Commands sent so far. The core Mixer renders 10 s of blocks in a fraction of a second,
        // so the render thread waits on every other block until one more command was sent (at
        // most 20 ms, spinning on a primitive: no allocation). Commands then reach every part of
        // the run, however fast the Mixer is.
        val sent = AtomicLong()
        // The sink measures the render thread's own allocation between two block boundaries.
        val sink = object : AudioSink {
            override fun write(buf: FloatArray, off: Int, frames: Int): Int {
                if (frames == ProbeAudioConfig.BLOCK_FRAMES) {
                    blocks++
                    if (blocks % 2 == 0) {
                        val deadline = System.nanoTime() + 20_000_000L
                        while (sent.get() < blocks / 2 && System.nanoTime() < deadline) Thread.onSpinWait()
                    }
                    if (blocks == warmBlocks) {
                        readCost = Alloc.readCost()
                        before = Alloc.current()
                    } else if (blocks == warmBlocks + measuredBlocks) {
                        after = Alloc.current()
                        stop.set(true)
                    }
                }
                return frames
            }
            override fun pause() {}
            override fun release() {}
        }
        val drained = Records()
        var target: MixTarget? = null
        val render = Thread({
            // The core Mixer is constructed on the render thread, as in the engine.
            val t = CoreMixTarget(Mixer(ProbeAudioConfig.profile))
            target = t
            RenderLoop(t, sink, queue, ring, wallClock, noCpu, stop).run()
        }, "render")
        render.start()
        // The main thread sends level, room and mute commands while the loop runs, and drains the
        // ring as the logger would, so neither ring fills.
        var i = 0
        while (render.isAlive) {
            val ok = when (i % 4) {
                0 -> queue.offer(Op.LEVEL, (i % 5).toLong(), (i * 7 % 101).toLong(), i.toLong(), 0)
                1 -> queue.offer(Op.ROOM, (i / 4 % 2).toLong(), 0, i.toLong(), 0)
                2 -> queue.offer(Op.MUTE, (i / 4 % 2).toLong(), 0, i.toLong(), 0)
                else -> queue.offer(Op.LEVEL, 0, 64, i.toLong(), 0)
            }
            if (ok) sent.set((++i).toLong())
            ring.drain(drained, Int.MAX_VALUE)
            if (ok) Thread.yield() else Thread.sleep(1)
        }
        render.join()
        ring.drain(drained, Int.MAX_VALUE)
        val allocated = after - before
        println("steady state loop: $measuredBlocks blocks with the core Mixer, $i commands sent, $allocated bytes allocated (reading the counter costs $readCost)")
        assertTrue(target != null)
        assertTrue(drained.of(EventKind.COMMAND_APPLIED).size > 100, "commands were applied during the run")
        assertTrue(drained.of(EventKind.RENDER_STATS).size >= measuredBlocks * ProbeAudioConfig.BLOCK_FRAMES / ProbeAudioConfig.RENDER_STATS_FRAMES.toInt())
        assertTrue(allocated <= readCost, "the render thread allocated $allocated bytes in 10 s of blocks")
    }
}
