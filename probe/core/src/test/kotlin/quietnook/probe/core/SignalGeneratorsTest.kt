// SignalGeneratorsTest: sine, seeded pink noise and the sync chirp of the M0 probe.
// Engineering evidence only: offline render results on a desktop JVM. They do
// not count for QN-01, QN-02 or any M0 threshold; those need a physical phone.
package quietnook.probe.core

import quietnook.probe.core.analysis.goertzelDb
import quietnook.probe.core.signal.ChirpTrack
import quietnook.probe.core.signal.PinkNoise
import quietnook.probe.core.signal.Sine
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.cos
import kotlin.math.log10
import kotlin.math.sqrt
import kotlin.test.Test
import kotlin.test.assertContentEquals
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertTrue

class SignalGeneratorsTest {
    private val profile = ProbeProfile()

    @Test
    fun sineIsPhaseContinuousAcrossBlocks() {
        val total = 48_000
        val whole = FloatArray(total)
        Sine(1_270.0, profile.sampleRate).render(whole, 0, total)

        val sizes = intArrayOf(1, 7, 480, 13, 4_096, 333)
        val pieces = FloatArray(total)
        val sine = Sine(1_270.0, profile.sampleRate)
        var done = 0
        var i = 0
        while (done < total) {
            val n = minOf(sizes[i % sizes.size], total - done)
            sine.render(pieces, done, n)
            done += n
            i++
        }
        assertContentEquals(whole, pieces)
    }

    @Test
    fun pinkNoiseIsRepeatableForASeed() {
        val a = FloatArray(48_000)
        val b = FloatArray(48_000)
        PinkNoise(seed = 42L).render(a, 0, a.size)
        val second = PinkNoise(seed = 42L)
        second.render(b, 0, 1_000)
        second.render(b, 1_000, b.size - 1_000)
        assertContentEquals(a, b)

        // Reset returns to the start of the same sequence.
        val c = FloatArray(48_000)
        second.reset()
        second.render(c, 0, c.size)
        assertContentEquals(a, c)

        // Another seed gives another sequence.
        val d = FloatArray(48_000)
        PinkNoise(seed = 43L).render(d, 0, d.size)
        assertTrue(!a.contentEquals(d))
    }

    @Test
    fun pinkNoiseFallsThreeDecibelsPerOctave() {
        // Mean power spectral density per octave band, Hann-windowed segments of 4 096
        // samples over 10 s. Pink noise density falls 3.01 dB per octave; each band
        // from 125 Hz to 4 kHz must sit within 1 dB of a -3.01 dB/octave line.
        val n = 4_096
        val segments = 117
        val noise = FloatArray(n * segments)
        PinkNoise(seed = 7L).render(noise, 0, noise.size)

        val power = DoubleArray(n / 2)
        val re = DoubleArray(n)
        val im = DoubleArray(n)
        for (s in 0 until segments) {
            for (k in 0 until n) {
                val w = 0.5 - 0.5 * cos(2.0 * PI * k / n)
                re[k] = noise[s * n + k] * w
                im[k] = 0.0
            }
            fft(re, im)
            for (k in 1 until n / 2) power[k] += re[k] * re[k] + im[k] * im[k]
        }

        val centres = doubleArrayOf(125.0, 250.0, 500.0, 1_000.0, 2_000.0, 4_000.0)
        val binHz = profile.sampleRate.toDouble() / n
        val levels = DoubleArray(centres.size)
        for ((b, fc) in centres.withIndex()) {
            val lo = fc / sqrt(2.0)
            val hi = fc * sqrt(2.0)
            var sum = 0.0
            var count = 0
            for (k in 1 until n / 2) {
                val f = k * binHz
                if (f >= lo && f < hi) {
                    sum += power[k]
                    count++
                }
            }
            levels[b] = 10.0 * log10(sum / count)
        }
        val slope = -10.0 * log10(2.0)
        val offset = levels.indices.sumOf { levels[it] - slope * it } / levels.size
        println(
            "pink band deviations from -3.01 dB/octave (dB): " +
                levels.indices.joinToString { "%.0f Hz %+.3f".format(centres[it], levels[it] - (offset + slope * it)) },
        )
        for (b in levels.indices) {
            val deviation = levels[b] - (offset + slope * b)
            assertTrue(
                abs(deviation) <= 1.0,
                "band ${centres[b]} Hz deviates ${"%.3f".format(deviation)} dB from -3 dB/octave",
            )
        }
    }

    @Test
    fun everyGeneratorStaysWithinFullScale() {
        val buf = FloatArray(10 * 48_000)
        Sine(1_000.0, profile.sampleRate).render(buf, 0, buf.size)
        assertTrue(buf.all { it >= -1f && it <= 1f }, "sine")

        for (seed in 0L until 20L) {
            PinkNoise(seed = seed).render(buf, 0, buf.size)
            assertTrue(buf.all { it >= -1f && it <= 1f }, "pink noise seed $seed")
        }

        val chirp = FloatArray(profile.chirpFrames * 2)
        val track = ChirpTrack(profile)
        track.schedule(0L)
        track.mixInto(chirp, 0, chirp.size)
        assertTrue(chirp.all { it >= -1f && it <= 1f }, "chirp")
        assertTrue(chirp.any { it != 0f }, "chirp is audible")
    }

    @Test
    fun syncChirpMatchesReferenceFromItsFrame() {
        val start = 1_234L
        val frames = 10_000

        // Over a non-silent signal: samples before the chirp's frame are unchanged.
        val base = FloatArray(frames) { ((it % 97) - 48) / 100f }
        val mixed = base.copyOf()
        val track = ChirpTrack(profile)
        track.schedule(start)
        var done = 0
        while (done < frames) {
            val n = minOf(480, frames - done)
            track.mixInto(mixed, done, n)
            done += n
        }
        for (i in 0 until start.toInt()) assertEquals(base[i], mixed[i], "sample $i before the chirp")

        // Over silence: from the frame on, the samples equal the reference chirp.
        val silent = FloatArray(frames)
        val track2 = ChirpTrack(profile)
        track2.schedule(start)
        track2.mixInto(silent, 0, frames)
        for (i in 0 until frames) {
            val k = i - start.toInt()
            val expected = if (k in 0 until profile.chirpFrames) referenceChirp(k) else 0f
            assertEquals(expected, silent[i], "sample $i")
        }

        // Independent of the chirp formula: the strongest frequency of the first and the last
        // 10 ms sits at the sweep's value at the window centre (5 ms and 95 ms), and the peak
        // is at the declared chirp level.
        val s0 = start.toInt()
        val end = s0 + profile.chirpFrames
        val first = strongestHz(silent, s0, 480)
        val last = strongestHz(silent, end - 480, 480)
        val slope = (profile.chirpEndHz - profile.chirpStartHz) / (profile.chirpMs / 1_000.0)
        val firstExpected = profile.chirpStartHz + slope * 0.005
        val lastExpected = profile.chirpStartHz + slope * 0.095
        var peak = 0f
        for (i in s0 until end) peak = maxOf(peak, abs(silent[i]))
        println("chirp: strongest %.0f Hz (expected %.0f) and %.0f Hz (expected %.0f), peak %.5f (declared %.5f)".format(
            first, firstExpected, last, lastExpected, peak, profile.chirpGain))
        assertEquals(firstExpected, first, 60.0, "first 10 ms")
        assertEquals(lastExpected, last, 60.0, "last 10 ms")
        assertEquals(profile.chirpGain, peak.toDouble(), 1e-3 * profile.chirpGain, "chirp peak")
    }

    /** The frequency with the highest Goertzel level, on a 10 Hz grid from 1 kHz to 10 kHz. */
    private fun strongestHz(samples: FloatArray, from: Int, length: Int): Double {
        var best = 0.0
        var bestDb = Double.NEGATIVE_INFINITY
        var f = 1_000.0
        while (f <= 10_000.0) {
            val db = goertzelDb(samples, f, profile.sampleRate, from, length)
            if (db > bestDb) {
                bestDb = db
                best = f
            }
            f += 10.0
        }
        return best
    }

    @Test
    fun chirpInThePastIsRejected() {
        val track = ChirpTrack(profile)
        track.mixInto(FloatArray(480), 0, 480)
        assertFailsWith<IllegalArgumentException> { track.schedule(479L) }

        // A chirp that overlaps a scheduled chirp is rejected too.
        track.schedule(1_000L)
        assertFailsWith<IllegalArgumentException> { track.schedule(1_000L + profile.chirpFrames - 1) }
        assertFailsWith<IllegalArgumentException> { track.schedule(1_000L - profile.chirpFrames + 1) }
        track.schedule(1_000L + profile.chirpFrames)

        // At most eight chirps wait at once; the ninth is refused with IllegalStateException,
        // and a finished chirp frees its place.
        val full = ChirpTrack(profile)
        for (i in 0 until 8) full.schedule(10_000L + i * 5_000L)
        assertFailsWith<IllegalStateException> { full.schedule(60_000L) }
        val buf = FloatArray(15_000)
        full.mixInto(buf, 0, buf.size)
        full.schedule(60_000L)
    }

    /** The declared chirp: linear sweep from chirpStartHz to chirpEndHz at chirpDbfs. */
    private fun referenceChirp(k: Int): Float {
        val t = k.toDouble() / profile.sampleRate
        val duration = profile.chirpFrames.toDouble() / profile.sampleRate
        val rate = (profile.chirpEndHz - profile.chirpStartHz) / duration
        val cycles = profile.chirpStartHz * t + 0.5 * rate * t * t
        return (profile.chirpGain * StrictMath.sin(2.0 * Math.PI * cycles)).toFloat()
    }
}
