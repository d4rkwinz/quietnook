// SineTableTest: the table-backed sine of the M0 probe gives the samples of the direct formula.
// Engineering evidence only: offline render results on a desktop JVM. They do
// not count for QN-01, QN-02 or any M0 threshold; those need a physical phone.
package quietnook.probe.core

import quietnook.probe.core.mix.Mixer
import quietnook.probe.core.signal.Sine
import kotlin.test.Test
import kotlin.test.assertContentEquals
import kotlin.test.assertFailsWith
import kotlin.test.fail

class SineTableTest {
    private val profile = ProbeProfile()
    private val rate = profile.sampleRate
    private val tones = profile.porchTonesHz + profile.cafeTonesHz
    private val table = 4_800

    @Test
    fun sineEqualsDirectFormulaOverTwoHundredTableLengths() {
        // The unreduced formula of change 1, frame by frame: equal while its phase keeps its bits.
        val total = 200L * table
        val sizes = intArrayOf(480, 1, 4_096, 7, 333, 4_800, 13)
        val buf = FloatArray(4_800 + 2)
        for (f in tones) {
            val sine = Sine(f, rate)
            var frame = 0L
            var i = 0
            while (frame < total) {
                val n = minOf(sizes[i % sizes.size].toLong(), total - frame).toInt()
                val offset = i % 3
                sine.render(buf, offset, n)
                for (k in 0 until n) {
                    val expected = directSine(f, rate, frame + k)
                    if (buf[offset + k].toRawBits() != expected.toRawBits()) {
                        fail("$f Hz differs at frame ${frame + k}: ${buf[offset + k]}, direct formula $expected")
                    }
                }
                frame += n
                i++
            }
        }
    }

    @Test
    fun sineStaysOnExactPhaseOverLongRunsAndAfterReset() {
        // After 60 minutes the unreduced formula has lost phase bits; the reference is the
        // direct formula at the frame reduced modulo the table length, the exact-phase signal.
        val longRun = 60L * 60 * rate
        val buf = FloatArray(4_096)
        val second = FloatArray(rate)
        for (f in tones) {
            val sine = Sine(f, rate)
            var done = 0L
            while (done < longRun) {
                val n = minOf(buf.size.toLong(), longRun - done).toInt()
                sine.render(buf, 0, n)
                done += n
            }
            sine.render(second, 0, rate)
            for (k in 0 until rate) {
                val frame = longRun + k
                val expected = directSine(f, rate, frame % table)
                if (second[k].toRawBits() != expected.toRawBits()) {
                    fail("$f Hz differs at frame $frame: ${second[k]}, exact phase $expected")
                }
            }

            // Reset in the middle of the table: the next samples are those of a new generator.
            sine.render(buf, 0, 1_234)
            sine.reset()
            val afterReset = FloatArray(table)
            sine.render(afterReset, 0, table)
            val fresh = FloatArray(table)
            Sine(f, rate).render(fresh, 0, table)
            assertContentEquals(fresh, afterReset, "$f Hz after a reset")
        }
    }

    @Test
    fun toneThatDoesNotFitTheTableIsRefused() {
        // 1 005 Hz makes 100.5 cycles in 4 800 frames at 48 kHz; 875 Hz makes 87.5; 1 001 Hz
        // misses by a tenth of a cycle; 1 000 Hz at 44.1 kHz makes 108.84 cycles.
        assertFailsWith<IllegalArgumentException> { Sine(1_005.0, rate) }
        assertFailsWith<IllegalArgumentException> { Sine(1_001.0, rate) }
        assertFailsWith<IllegalArgumentException> { Sine(1_000.0, 44_100) }
        assertFailsWith<IllegalArgumentException> {
            Mixer(profile.copy(porchTonesHz = listOf(875.0, 1_270.0, 1_520.0, 1_700.0, 1_900.0)))
        }
        Sine(1_000.0, rate)
        Mixer(profile)
    }
}
