// RoomSwitchTest: room switch, retirement, the bus pool and latest-request-wins of the M0 probe mixer.
// Engineering evidence only: offline render results on a desktop JVM. They do
// not count for QN-01, QN-02 or any M0 threshold; those need a physical phone.
package quietnook.probe.core

import quietnook.probe.core.mix.Bus
import quietnook.probe.core.mix.Mixer
import kotlin.test.Test
import kotlin.test.assertContentEquals
import kotlin.test.assertEquals
import kotlin.test.assertTrue

class RoomSwitchTest {
    private val profile = ProbeProfile()
    private val second = 48_000
    private val levels = intArrayOf(60, 60, 60, 60, 60)

    private fun mixerAt(p: ProbeProfile, lv: IntArray): Mixer {
        val m = Mixer(p)
        for (s in lv.indices) m.setLevel(s, lv[s])
        renderFrames(m, p.smoothingFrames + p.blockFrames)
        return m
    }

    /** A café bus started at its own start frame with generators reset: the porch bus never existed. */
    private fun cafeReference(p: ProbeProfile, lv: IntArray, frames: Int): FloatArray {
        val bus = Bus(p)
        bus.start(RoomId.CAFE_STANDIN, lv)
        return renderBus(bus, frames)
    }

    @Test
    fun switchRetiresOutgoingWithinIntervalBedOff() {
        val quiet = profile.copy(bedEnabled = false)
        val mixer = mixerAt(quiet, levels)
        mixer.switchRoom(RoomId.CAFE_STANDIN)
        assertEquals(2, mixer.activeBusCount)

        val fade = renderFrames(mixer, quiet.retirementFrames)
        val porch = quiet.porchTonesHz
        val cafe = quiet.cafeTonesHz
        val cafe1 = toneLevels(fade, cafe, 0, second)
        val cafe2 = toneLevels(fade, cafe, second, second)
        val porch1 = toneLevels(fade, porch, 0, second)
        val porch2 = toneLevels(fade, porch, second, second)
        for (i in 0 until ProbeProfile.SLOTS) {
            assertTrue(cafe2[i] > cafe1[i], "café ${cafe[i]} Hz rises: ${cafe1[i]} -> ${cafe2[i]}")
            assertTrue(porch2[i] < porch1[i], "porch ${porch[i]} Hz falls: ${porch1[i]} -> ${porch2[i]}")
        }

        assertEquals(1, mixer.activeBusCount, "one bus after the interval")
        val after = renderFrames(mixer, second)
        val porchAfter = toneLevels(after, porch, 0, second)
        println("after retirement: porch tones %s dBFS".format(porchAfter.joinToString { "%.1f".format(it) }))
        for (i in 0 until ProbeProfile.SLOTS) {
            assertTrue(porchAfter[i] < -90.0, "porch ${porch[i]} Hz reads ${porchAfter[i]} dBFS")
        }
        assertEquals(1, mixer.activeBusCount)
    }

    @Test
    fun retirementWithBedMatchesNeverExistedReference() {
        val mixer = mixerAt(profile, levels)
        mixer.switchRoom(RoomId.CAFE_STANDIN)
        renderFrames(mixer, profile.retirementFrames)
        val tail = renderFrames(mixer, 2 * second)

        val reference = cafeReference(profile, levels, profile.retirementFrames + 2 * second)
        val expected = reference.copyOfRange(profile.retirementFrames, reference.size)
        assertEquals(1, mixer.activeBusCount)
        assertContentEquals(expected, tail, "sample-identical to a café-only render")
    }

    @Test
    fun rapidSwitchesLeaveOneActiveBusAfterInterval() {
        val mixer = mixerAt(profile, levels)
        // Porch, café, porch, café, all within 100 ms (4 800 frames).
        mixer.switchRoom(RoomId.CAFE_STANDIN)
        renderFrames(mixer, 1_440)
        mixer.switchRoom(RoomId.PORCH_STANDIN)
        renderFrames(mixer, 1_440)
        mixer.switchRoom(RoomId.CAFE_STANDIN)
        assertEquals(4, mixer.activeBusCount)
        assertEquals(4, mixer.busesStarted)

        renderFrames(mixer, profile.retirementFrames)
        assertEquals(1, mixer.activeBusCount, "one bus after the interval from the final switch")
        val tail = renderFrames(mixer, 2 * second)

        val reference = cafeReference(profile, levels, profile.retirementFrames + 2 * second)
        assertContentEquals(reference.copyOfRange(profile.retirementFrames, reference.size), tail)
    }

    @Test
    fun fullPoolUsesSpareBusAndLatestRoomWins() {
        val quiet = profile.copy(bedEnabled = false)
        val total = 2 * quiet.retirementFrames + 2 * second
        val buf = FloatArray(quiet.blockFrames)

        // Warm-up: the JIT tiers (see warmUpJit), then the same sequence once.
        warmUpJit(quiet)
        poolFullSequence(mixerAt(quiet, levels), buf, FloatArray(total), quiet)

        val capture = FloatArray(total)
        val mixer = mixerAt(quiet, levels)
        val startedBefore = mixer.busesStarted
        val readCost = allocationReadCost()
        val before = allocatedBytes()
        val cutsAfterFifth = poolFullSequence(mixer, buf, capture, quiet)
        val after = allocatedBytes()
        println("pool full: allocated %d bytes across the sequence (reading the counter costs %d)".format(after - before, readCost))
        assertTrue(after - before <= readCost, "allocated ${after - before} bytes, read cost $readCost")

        assertEquals(1, cutsAfterFifth, "the fifth request cuts the oldest fade")
        assertEquals(1, mixer.cutFades, "no further cut")
        assertEquals(startedBefore + 5, mixer.busesStarted, "four requests started at once and the latest pending one later")
        assertEquals(1, mixer.activeBusCount)

        val tail = total - second
        val cafe = toneLevels(capture, quiet.cafeTonesHz, tail, second)
        val porch = toneLevels(capture, quiet.porchTonesHz, tail, second)
        println("pool full, last second: café %s, porch %s dBFS".format(
            cafe.joinToString { "%.1f".format(it) }, porch.joinToString { "%.1f".format(it) }))
        for (i in 0 until ProbeProfile.SLOTS) {
            // The level the curve gives; slot index 0 plays its tone at half the slot maximum.
            val share = if (i == 0) quiet.slotZeroToneShare else 1.0
            val expected = 20 * Math.log10(share * quiet.levelToGain(levels[i]))
            assertEquals(expected, cafe[i], 0.5, "café ${quiet.cafeTonesHz[i]} Hz is heard at its level")
            assertTrue(porch[i] < -90.0, "porch ${quiet.porchTonesHz[i]} Hz is gone: ${porch[i]}")
        }
    }

    /** Runs the pool-full sequence into [capture] without allocating; returns cutFades after the fifth request. */
    private fun poolFullSequence(mixer: Mixer, buf: FloatArray, capture: FloatArray, p: ProbeProfile): Int {
        var at = 0
        mixer.switchRoom(RoomId.CAFE_STANDIN)
        at = renderInto(mixer, buf, capture, at, 960)
        mixer.switchRoom(RoomId.PORCH_STANDIN)
        at = renderInto(mixer, buf, capture, at, 960)
        mixer.switchRoom(RoomId.CAFE_STANDIN)
        at = renderInto(mixer, buf, capture, at, 960)
        // Four buses are fading now; the next request cuts the oldest and starts on the spare.
        mixer.switchRoom(RoomId.PORCH_STANDIN)
        val cuts = mixer.cutFades
        // While no bus is free, the latest request replaces earlier ones.
        mixer.switchRoom(RoomId.CAFE_STANDIN)
        mixer.switchRoom(RoomId.PORCH_STANDIN)
        mixer.switchRoom(RoomId.CAFE_STANDIN)
        renderInto(mixer, buf, capture, at, capture.size - at)
        check(p.blockFrames == buf.size)
        return cuts
    }

    private fun renderInto(mixer: Mixer, buf: FloatArray, capture: FloatArray, at: Int, frames: Int): Int {
        var done = 0
        while (done < frames) {
            val n = minOf(buf.size, frames - done)
            mixer.render(buf, n)
            System.arraycopy(buf, 0, capture, at + done, n)
            done += n
        }
        return at + frames
    }

    @Test
    fun sameRoomSelectionChangesNothing() {
        val a = mixerAt(profile, levels)
        val b = mixerAt(profile, levels)
        a.switchRoom(RoomId.PORCH_STANDIN)
        assertEquals(1, a.activeBusCount)
        assertEquals(b.busesStarted, a.busesStarted)
        assertContentEquals(renderFrames(b, second), renderFrames(a, second), "selecting the active room")

        // Mid-fade, selecting the incoming room again starts and fades nothing.
        a.switchRoom(RoomId.CAFE_STANDIN)
        b.switchRoom(RoomId.CAFE_STANDIN)
        assertContentEquals(renderFrames(b, 24_000), renderFrames(a, 24_000))
        a.switchRoom(RoomId.CAFE_STANDIN)
        assertEquals(b.busesStarted, a.busesStarted)
        assertEquals(b.activeBusCount, a.activeBusCount)
        assertContentEquals(renderFrames(b, profile.retirementFrames), renderFrames(a, profile.retirementFrames))
    }
}
