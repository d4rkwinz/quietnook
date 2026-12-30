// PeakCeilingTest: the declared −1 dBFS ceiling of the M0 probe mixer in its worst cases.
// Engineering evidence only: offline render results on a desktop JVM. They do
// not count for QN-01, QN-02 or any M0 threshold; those need a physical phone.
package quietnook.probe.core

import quietnook.probe.core.mix.Mixer
import kotlin.math.abs
import kotlin.test.Test
import kotlin.test.assertTrue

class PeakCeilingTest {
    private val profile = ProbeProfile()

    private fun loudMixer(): Mixer {
        val m = Mixer(profile)
        for (s in 0 until ProbeProfile.SLOTS) m.setLevel(s, ProbeProfile.MAX_LEVEL)
        return m
    }

    private fun peak(samples: FloatArray): Float = samples.maxOf { abs(it) }

    @Test
    fun worstCaseStaysAtOrBelowCeiling() {
        val ceiling = profile.peakCeiling

        // All slots at 100, bed on, a porch to café switch mid-fade, a chirp over it.
        val worst = loudMixer()
        val settle = renderFrames(worst, 24_000)
        worst.switchRoom(RoomId.CAFE_STANDIN)
        val firstHalf = renderFrames(worst, profile.retirementFrames / 2)
        worst.scheduleChirp(worst.framesRendered)
        worst.scheduleChirp(worst.framesRendered + profile.retirementFrames / 4)
        val secondHalf = renderFrames(worst, profile.retirementFrames)
        val worstPeak = maxOf(peak(settle), peak(firstHalf), peak(secondHalf))

        // The pool-full sequence at the same levels, with chirps across the cut.
        val pool = loudMixer()
        val parts = ArrayList<FloatArray>()
        parts += renderFrames(pool, 24_000)
        pool.switchRoom(RoomId.CAFE_STANDIN)
        parts += renderFrames(pool, 960)
        pool.switchRoom(RoomId.PORCH_STANDIN)
        parts += renderFrames(pool, 960)
        pool.switchRoom(RoomId.CAFE_STANDIN)
        parts += renderFrames(pool, 960)
        pool.scheduleChirp(pool.framesRendered)
        pool.switchRoom(RoomId.PORCH_STANDIN)
        pool.switchRoom(RoomId.CAFE_STANDIN)
        parts += renderFrames(pool, 4_800)
        pool.scheduleChirp(pool.framesRendered + 480)
        parts += renderFrames(pool, 2 * profile.retirementFrames)
        val poolPeak = parts.maxOf { peak(it) }

        println("ceiling %.4f: worst case peak %.4f (%.2f dBFS), pool-full peak %.4f (%.2f dBFS)".format(
            ceiling, worstPeak, 20 * Math.log10(worstPeak.toDouble()), poolPeak, 20 * Math.log10(poolPeak.toDouble())))
        assertTrue(pool.cutFades == 1, "the pool-full sequence cut one fade")
        assertTrue(worstPeak <= ceiling, "worst case peak $worstPeak exceeds $ceiling")
        assertTrue(poolPeak <= ceiling, "pool-full peak $poolPeak exceeds $ceiling")
    }
}
