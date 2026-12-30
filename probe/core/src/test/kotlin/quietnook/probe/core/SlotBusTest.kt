// SlotBusTest: slots, the level curve, smoothing and band isolation of the M0 probe mixer.
// Engineering evidence only: offline render results on a desktop JVM. They do
// not count for QN-01, QN-02 or any M0 threshold; those need a physical phone.
package quietnook.probe.core

import quietnook.probe.core.analysis.goertzelDb
import quietnook.probe.core.analysis.isDigitalSilence
import quietnook.probe.core.mix.Bus
import quietnook.probe.core.mix.Mixer
import kotlin.math.abs
import kotlin.test.Test
import kotlin.test.assertContentEquals
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertTrue

class SlotBusTest {
    private val profile = ProbeProfile()
    private val settle = profile.smoothingFrames + profile.blockFrames

    @Test
    fun levelZeroIsExactSilence() {
        // A new mixer has every slot at level 0.
        val mixer = Mixer(profile)
        assertTrue(isDigitalSilence(renderFrames(mixer, 48_000)), "new mixer")

        // Levels raised, then all set back to 0: silent once the smoothing has ended.
        for (s in 0 until ProbeProfile.SLOTS) mixer.setLevel(s, 70)
        assertTrue(!isDigitalSilence(renderFrames(mixer, 9_600)), "audible at level 70")
        for (s in 0 until ProbeProfile.SLOTS) mixer.setLevel(s, 0)
        renderFrames(mixer, settle)
        assertTrue(isDigitalSilence(renderFrames(mixer, 48_000)), "back at level 0")

        // A lone bus at level 0, bed on.
        val bus = Bus(profile)
        bus.start(RoomId.PORCH_STANDIN, IntArray(ProbeProfile.SLOTS))
        assertTrue(isDigitalSilence(renderBus(bus, 48_000)), "bus at level 0")
    }

    @Test
    fun levelCurveIsMonotonic() {
        assertEquals(0.0, profile.levelToGain(0))
        for (level in 1..ProbeProfile.MAX_LEVEL) {
            assertTrue(profile.levelToGain(level) > profile.levelToGain(level - 1), "level $level")
        }
        assertEquals(profile.slotMaxGain, profile.levelToGain(ProbeProfile.MAX_LEVEL), 1e-15)
    }

    @Test
    fun gainEnvelopeStepStaysWithinSmoothingSlope() {
        val bus = Bus(profile)
        bus.start(RoomId.PORCH_STANDIN, IntArray(ProbeProfile.SLOTS))
        val slot = bus.slot(2)
        assertEquals(0.0, slot.gain)

        slot.setLevel(ProbeProfile.MAX_LEVEL)
        val target = profile.slotMaxGain
        val trace = DoubleArray(4 * profile.smoothingFrames) { slot.nextGain() }

        val bound = target / profile.smoothingFrames + 1e-6 * target
        var previous = 0.0
        var maxStep = 0.0
        for (g in trace) {
            maxStep = maxOf(maxStep, abs(g - previous))
            previous = g
        }
        val reached = trace.indexOfFirst { it == target }
        println("smoothing: max step %.6e (bound %.6e), target reached at sample %d".format(maxStep, bound, reached + 1))
        assertTrue(maxStep <= bound, "a step of $maxStep exceeds $bound")
        assertTrue(reached >= 0 && reached + 1 <= profile.smoothingFrames + profile.blockFrames, "reached at ${reached + 1}")
        assertTrue(trace.drop(reached).all { it == target }, "stays at the target")
    }

    @Test
    fun sweepingOneSlotChangesOnlyItsOwnBand() {
        val quiet = profile.copy(bedEnabled = false)
        val window = 48_000
        var worstOther = 0.0
        for (room in RoomId.entries) {
            val tones = quiet.tonesOf(room)
            for (k in 0 until ProbeProfile.SLOTS) {
                val mixer = Mixer(quiet)
                if (room != RoomId.PORCH_STANDIN) {
                    mixer.switchRoom(room)
                    renderFrames(mixer, quiet.retirementFrames)
                }
                for (s in 0 until ProbeProfile.SLOTS) mixer.setLevel(s, 50)
                renderFrames(mixer, settle)

                val readings = ArrayList<DoubleArray>()
                for (level in intArrayOf(0, 50, 100)) {
                    mixer.setLevel(k, level)
                    renderFrames(mixer, settle)
                    val w = renderFrames(mixer, window)
                    readings += toneLevels(w, tones, 0, window)
                }
                assertTrue(
                    readings[1][k] > readings[0][k] && readings[2][k] > readings[1][k],
                    "$room slot $k must rise: ${readings.map { it[k] }}",
                )
                for (o in 0 until ProbeProfile.SLOTS) {
                    if (o == k) continue
                    val values = readings.map { it[o] }
                    val spread = values.max() - values.min()
                    worstOther = maxOf(worstOther, spread)
                    assertTrue(spread < 0.5, "$room slot $o moved $spread dB while slot $k swept")
                }
            }
        }
        println("sweep: largest change of another slot's band %.3e dB".format(worstOther))
    }

    @Test
    fun invalidLevelOrSlotIsRejected() {
        val a = Mixer(profile)
        val b = Mixer(profile)
        for (m in listOf(a, b)) for (s in 0 until ProbeProfile.SLOTS) m.setLevel(s, 50)
        renderFrames(a, 4_800)
        renderFrames(b, 4_800)

        assertFailsWith<IllegalArgumentException> { a.setLevel(5, 50) }
        assertFailsWith<IllegalArgumentException> { a.setLevel(-1, 50) }
        assertFailsWith<IllegalArgumentException> { a.setLevel(0, 101) }
        assertFailsWith<IllegalArgumentException> { a.setLevel(0, -1) }

        assertContentEquals(renderFrames(b, 24_000), renderFrames(a, 24_000), "the mix is unchanged")
    }

    @Test
    fun slotOneBedAndToneStayWithinSlotMaximum() {
        // Slot index 0 (the first slot, product slot 1) holds the bed and the tone.
        val levels = intArrayOf(ProbeProfile.MAX_LEVEL, 0, 0, 0, 0)
        val bus = Bus(profile)
        bus.start(RoomId.PORCH_STANDIN, levels)
        val out = renderBus(bus, 10 * 48_000)
        val peak = out.maxOf { abs(it) }
        val tone = goertzelDb(out, profile.porchTonesHz[0], profile.sampleRate)
        println("slot index 0 at level 100: peak %.6f (slot maximum %.6f), tone %.3f dBFS".format(peak, profile.slotMaxGain, tone))
        assertTrue(peak <= profile.slotMaxGain.toFloat(), "peak $peak exceeds the slot maximum")

        // The tone plays at half the slot maximum, and the bed is there too.
        assertEquals(profile.slotMaxDbfs - 6.0206, tone, 0.5, "tone at half the slot maximum")
        val toneOnly = Bus(profile.copy(bedEnabled = false))
        toneOnly.start(RoomId.PORCH_STANDIN, levels)
        assertTrue(!out.contentEquals(renderBus(toneOnly, 10 * 48_000)), "the bed is mixed in")
    }
}
