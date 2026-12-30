// RoomSwitchTest: room switch, retirement, the bus pool and latest-request-wins of the M0 probe mixer.
// Engineering evidence only: offline render results on a desktop JVM. They do
// not count for QN-01, QN-02 or any M0 threshold; those need a physical phone.
package quietnook.probe.core

import quietnook.probe.core.mix.Bus
import quietnook.probe.core.mix.Mixer
import kotlin.math.abs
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
            // Linear fades: the mean gain goes from 0.25 to 0.75 (+9.5 dB), and the other way.
            assertTrue(cafe2[i] > cafe1[i] + 6.0, "café ${cafe[i]} Hz rises: ${cafe1[i]} -> ${cafe2[i]}")
            assertTrue(porch2[i] < porch1[i] - 6.0, "porch ${porch[i]} Hz falls: ${porch1[i]} -> ${porch2[i]}")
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
        assertAllocationJvmFlags()
        val quiet = profile.copy(bedEnabled = false)
        val total = 2 * quiet.retirementFrames + 2 * second
        val buf = FloatArray(quiet.blockFrames)

        // Warm-up: the same sequence once, so class loading and first calls are behind us.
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

        // The fifth bus starts on the spare in the same call; it does not wait for the cut.
        assertEquals(startedBefore + 4, startedAfterFifth, "the fifth request starts its bus at once")
        assertEquals(5, activeAfterFifth, "the fifth request starts its bus at once: five buses play")
        assertEquals(1, cutsAfterFifth, "the fifth request cuts the oldest fade")
        assertEquals(1, mixer.cutFades, "no further cut")
        // The waiting requests were café then porch, and porch had already started: the latest
        // request wins, so the waiting café never starts. First-wins would start a fifth bus.
        assertEquals(startedBefore + 4, mixer.busesStarted, "four requests started; the waiting café was replaced")
        assertEquals(1, mixer.activeBusCount)

        // The cut is the oldest fade, the loudest bus here, ramped over the mute-ramp time:
        // still above half its level in the first 5 ms, below a tenth after 20 ms.
        val cutAt = 3 * 960
        val peakBefore = peakOf(capture, cutAt - 960, cutAt)
        val early = peakOf(capture, cutAt, cutAt + 240)
        val late = peakOf(capture, cutAt + quiet.muteRampFrames, cutAt + 2 * quiet.muteRampFrames)
        println("pool full, cut: peak %.5f before, %.5f in the first 5 ms, %.5f from 20 ms".format(peakBefore, early, late))
        assertTrue(early > 0.5 * peakBefore, "the cut is a ramp, not a jump")
        assertTrue(late < 0.1 * peakBefore, "the oldest, loudest fade is the one cut")

        val tail = total - second
        val cafe = toneLevels(capture, quiet.cafeTonesHz, tail, second)
        val porch = toneLevels(capture, quiet.porchTonesHz, tail, second)
        println("pool full, last second: porch %s, café %s dBFS".format(
            porch.joinToString { "%.1f".format(it) }, cafe.joinToString { "%.1f".format(it) }))
        for (i in 0 until ProbeProfile.SLOTS) {
            // The level the curve gives; slot index 0 plays its tone at half the slot maximum.
            val share = if (i == 0) quiet.slotZeroToneShare else 1.0
            val expected = 20 * Math.log10(share * quiet.levelToGain(levels[i]))
            assertEquals(expected, porch[i], 0.5, "porch ${quiet.porchTonesHz[i]} Hz is heard at its level")
            assertTrue(cafe[i] < -90.0, "café ${quiet.cafeTonesHz[i]} Hz is gone: ${cafe[i]}")
        }
    }

    private fun peakOf(samples: FloatArray, from: Int, to: Int): Float {
        var p = 0f
        for (i in from until to) p = maxOf(p, abs(samples[i]))
        return p
    }

    // busesStarted and activeBusCount right after the fifth request, set by poolFullSequence.
    private var startedAfterFifth = 0
    private var activeAfterFifth = 0

    @Test
    fun cutNeverLengthensAFade() {
        // The first fade has 1 440 frames left at the second switch and 480 at the fourth,
        // which cuts it: the cut keeps those 480 frames instead of the 960-frame mute ramp.
        val mixer = mixerAt(profile.copy(bedEnabled = false), levels)
        mixer.switchRoom(RoomId.CAFE_STANDIN)
        renderFrames(mixer, profile.retirementFrames - 1_440)
        mixer.switchRoom(RoomId.PORCH_STANDIN)
        renderFrames(mixer, 480)
        mixer.switchRoom(RoomId.CAFE_STANDIN)
        renderFrames(mixer, 480)
        mixer.switchRoom(RoomId.PORCH_STANDIN)
        assertEquals(1, mixer.cutFades, "the fourth switch cuts the first fade")
        assertEquals(5, mixer.activeBusCount)
        renderFrames(mixer, 480)
        assertEquals(4, mixer.activeBusCount, "the first fade had 480 frames left and ends on time")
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
        startedAfterFifth = mixer.busesStarted
        activeAfterFifth = mixer.activeBusCount
        // While no bus is free, the latest request replaces earlier ones. The waiting requests
        // begin with café and end with porch, the room already starting.
        mixer.switchRoom(RoomId.CAFE_STANDIN)
        mixer.switchRoom(RoomId.PORCH_STANDIN)
        mixer.switchRoom(RoomId.CAFE_STANDIN)
        mixer.switchRoom(RoomId.PORCH_STANDIN)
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

    @Test
    fun switchAfterAWaitingRoomStartedCutsAtOnce() {
        val quiet = profile.copy(bedEnabled = false)
        val mixer = mixerAt(quiet, levels)
        val base = mixer.busesStarted
        mixer.switchRoom(RoomId.CAFE_STANDIN)
        renderFrames(mixer, 960)
        mixer.switchRoom(RoomId.PORCH_STANDIN)
        renderFrames(mixer, 960)
        mixer.switchRoom(RoomId.CAFE_STANDIN)
        renderFrames(mixer, 960)
        mixer.switchRoom(RoomId.PORCH_STANDIN) // cuts the oldest fade, starts on the spare
        mixer.switchRoom(RoomId.CAFE_STANDIN) // waits for a free bus
        assertEquals(1, mixer.cutFades)
        assertEquals(base + 4, mixer.busesStarted)

        // The cut bus frees and the waiting café starts on it: five buses play, none is cut.
        renderFrames(mixer, quiet.muteRampFrames + quiet.blockFrames)
        assertEquals(base + 5, mixer.busesStarted)
        assertEquals(5, mixer.activeBusCount)

        // The next request cuts the oldest fade at once and starts within the cut.
        mixer.switchRoom(RoomId.PORCH_STANDIN)
        assertEquals(2, mixer.cutFades, "the request cuts the oldest fade")
        renderFrames(mixer, quiet.muteRampFrames + quiet.blockFrames)
        assertEquals(base + 6, mixer.busesStarted, "porch starts within the mute ramp plus one block")

        renderFrames(mixer, quiet.retirementFrames)
        assertEquals(1, mixer.activeBusCount)
        val tail = renderFrames(mixer, second)
        val porch = toneLevels(tail, quiet.porchTonesHz, 0, second)
        val cafe = toneLevels(tail, quiet.cafeTonesHz, 0, second)
        for (i in 0 until ProbeProfile.SLOTS) {
            assertTrue(porch[i] > -60.0, "porch ${quiet.porchTonesHz[i]} Hz is heard: ${porch[i]}")
            assertTrue(cafe[i] < -90.0, "café ${quiet.cafeTonesHz[i]} Hz is gone: ${cafe[i]}")
        }
    }

    @Test
    fun reusedBusSoundsLikeANewOne() {
        // Porch plays on the first bus; café starts on the second, and the first bus retires.
        val mixer = mixerAt(profile, levels)
        mixer.switchRoom(RoomId.CAFE_STANDIN)
        renderFrames(mixer, profile.retirementFrames)
        assertEquals(1, mixer.activeBusCount)

        // Porch again: the pool hands back the first bus, whose tones and bed have run on.
        mixer.switchRoom(RoomId.PORCH_STANDIN)
        renderFrames(mixer, profile.retirementFrames)
        assertEquals(1, mixer.activeBusCount)
        val tail = renderFrames(mixer, 2 * second)

        // It must sound like a new bus: generators and seeded bed reset at its start frame.
        val fresh = Bus(profile)
        fresh.start(RoomId.PORCH_STANDIN, levels)
        val reference = renderBus(fresh, profile.retirementFrames + 2 * second)
        assertContentEquals(reference.copyOfRange(profile.retirementFrames, reference.size), tail)
    }

    @Test
    fun blockSizeDoesNotChangeOutput() {
        val outputs = intArrayOf(480, 192, 1_024).map { scriptedRender(it) }
        for (k in 1 until outputs.size) {
            assertEquals(outputs[0].size, outputs[k].size)
            for (i in outputs[0].indices) {
                assertTrue(outputs[0][i] == outputs[k][i], "render $k differs at frame $i: ${outputs[0][i]} vs ${outputs[k][i]}")
            }
        }
    }

    /** The same commands, each at a frame that is a multiple of 480, 192 and 1 024. */
    private fun scriptedRender(block: Int): FloatArray {
        val segment = 15_360
        val mixer = Mixer(profile)
        val parts = ArrayList<FloatArray>()
        for (s in 0 until ProbeProfile.SLOTS) mixer.setLevel(s, 40 + 10 * s)
        parts += renderFrames(mixer, segment, block)
        mixer.switchRoom(RoomId.CAFE_STANDIN)
        mixer.scheduleChirp(mixer.framesRendered + 1_000)
        parts += renderFrames(mixer, segment, block)
        mixer.setLevel(2, 90)
        mixer.setMuted(true)
        parts += renderFrames(mixer, segment, block)
        mixer.setMuted(false)
        mixer.setLevel(0, 10)
        parts += renderFrames(mixer, segment, block)
        mixer.switchRoom(RoomId.PORCH_STANDIN)
        repeat(9) { parts += renderFrames(mixer, segment, block) }
        val out = FloatArray(parts.sumOf { it.size })
        var at = 0
        for (p in parts) {
            p.copyInto(out, at)
            at += p.size
        }
        return out
    }
}
