package quietnook.probe.core.mix

import quietnook.probe.core.ProbeProfile
import quietnook.probe.core.signal.Generator
import quietnook.probe.core.signal.PinkNoise

/**
 * One slot of a bus: a tone and, in slot index 0 with the bed on, the seeded pink bed.
 * The level maps to a gain by the profile's level curve; a level change ramps the gain
 * linearly over the smoothing time and ends exactly on the target.
 */
class Slot internal constructor(private val profile: ProbeProfile, index: Int) {
    private val bed: PinkNoise? = if (index == 0 && profile.bedEnabled) PinkNoise(profile.bedSeed) else null
    private val toneShare = if (index == 0) profile.slotZeroToneShare else 1.0
    private val bedShare = profile.slotZeroBedShare
    private val toneBuf = FloatArray(profile.blockFrames)
    private val bedBuf = FloatArray(profile.blockFrames)
    private lateinit var tone: Generator

    /** The gain of the last sample rendered (or read through [nextGain]). */
    var gain: Double = 0.0
        private set
    private var target = 0.0
    private var step = 0.0
    private var remaining = 0

    /** Sets the level; the gain ramps to it over the smoothing time. */
    fun setLevel(level: Int) {
        val next = profile.levelToGain(level)
        if (next == target) return
        target = next
        step = (target - gain) / profile.smoothingFrames
        remaining = profile.smoothingFrames
    }

    /** Test hook and render step: advances the gain envelope by one sample and returns it. */
    fun nextGain(): Double {
        if (remaining > 0) {
            remaining--
            gain = if (remaining == 0) target else gain + step
        }
        return gain
    }

    /** Starts the slot on [generator] at [level], with no ramp; resets the tone and the bed. */
    internal fun start(generator: Generator, level: Int) {
        tone = generator
        tone.reset()
        bed?.reset()
        target = profile.levelToGain(level)
        gain = target
        step = 0.0
        remaining = 0
    }

    /** Adds [frames] samples (at most one block) into [out] from [offset]. */
    internal fun renderAdd(out: FloatArray, offset: Int, frames: Int) {
        tone.render(toneBuf, 0, frames)
        val noise = bed
        if (noise != null) {
            noise.render(bedBuf, 0, frames)
            for (i in 0 until frames) {
                val g = nextGain()
                out[offset + i] += (g * (toneShare * toneBuf[i] + bedShare * bedBuf[i])).toFloat()
            }
        } else {
            for (i in 0 until frames) {
                val g = nextGain()
                out[offset + i] += (g * (toneShare * toneBuf[i])).toFloat()
            }
        }
    }
}
