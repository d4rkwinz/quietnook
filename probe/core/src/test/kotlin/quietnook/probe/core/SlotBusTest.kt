// SlotBusTest: slots, the level curve, smoothing and band isolation of the M0 probe mixer.
// Engineering evidence only: offline render results on a desktop JVM. They do
// not count for QN-01, QN-02 or any M0 threshold; those need a physical phone.
package quietnook.probe.core

import quietnook.probe.core.analysis.goertzelDb
import quietnook.probe.core.analysis.isDigitalSilence
import quietnook.probe.core.mix.Bus
import quietnook.probe.core.mix.Mixer
import quietnook.probe.core.signal.PinkNoise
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

        // During a room switch both buses play; level 0 must reach the outgoing bus too.
        val fading = Mixer(profile)
        for (s in 0 until ProbeProfile.SLOTS) fading.setLevel(s, 70)
        renderFrames(fading, settle)
        fading.switchRoom(RoomId.CAFE_STANDIN)
        renderFrames(fading, 4_800)
        assertEquals(2, fading.activeBusCount)
        for (s in 0 until ProbeProfile.SLOTS) fading.setLevel(s, 0)
        renderFrames(fading, settle)
        assertTrue(isDigitalSilence(renderFrames(fading, 48_000)), "level 0 on both buses mid-switch")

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

        // Linear in dB: every level from 1 to 100 sits on the line from -60 dB to 0 dB of the
        // slot maximum, so the middle of the curve is checked as well as its ends.
        for (level in 1..ProbeProfile.MAX_LEVEL) {
            val db = 20 * Math.log10(profile.levelToGain(level) / profile.slotMaxGain)
            assertEquals(-60.0 + (level - 1) * 60.0 / 99.0, db, 1e-9, "level $level")
        }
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

        // A level change during a ramp (a slider drag) also moves without a step.
        val dragged = bus.slot(3)
        dragged.setLevel(ProbeProfile.MAX_LEVEL)
        var last = dragged.gain
        var dragStep = 0.0
        repeat(1_000) {
            val g = dragged.nextGain()
            dragStep = maxOf(dragStep, abs(g - last))
            last = g
        }
        dragged.setLevel(0)
        repeat(2 * profile.smoothingFrames) {
            val g = dragged.nextGain()
            dragStep = maxOf(dragStep, abs(g - last))
            last = g
        }
        println("smoothing, reversed mid-ramp: max step %.6e (bound %.6e)".format(dragStep, bound))
        assertTrue(dragStep <= bound, "a step of $dragStep exceeds $bound after a reversal")
        assertEquals(0.0, last, "the reversed ramp ends at level 0")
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
        val toneRender = renderBus(toneOnly, 10 * 48_000)
        // The bed is the seeded pink noise at half the slot maximum gain.
        val pink = FloatArray(out.size)
        PinkNoise(profile.bedSeed).render(pink, 0, pink.size)
        val bedGain = profile.slotZeroBedShare * profile.slotMaxGain
        var worst = 0.0
        for (i in out.indices) worst = maxOf(worst, abs((out[i] - toneRender[i]) - bedGain * pink[i]))
        println("slot index 0 bed: largest difference from pink noise at half the slot maximum %.3e".format(worst))
        assertTrue(worst <= 1e-6, "the bed differs from its share by $worst")
    }
}
