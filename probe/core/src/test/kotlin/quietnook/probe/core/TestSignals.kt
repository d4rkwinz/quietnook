// TestSignals: shared helpers for the M0 probe core tests.
// Engineering evidence only: offline render results on a desktop JVM. They do
// not count for QN-01, QN-02 or any M0 threshold; those need a physical phone.
package quietnook.probe.core

import quietnook.probe.core.analysis.goertzelDb
import quietnook.probe.core.mix.Bus
import quietnook.probe.core.mix.Mixer
import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.sin

/** Renders [frames] frames from [mixer] in blocks of [block] into a new array. */
fun renderFrames(mixer: Mixer, frames: Int, block: Int = 480): FloatArray {
    val out = FloatArray(frames)
    val buf = FloatArray(block)
    var done = 0
    while (done < frames) {
        val n = minOf(block, frames - done)
        mixer.render(buf, n)
        buf.copyInto(out, done, 0, n)
        done += n
    }
    return out
}

/** Renders [frames] frames of a lone [bus] in blocks of [block], without any fade. */
internal fun renderBus(bus: Bus, frames: Int, block: Int = 480): FloatArray {
    val out = FloatArray(frames)
    var done = 0
    while (done < frames) {
        val n = minOf(block, frames - done)
        bus.render(out, done, n)
        done += n
    }
    return out
}

/** Goertzel level in dBFS of each frequency in [tones] over samples [from, from + length). */
fun toneLevels(samples: FloatArray, tones: List<Double>, from: Int, length: Int, rate: Int = 48_000): DoubleArray =
    DoubleArray(tones.size) { goertzelDb(samples, tones[it], rate, from, length) }

private val threadBean =
    java.lang.management.ManagementFactory.getThreadMXBean() as com.sun.management.ThreadMXBean

/** Bytes the current thread has allocated so far (HotSpot per-thread counter). */
fun allocatedBytes(): Long = threadBean.currentThreadAllocatedBytes

/** The cost in bytes of reading [allocatedBytes] twice, measured, the largest of a few tries. */
fun allocationReadCost(): Long {
    var worst = 0L
    repeat(5) {
        val a = allocatedBytes()
        val b = allocatedBytes()
        worst = maxOf(worst, b - a)
    }
    return worst
}

/** In-place radix-2 FFT; [re] and [im] have a power-of-two length. Test code only. */
fun fft(re: DoubleArray, im: DoubleArray) {
    val n = re.size
    var j = 0
    for (i in 1 until n) {
        var bit = n shr 1
        while (j and bit != 0) {
            j = j xor bit
            bit = bit shr 1
        }
        j = j xor bit
        if (i < j) {
            val tr = re[i]; re[i] = re[j]; re[j] = tr
            val ti = im[i]; im[i] = im[j]; im[j] = ti
        }
    }
    var len = 2
    while (len <= n) {
        val ang = -2.0 * PI / len
        val wr = cos(ang)
        val wi = sin(ang)
        var i = 0
        while (i < n) {
            var cr = 1.0
            var ci = 0.0
            for (k in 0 until len / 2) {
                val ar = re[i + k + len / 2] * cr - im[i + k + len / 2] * ci
                val ai = re[i + k + len / 2] * ci + im[i + k + len / 2] * cr
                re[i + k + len / 2] = re[i + k] - ar
                im[i + k + len / 2] = im[i + k] - ai
                re[i + k] += ar
                im[i + k] += ai
                val nr = cr * wr - ci * wi
                ci = cr * wi + ci * wr
                cr = nr
            }
            i += len
        }
        len = len shl 1
    }
}
