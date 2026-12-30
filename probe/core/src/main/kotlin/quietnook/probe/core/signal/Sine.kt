package quietnook.probe.core.signal

import kotlin.math.floor

/**
 * A sine at [frequencyHz]. Each sample depends only on its frame number since the last
 * reset, so the signal is phase-continuous whatever the block sizes are.
 */
class Sine(
    private val frequencyHz: Double,
    private val sampleRate: Int,
    private val amplitude: Double = 1.0,
) : Generator {
    private var frame = 0L

    init {
        require(frequencyHz >= 0.0 && frequencyHz < sampleRate / 2.0) { "frequency must be below Nyquist" }
        require(amplitude in 0.0..1.0) { "amplitude must be within full scale" }
    }

    override fun reset() {
        frame = 0L
    }

    override fun render(out: FloatArray, offset: Int, frames: Int) {
        for (i in offset until offset + frames) {
            val cycles = frame.toDouble() * frequencyHz / sampleRate
            val phase = cycles - floor(cycles)
            out[i] = (amplitude * StrictMath.sin(TWO_PI * phase)).toFloat()
            frame++
        }
    }

    private companion object {
        const val TWO_PI = 2.0 * Math.PI
    }
}
