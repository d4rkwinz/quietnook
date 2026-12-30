@file:JvmName("Levels")

package quietnook.probe.core.analysis

import kotlin.math.abs
import kotlin.math.log10
import kotlin.math.sqrt

/** Converts a linear amplitude to dBFS; zero gives negative infinity. */
fun toDbfs(amplitude: Double): Double = if (amplitude <= 0.0) Double.NEGATIVE_INFINITY else 20.0 * log10(amplitude)

/** Peak level of samples [from, to) in dBFS: a full-scale sine reads 0 dBFS. */
fun peakDbfs(samples: FloatArray, from: Int = 0, to: Int = samples.size): Double {
    require(to > from) { "the range must not be empty" }
    var peak = 0.0
    for (i in from until to) {
        val a = abs(samples[i].toDouble())
        if (a > peak) peak = a
    }
    return toDbfs(peak)
}

/** RMS level of samples [from, to) in dBFS: a full-scale sine reads -3.01 dBFS. */
fun rmsDbfs(samples: FloatArray, from: Int = 0, to: Int = samples.size): Double {
    require(to > from) { "the range must not be empty" }
    var sum = 0.0
    for (i in from until to) {
        val x = samples[i].toDouble()
        sum += x * x
    }
    return toDbfs(sqrt(sum / (to - from)))
}

/** RMS level in dBFS of each whole window of [windowFrames] samples. */
fun rmsWindows(samples: FloatArray, windowFrames: Int): DoubleArray {
    require(windowFrames > 0) { "the window must not be empty" }
    val count = samples.size / windowFrames
    return DoubleArray(count) { rmsDbfs(samples, it * windowFrames, (it + 1) * windowFrames) }
}

/**
 * True when every sample in [from, to) is numerically zero (`== 0.0f`, so -0.0f counts as zero).
 * An empty range is refused: it would read as silent and prove nothing.
 */
fun isDigitalSilence(samples: FloatArray, from: Int = 0, to: Int = samples.size): Boolean {
    require(to > from) { "the range must not be empty" }
    for (i in from until to) if (samples[i] != 0f) return false
    return true
}
