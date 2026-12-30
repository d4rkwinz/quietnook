@file:JvmName("Goertzel")

package quietnook.probe.core.analysis

import kotlin.math.cos
import kotlin.math.sqrt

/**
 * Amplitude of [frequencyHz] in samples [from, from + length), in dBFS, on a rectangular
 * window: a sine of amplitude A at that frequency reads 20 log10(A), so a full-scale sine
 * reads 0 dBFS. Use a window of a whole multiple of the tone periods (4 800 samples at
 * 48 kHz for tones on a 10 Hz grid) so that other tones on the grid do not leak in.
 */
fun goertzelDb(
    samples: FloatArray,
    frequencyHz: Double,
    sampleRate: Int,
    from: Int = 0,
    length: Int = samples.size - from,
): Double {
    require(length > 0 && from >= 0 && from + length <= samples.size) { "the window must lie inside the samples" }
    val coeff = 2.0 * cos(2.0 * Math.PI * frequencyHz / sampleRate)
    var s1 = 0.0
    var s2 = 0.0
    for (i in from until from + length) {
        val s0 = samples[i] + coeff * s1 - s2
        s2 = s1
        s1 = s0
    }
    val power = s1 * s1 + s2 * s2 - coeff * s1 * s2
    val magnitude = sqrt(if (power < 0.0) 0.0 else power)
    return toDbfs(2.0 * magnitude / length)
}
