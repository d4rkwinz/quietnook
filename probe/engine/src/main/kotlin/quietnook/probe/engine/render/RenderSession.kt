package quietnook.probe.engine.render

import quietnook.probe.engine.command.CommandQueue
import quietnook.probe.engine.command.Op
import quietnook.probe.engine.instrument.EventKind
import quietnook.probe.engine.instrument.RenderEventRing
import java.util.concurrent.atomic.AtomicBoolean

enum class PlayResult { STARTED, ALREADY_PLAYING, NOT_ENDED }

/**
 * Play and Stop, called on the main thread. Each Play starts one render loop on a new render
 * thread with a new command ring holding the trial preset and a new render event ring; the
 * thread builds the mixer target and the sink itself, so every mixer call and the sink's release
 * happen on it. Stop sets the loop's stop flag and pauses the live sink without waiting. The
 * render thread posts "ended" through [post] after the release; until that runs, Play is refused
 * with [PlayResult.NOT_ENDED], so at most one loop is ever live.
 */
class RenderSession(
    private val newTarget: () -> MixTarget,
    private val newSink: () -> AudioSink,
    private val post: (Runnable) -> Unit,
    private val wallClock: NanoClock,
    private val cpuClock: NanoClock,
    private val onEnded: (LoopEnd) -> Unit = {},
    private val onLoopStarting: (RenderEventRing) -> Unit = {},
    private val startThread: (Runnable) -> Unit = { Thread(it, "probe-render").start() },
) {
    private enum class State { IDLE, PLAYING, STOPPING }

    // Written on the main thread only; volatile so the logger and the provider can read it.
    @Volatile
    private var state = State.IDLE
    private var stopFlag: AtomicBoolean? = null

    /** The command ring of the current loop, for the main thread's [quietnook.probe.engine.command.CommandSender]. */
    var commands: CommandQueue? = null
        private set

    /** The live sink, published by the render thread and cleared before its release. */
    @Volatile
    var liveSink: AudioSink? = null
        private set

    /**
     * The counts of the ended loops and the live loop, published as one value: a status read
     * during "ended" sees either the loop as live or its counts as ended, never both. The render
     * thread writes it when its loop starts and the main thread in "ended"; Play waits for
     * "ended", so the two writes never overlap.
     */
    private class Totals(val endedFrames: Long, val endedShortWrites: Long, val live: RenderLoop?)

    @Volatile
    private var totals = Totals(0L, 0L, null)

    val isPlaying: Boolean get() = state == State.PLAYING

    /** A loop is stopping: Stop was called and "ended" has not run yet. */
    val isStopping: Boolean get() = state == State.STOPPING

    /** Frames written by every loop of this session, the live one included. */
    val framesWritten: Long get() = totals.let { it.endedFrames + (it.live?.framesWritten ?: 0L) }

    /** Short writes of every loop of this session, the live one included. */
    val shortWrites: Long get() = totals.let { it.endedShortWrites + (it.live?.shortWrites ?: 0L) }

    fun play(intentId: Long = 0): PlayResult {
        when (state) {
            State.PLAYING -> return PlayResult.ALREADY_PLAYING
            State.STOPPING -> return PlayResult.NOT_ENDED
            State.IDLE -> {}
        }
        val queue = CommandQueue()
        queue.offer(Op.PRESET, 0, 0, intentId, wallClock.now())
        val ring = RenderEventRing()
        val flag = AtomicBoolean(false)
        commands = queue
        stopFlag = flag
        state = State.PLAYING
        onLoopStarting(ring)
        startThread(Runnable { runLoop(queue, ring, flag) })
        return PlayResult.STARTED
    }

    fun stop() {
        if (state != State.PLAYING) return
        state = State.STOPPING
        stopFlag?.set(true)
        // The flag is set before the sink is read: either this pause reaches the published sink,
        // or the render thread sees the flag before its first write.
        liveSink?.pause()
    }

    private fun runLoop(queue: CommandQueue, ring: RenderEventRing, flag: AtomicBoolean) {
        var end = LoopEnd.START_FAILED
        try {
            val target: MixTarget
            val sink: AudioSink
            try {
                target = newTarget()
                sink = newSink()
            } catch (e: RuntimeException) {
                ring.record(EventKind.LOOP_ENDED, wallClock.now(), LoopEnd.START_FAILED.code, 0, 0, 0, 0, 0, 0, 0)
                return
            }
            val loop: RenderLoop
            try {
                ring.record(EventKind.TRACK, wallClock.now(), sink.bufferFrames.toLong(), sink.sampleRate.toLong(), 0, 0, 0, 0, 0, 0)
                liveSink = sink
                val published = object : AudioSink by sink {
                    override fun release() {
                        liveSink = null
                        sink.release()
                    }
                }
                loop = RenderLoop(target, published, queue, ring, wallClock, cpuClock, flag)
            } catch (e: Throwable) {
                // The loop never ran, so its finally cannot release the sink: release it here.
                liveSink = null
                sink.release()
                if (e !is RuntimeException) throw e
                ring.record(EventKind.LOOP_ENDED, wallClock.now(), LoopEnd.START_FAILED.code, 0, 0, 0, 0, 0, 0, 0)
                return
            }
            totals = totals.let { Totals(it.endedFrames, it.endedShortWrites, loop) }
            end = loop.run()
        } finally {
            liveSink = null
            val ended = end
            post(Runnable { ended(ended) })
        }
    }

    private fun ended(end: LoopEnd) {
        val t = totals
        val loop = t.live
        if (loop != null) totals = Totals(t.endedFrames + loop.framesWritten, t.endedShortWrites + loop.shortWrites, null)
        state = State.IDLE
        stopFlag = null
        commands = null
        onEnded(end)
    }
}
