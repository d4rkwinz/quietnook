package quietnook.probe.engine.render

import quietnook.probe.core.RoomId
import quietnook.probe.core.mix.Mixer

/** The real core mixer behind [MixTarget]; constructed on the render thread at the start of each loop. */
class CoreMixTarget(private val mixer: Mixer) : MixTarget {
    override fun setLevel(slot: Int, level: Int) = mixer.setLevel(slot, level)
    override fun switchRoom(room: RoomId) = mixer.switchRoom(room)
    override fun setMuted(muted: Boolean) = mixer.setMuted(muted)
    override fun render(out: FloatArray, frames: Int) = mixer.render(out, frames)
    override val framesRendered: Long get() = mixer.framesRendered
    override val activeBusCount: Int get() = mixer.activeBusCount
    override val busesStarted: Int get() = mixer.busesStarted
}
