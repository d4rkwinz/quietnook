// AnalysisTest: peak, RMS, Goertzel and digital silence on known signals.
// Engineering evidence only: offline render results on a desktop JVM. They do
// not count for QN-01, QN-02 or any M0 threshold; those need a physical phone.
package quietnook.probe.core

import quietnook.probe.core.analysis.goertzelDb
import quietnook.probe.core.analysis.isDigitalSilence
import quietnook.probe.core.analysis.peakDbfs
import quietnook.probe.core.analysis.rmsDbfs
import quietnook.probe.core.analysis.rmsWindows
import quietnook.probe.core.signal.Sine
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertFalse
import kotlin.test.assertTrue

class AnalysisTest {
    private val rate = 48_000

    @Test
    fun peakRmsAndGoertzelMatchKnownSignals() {
        // Conventions: a full-scale sine reads 0 dBFS peak, -3.01 dBFS RMS and a 0 dBFS
        // Goertzel level at its own frequency on a rectangular window.
        for ((amplitudeDb, amplitude) in listOf(0.0 to 1.0, -20.0 to 0.1)) {
            val s = FloatArray(rate)
            Sine(1_000.0, rate, amplitude).render(s, 0, s.size)
            val peak = peakDbfs(s)
            val rms = rmsDbfs(s)
            val band = goertzelDb(s, 1_000.0, rate)
            println("sine at $amplitudeDb dBFS: peak %.4f, RMS %.4f, Goertzel %.4f dBFS".format(peak, rms, band))
            assertEquals(amplitudeDb, peak, 0.1, "peak")
            assertEquals(amplitudeDb - 3.0103, rms, 0.1, "RMS")
            assertEquals(amplitudeDb, band, 0.1, "Goertzel")

            val windows = rmsWindows(s, 4_800)
            assertEquals(10, windows.size)
            for (w in windows) assertEquals(amplitudeDb - 3.0103, w, 0.1, "RMS window")
        }

        // A tone 60 Hz away reads nothing on a window of a whole multiple of 4 800 samples.
        val other = FloatArray(rate)
        Sine(1_060.0, rate).render(other, 0, other.size)
        assertTrue(goertzelDb(other, 1_000.0, rate) < -120.0, "no leakage between 10 Hz bins")
    }

    @Test
    fun digitalSilenceRejectsOneNonZeroSample() {
        val zeros = FloatArray(4_800)
        assertTrue(isDigitalSilence(zeros))
        zeros[100] = -0f
        assertTrue(isDigitalSilence(zeros), "negative zero is numerically zero")
        zeros[2_345] = Float.MIN_VALUE
        assertFalse(isDigitalSilence(zeros))
        assertTrue(isDigitalSilence(zeros, 0, 2_345), "the range before the sample is silent")

        // An empty range proves nothing, so it is refused rather than read as silent.
        assertFailsWith<IllegalArgumentException> { isDigitalSilence(zeros, 10, 10) }
        assertFailsWith<IllegalArgumentException> { peakDbfs(zeros, 10, 10) }
    }
}
