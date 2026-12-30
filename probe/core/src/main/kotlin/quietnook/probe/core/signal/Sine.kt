package quietnook.probe.core.signal

import kotlin.math.floor

/**
 * A sine at [frequencyHz], read from a table of [TABLE_FRAMES] samples filled once at
 * construction. The frequency must complete a whole number of cycles in the table, so the
 * table repeats exactly: the sample at frame n equals the direct formula at frame n modulo
 * [TABLE_FRAMES], however long the render. Each sample depends only on its frame number since
 * the last reset, so the signal is phase-continuous whatever the block sizes are.
 */
class Sine(
    private val frequencyHz: Double,
    private val sampleRate: Int,
    private val amplitude: Double = 1.0,
) : Generator {
    private val table = FloatArray(TABLE_FRAMES)
    private var index = 0

    init {
        require(frequencyHz >= 0.0 && frequencyHz < sampleRate / 2.0) { "frequency must be below Nyquist" }
        require(amplitude in 0.0..1.0) { "amplitude must be within full scale" }
        val cycles = frequencyHz * TABLE_FRAMES / sampleRate
        require(cycles == floor(cycles)) {
            "$frequencyHz Hz must complete a whole number of cycles in $TABLE_FRAMES frames at $sampleRate Hz"
        }
        for (k in 0 until TABLE_FRAMES) {
            val c = k.toDouble() * frequencyHz / sampleRate
            val phase = c - floor(c)
            table[k] = (amplitude * StrictMath.sin(TWO_PI * phase)).toFloat()
        }
    }

    override fun reset() {
        index = 0
    }

    override fun render(out: FloatArray, offset: Int, frames: Int) {
        var k = index
        for (i in offset until offset + frames) {
            out[i] = table[k]
            k++
            if (k == TABLE_FRAMES) k = 0
        }
        index = k
    }

    companion object {
        /** Table length: 0.1 s at 48 kHz, a whole number of cycles of every probe tone. */
        const val TABLE_FRAMES = 4_800
        private const val TWO_PI = 2.0 * Math.PI
    }
}
