package quietnook.probe.core.signal

/**
 * Seeded pink noise: white noise from a xorshift64* generator, shaped by Paul Kellet's
 * refined pink filter, scaled and clamped to [-1, 1]. The same seed gives the same samples.
 *
 * Filter source: Paul Kellet's "refined" method, as published in Robin Whittle,
 * "DSP generation of Pink (1/f) Noise", https://www.firstpr.com.au/dsp/pink-noise/
 */
class PinkNoise(
    private val seed: Long,
    private val amplitude: Double = 1.0,
) : Generator {
    private var state = 0L
    private var b0 = 0.0
    private var b1 = 0.0
    private var b2 = 0.0
    private var b3 = 0.0
    private var b4 = 0.0
    private var b5 = 0.0
    private var b6 = 0.0

    init {
        require(amplitude in 0.0..1.0) { "amplitude must be within full scale" }
        reset()
    }

    override fun reset() {
        // A zero state would stay zero; mix the seed so every seed gives a non-zero state.
        state = mix(seed)
        if (state == 0L) state = GOLDEN
        b0 = 0.0; b1 = 0.0; b2 = 0.0; b3 = 0.0; b4 = 0.0; b5 = 0.0; b6 = 0.0
    }

    override fun render(out: FloatArray, offset: Int, frames: Int) {
        for (i in offset until offset + frames) {
            val white = nextWhite()
            b0 = 0.99886 * b0 + white * 0.0555179
            b1 = 0.99332 * b1 + white * 0.0750759
            b2 = 0.96900 * b2 + white * 0.1538520
            b3 = 0.86650 * b3 + white * 0.3104856
            b4 = 0.55000 * b4 + white * 0.5329522
            b5 = -0.7616 * b5 - white * 0.0168980
            val pink = b0 + b1 + b2 + b3 + b4 + b5 + b6 + white * 0.5362
            b6 = white * 0.115926
            val v = amplitude * pink * SCALE
            out[i] = (if (v > 1.0) 1.0 else if (v < -1.0) -1.0 else v).toFloat()
        }
    }

    /** Uniform white noise in [-1, 1). */
    private fun nextWhite(): Double {
        var x = state
        x = x xor (x ushr 12)
        x = x xor (x shl 25)
        x = x xor (x ushr 27)
        state = x
        val r = x * 0x2545F4914F6CDD1DL
        return (r ushr 11).toDouble() * UNIT * 2.0 - 1.0
    }

    private companion object {
        const val SCALE = 0.11
        const val UNIT = 1.0 / (1L shl 53)
        const val GOLDEN = -0x61c8864680b583ebL

        /** SplitMix64 finalizer. */
        fun mix(seed: Long): Long {
            var z = seed + GOLDEN
            z = (z xor (z ushr 30)) * -0x40a7b892e31b1a47L
            z = (z xor (z ushr 27)) * -0x6b2fb644ecceee15L
            return z xor (z ushr 31)
        }
    }
}
