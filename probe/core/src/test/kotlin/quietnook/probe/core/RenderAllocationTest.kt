// RenderAllocationTest: the steady-state render of the M0 probe mixer allocates nothing.
// Engineering evidence only: offline render results on a desktop JVM. They do
// not count for QN-01, QN-02 or any M0 threshold; those need a physical phone.
package quietnook.probe.core

import quietnook.probe.core.mix.Mixer
import java.lang.management.ManagementFactory
import kotlin.test.Test
import kotlin.test.assertTrue

class RenderAllocationTest {
    private val profile = ProbeProfile()

    @Test
    fun steadyStateRenderAllocatesNothing() {
        val args = ManagementFactory.getRuntimeMXBean().inputArguments
        assertTrue("-XX:-DoEscapeAnalysis" in args, "the test JVM must run without escape analysis: $args")

        // The JIT tiers settle on spare mixers first; see warmUpJit.
        warmUpJit(profile)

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

    /** Level changes, room switches, mute toggles and chirps, one block at a time, for blocks [from, to). */
    private fun script(mixer: Mixer, buf: FloatArray, from: Int, to: Int) {
        var muted = false
        for (b in from until to) {
            if (b % 10 == 0) mixer.setLevel(b % ProbeProfile.SLOTS, (b * 7) % (ProbeProfile.MAX_LEVEL + 1))
            if (b % 50 == 0) mixer.switchRoom(if ((b / 50) % 2 == 0) RoomId.CAFE_STANDIN else RoomId.PORCH_STANDIN)
            if (b % 37 == 0) {
                muted = !muted
                mixer.setMuted(muted)
            }
            if (b % 100 == 5) mixer.scheduleChirp(mixer.framesRendered + profile.blockFrames)
            mixer.render(buf, buf.size)
        }
    }
}
