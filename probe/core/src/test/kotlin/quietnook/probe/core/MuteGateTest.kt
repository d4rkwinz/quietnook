// MuteGateTest: the master mute gate of the M0 probe mixer, chirp included.
// Engineering evidence only: offline render results on a desktop JVM. They do
// not count for QN-01, QN-02 or any M0 threshold; those need a physical phone.
package quietnook.probe.core

import quietnook.probe.core.analysis.isDigitalSilence
import quietnook.probe.core.mix.Mixer
import quietnook.probe.core.signal.SyncChirp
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
        // Without mute the chirp is there, exactly: the open render equals a render without a
        // chirp plus the reference chirp from its frame on, and nothing else.
        val plain = renderFrames(loudMixer(), second)
        val chirp = SyncChirp(profile)
        val chirpStart = 4_800
        for (i in unmuted.indices) {
            val k = i - chirpStart
            val expected = if (k in 0 until chirp.frames) plain[i] + chirp.sample(k) else plain[i]
            assertTrue(unmuted[i] == expected, "frame $i: ${unmuted[i]} instead of $expected")
        }
        assertTrue(isDigitalSilence(renderFrames(mixer, second)), "stays silent while muted")
    }

    @Test
    fun muteRampIsLinearAndUnmuteMidRampStaysWithinMix() {
        val muted = loudMixer()
        val open = loudMixer()
        val ramp = profile.muteRampFrames

        // Muting: the gain falls linearly over the ramp, sample j at 1 - (j + 1) / ramp,
        // so it is half at frame 480.
        muted.setMuted(true)
        val half = ramp / 2
        val a = renderFrames(muted, half)
        val b = renderFrames(open, half)
        for (j in 0 until half) {
            val g = 1.0 - (j + 1).toDouble() / ramp
            assertTrue(abs(a[j] - g * b[j]) <= 1e-6, "frame $j: ${a[j]} instead of ${g * b[j]}")
        }

        // Unmuting mid-ramp: the gain climbs from where it is to 1, never above the open mix,
        // and the output equals the open mix once the ramp has ended.
        muted.setMuted(false)
        val a2 = renderFrames(muted, ramp + profile.blockFrames)
        val b2 = renderFrames(open, ramp + profile.blockFrames)
        for (j in a2.indices) {
            assertTrue(abs(a2[j]) <= abs(b2[j]) + 1e-7, "frame $j above the open mix: ${a2[j]} vs ${b2[j]}")
            if (j >= ramp) assertTrue(a2[j] == b2[j], "frame $j after the ramp: ${a2[j]} vs ${b2[j]}")
        }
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
