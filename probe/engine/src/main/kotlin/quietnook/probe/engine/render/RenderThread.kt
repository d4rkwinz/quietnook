package quietnook.probe.engine.render

import android.os.Debug
import android.os.Process
import android.os.SystemClock

/**
 * The render thread of each loop: a new thread at `THREAD_PRIORITY_AUDIO` that runs the loop
 * [RenderSession] hands it. [RenderSession] publishes the live track through a volatile reference
 * and clears it before the release, and records `track` with the real buffer size.
 */
object RenderThread {
    /** Elapsed time since boot, deep sleep included: the time base of every record. */
    val wallClock = NanoClock { SystemClock.elapsedRealtimeNanos() }

    /** CPU time of the calling thread. */
    val cpuClock = NanoClock { Debug.threadCpuTimeNanos() }

    fun start(loop: Runnable) {
        Thread({
            Process.setThreadPriority(Process.THREAD_PRIORITY_AUDIO)
            loop.run()
        }, "probe-render").start()
    }
}
