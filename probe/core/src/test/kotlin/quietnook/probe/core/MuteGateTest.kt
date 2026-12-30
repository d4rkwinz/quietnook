// MuteGateTest: the master mute gate of the M0 probe mixer, chirp included.
// Engineering evidence only: offline render results on a desktop JVM. They do
// not count for QN-01, QN-02 or any M0 threshold; those need a physical phone.
package quietnook.probe.core

import quietnook.probe.core.analysis.isDigitalSilence
import quietnook.probe.core.mix.Mixer
import kotlin.math.abs
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertTrue

class MuteGateTest {
    private val profile = ProbeProfile()
    private val second = 48_000

    private fun loudMixer(): Mixer {
        val m = Mixer(profile)
        for (s in 0 until ProbeProfile.SLOTS) m.setLevel(s, ProbeProfile.MAX_LEVEL)
        renderFrames(m, second)
        return m
    }

    @Test
    fun muteReachesExactDigitalSilenceIncludingChirp() {
        val mixer = loudMixer()
        val open = loudMixer()

        mixer.setMuted(true)
        val chirpAt = mixer.framesRendered + 4_800
        mixer.scheduleChirp(chirpAt)
        open.scheduleChirp(chirpAt)
        val muted = renderFrames(mixer, second)
        val unmuted = renderFrames(open, second)

        val ramp = profile.muteRampFrames
        assertFalse(isDigitalSilence(muted, 0, ramp), "the ramp starts from the mix")
        assertTrue(isDigitalSilence(muted, ramp, muted.size), "silent after the $ramp-frame ramp")
        // Without mute the chirp would be there.
        val chirpStart = 4_800
        val chirpEnd = chirpStart + profile.chirpFrames
        assertFalse(isDigitalSilence(unmuted, chirpStart, chirpEnd))
        assertTrue(isDigitalSilence(renderFrames(mixer, second)), "stays silent while muted")
    }

    @Test
    fun mutedLevelChangesAreSilentAndUnmuteRestoresMix() {
        val muted = loudMixer()
        val open = loudMixer()
        val started = muted.busesStarted

        muted.setMuted(true)
        renderFrames(muted, profile.muteRampFrames)
        renderFrames(open, profile.muteRampFrames)

        val newLevels = intArrayOf(20, 90, 0, 55, 70)
        for (s in newLevels.indices) {
            muted.setLevel(s, newLevels[s])
            open.setLevel(s, newLevels[s])
        }
        assertTrue(isDigitalSilence(renderFrames(muted, second)), "level changes while muted stay silent")
        renderFrames(open, second)

        muted.setMuted(false)
        renderFrames(muted, profile.muteRampFrames + profile.blockFrames)
        renderFrames(open, profile.muteRampFrames + profile.blockFrames)
        assertEquals(started, muted.busesStarted, "unmute starts no bus")

        val a = renderFrames(muted, second)
        val b = renderFrames(open, second)
        val tonesA = toneLevels(a, profile.porchTonesHz, 0, second)
        val tonesB = toneLevels(b, profile.porchTonesHz, 0, second)
        for (s in 0 until ProbeProfile.SLOTS) {
            if (newLevels[s] == 0) {
                assertTrue(tonesA[s] < -90.0 && tonesB[s] < -90.0, "slot $s at level 0")
                continue
            }
            val diff = abs(tonesA[s] - tonesB[s])
            assertTrue(diff <= 0.1, "slot $s differs by $diff dB after unmute")
        }
    }
}
