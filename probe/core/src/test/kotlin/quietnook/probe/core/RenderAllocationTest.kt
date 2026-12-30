// RenderAllocationTest: the render of the M0 probe mixer allocates nothing, in the steady state
// and when a waiting room starts.
// Engineering evidence only: offline render results on a desktop JVM. They do
// not count for QN-01, QN-02 or any M0 threshold; those need a physical phone.
package quietnook.probe.core

import quietnook.probe.core.mix.Mixer
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertTrue

class RenderAllocationTest {
    private val profile = ProbeProfile()

    @Test
    fun steadyStateRenderAllocatesNothing() {
        assertAllocationJvmFlags()

        val mixer = Mixer(profile)
        val buf = FloatArray(profile.blockFrames)
        val blocksPerSecond = profile.sampleRate / profile.blockFrames

        // Warm-up: 1 s of the same commands.
        script(mixer, buf, 0, blocksPerSecond)

        val readCost = allocationReadCost()
        val before = allocatedBytes()
        script(mixer, buf, blocksPerSecond, 11 * blocksPerSecond)
        val after = allocatedBytes()

        println("steady state: 10 s rendered, %d bytes allocated (reading the counter costs %d), %d buses started, %d cuts".format(
            after - before, readCost, mixer.busesStarted, mixer.cutFades))
        assertTrue(mixer.cutFades > 0, "the script reaches the pool-full path")
        assertTrue(after - before <= readCost, "render allocated ${after - before} bytes")
    }

    @Test
    fun waitingRoomStartAndCutAllocateNothing() {
        assertAllocationJvmFlags()
        val buf = FloatArray(profile.blockFrames)

        // Warm-up: the same sequence once, so class loading and the first waiting request are behind us.
        waitingSequence(levelledMixer(buf), buf)

        val mixer = levelledMixer(buf)
        val readCost = allocationReadCost()
        val before = allocatedBytes()
        waitingSequence(mixer, buf)
        val after = allocatedBytes()

        println("waiting room: %d bytes allocated (reading the counter costs %d), %d buses started, %d cuts".format(
            after - before, readCost, mixer.busesStarted, mixer.cutFades))
        assertTrue(after - before <= readCost, "the waiting room and the cut allocated ${after - before} bytes")
        assertEquals(5, seen[0], "the café that waited has started: five buses started")
        assertEquals(5, seen[1], "five buses play after the waiting café started")
        assertEquals(1, seen[2], "no cut is in progress before the next request")
        assertEquals(2, seen[3], "the request while all five buses play cuts the oldest fade at once")
        assertEquals(5, seen[4], "the request waits: no bus starts at once")
        assertEquals(6, seen[5], "the waiting porch starts inside the measured span")
    }

    /** Counts read inside [waitingSequence]; an array made once, so recording allocates nothing. */
    private val seen = IntArray(6)

    private fun levelledMixer(buf: FloatArray): Mixer {
        val m = Mixer(profile)
        for (s in 0 until ProbeProfile.SLOTS) m.setLevel(s, 60)
        renderBlocks(m, buf, (profile.smoothingFrames + profile.blockFrames) / profile.blockFrames)
        return m
    }

    /**
     * The pool fills, a café waits and starts on the bus a cut frees; then a porch request comes
     * while all five buses play and none is cut, cuts the oldest fade at once (Mixer.kt, the
     * waiting branch of switchRoom) and starts when that cut ends. Bus starts are counted from the
     * first switch.
     */
    private fun waitingSequence(mixer: Mixer, buf: FloatArray) {
        val base = mixer.busesStarted
        val cutBlocks = (profile.muteRampFrames + profile.blockFrames) / profile.blockFrames
        mixer.switchRoom(RoomId.CAFE_STANDIN)
        renderBlocks(mixer, buf, 2)
        mixer.switchRoom(RoomId.PORCH_STANDIN)
        renderBlocks(mixer, buf, 2)
        mixer.switchRoom(RoomId.CAFE_STANDIN)
        renderBlocks(mixer, buf, 2)
        mixer.switchRoom(RoomId.PORCH_STANDIN) // cuts the oldest fade, starts on the spare
        mixer.switchRoom(RoomId.CAFE_STANDIN) // waits for a free bus
        renderBlocks(mixer, buf, cutBlocks)
        seen[0] = mixer.busesStarted - base
        seen[1] = mixer.activeBusCount
        seen[2] = mixer.cutFades
        mixer.switchRoom(RoomId.PORCH_STANDIN)
        seen[3] = mixer.cutFades
        seen[4] = mixer.busesStarted - base
        renderBlocks(mixer, buf, cutBlocks)
        seen[5] = mixer.busesStarted - base
        renderBlocks(mixer, buf, profile.retirementFrames / profile.blockFrames + 1)
    }

    private fun renderBlocks(mixer: Mixer, buf: FloatArray, blocks: Int) {
        for (b in 0 until blocks) mixer.render(buf, buf.size)
    }

    /** Level changes, room switches, mute toggles and chirps, one block at a time, for blocks [from, to). */
    private fun script(mixer: Mixer, buf: FloatArray, from: Int, to: Int) {
        var muted = false
        for (b in from until to) {
            if (b % 10 == 0) mixer.setLevel(b % ProbeProfile.SLOTS, (b * 7) % (ProbeProfile.MAX_LEVEL + 1))
            if (b % 50 == 0) mixer.switchRoom(if ((b / 50) % 2 == 0) RoomId.CAFE_STANDIN else RoomId.PORCH_STANDIN)
            // The pool fills and a room waits; then a request comes while all five buses play.
            // The first second, the warm-up, runs this burst once, so its first class loads are behind us.
            if (b % 100 == 60) {
                mixer.switchRoom(RoomId.CAFE_STANDIN)
                mixer.switchRoom(RoomId.PORCH_STANDIN)
                mixer.switchRoom(RoomId.CAFE_STANDIN)
            }
            if (b % 100 == 64) mixer.switchRoom(RoomId.PORCH_STANDIN)
            if (b % 37 == 0) {
                muted = !muted
                mixer.setMuted(muted)
            }
            if (b % 100 == 5) mixer.scheduleChirp(mixer.framesRendered + profile.blockFrames)
            mixer.render(buf, buf.size)
        }
    }
}
