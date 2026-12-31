package quietnook.probe.engine.render

import quietnook.probe.core.RoomId

/** The core `Mixer` calls this change uses. Every call happens on the render thread. */
interface MixTarget {
    fun setLevel(slot: Int, level: Int)
    fun switchRoom(room: RoomId)
    fun setMuted(muted: Boolean)
    fun render(out: FloatArray, frames: Int)
    val framesRendered: Long
    val activeBusCount: Int
    val busesStarted: Int
}

/** A nanosecond clock, injected so tests control time. */
fun interface NanoClock {
    fun now(): Long
}

/** Why a loop ended; [code] is the export value. */
enum class LoopEnd(val code: Long) { STOPPED(0), WRITE_ERROR(1), START_FAILED(2) }
