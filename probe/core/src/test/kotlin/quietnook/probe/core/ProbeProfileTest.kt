// ProbeProfileTest: the declared probe values of the M0 signal core.
// Engineering evidence only: offline render results on a desktop JVM. They do
// not count for QN-01, QN-02 or any M0 threshold; those need a physical phone.
package quietnook.probe.core

import kotlin.math.pow
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertTrue

class ProbeProfileTest {

    @Test
    fun declaredValuesMatchBlueprint() {
        val p = ProbeProfile()

        // Sample rate and block.
        assertEquals(48_000, p.sampleRate)
        assertEquals(480, p.blockFrames)

        // Level curve: 0 silent, 1..100 linear in dB from -60 dB to 0 dB of the slot maximum.
        assertEquals(100, ProbeProfile.MAX_LEVEL)
        assertEquals(-60.0, p.levelFloorDb)
        assertEquals(0.0, p.levelTopDb)
        assertEquals(0.0, p.levelToGain(0))
        assertEquals(p.slotMaxGain * 10.0.pow(-60.0 / 20.0), p.levelToGain(1), 1e-15)
        assertEquals(p.slotMaxGain, p.levelToGain(100), 1e-15)
        // The middle of the curve: level 50 is -60 + 49 * 60 / 99 = -30.303 dB of the slot maximum.
        assertEquals(p.slotMaxGain * 10.0.pow(-30.303030303030305 / 20.0), p.levelToGain(50), 1e-15)

        // Slot maximum, and slot index 0 (product slot 1) holding bed and tone at half each.
        assertEquals(5, ProbeProfile.SLOTS)
        assertEquals(-17.0, p.slotMaxDbfs)
        assertEquals(10.0.pow(-17.0 / 20.0), p.slotMaxGain, 1e-15)
        assertEquals(0.5, p.slotZeroBedShare)
        assertEquals(0.5, p.slotZeroToneShare)

        // Smoothing, retirement and mute ramp.
        assertEquals(50, p.smoothingMs)
        assertEquals(2_400, p.smoothingFrames)
        assertEquals(2_000, p.retirementMs)
        assertEquals(96_000, p.retirementFrames)
        assertEquals(20, p.muteRampMs)
        assertEquals(960, p.muteRampFrames)

        // Bus pool.
        assertEquals(4, p.poolBuses)
        assertEquals(1, p.spareBuses)

        // Stand-in tones.
        assertEquals(listOf(870.0, 1_270.0, 1_520.0, 1_700.0, 1_900.0), p.porchTonesHz)
        assertEquals(listOf(550.0, 810.0, 1_050.0, 1_400.0, 1_460.0), p.cafeTonesHz)

        // Bed.
        assertTrue(p.bedEnabled)

        // Sync chirp.
        assertEquals(100, p.chirpMs)
        assertEquals(4_800, p.chirpFrames)
        assertEquals(2_500.0, p.chirpStartHz)
        assertEquals(6_000.0, p.chirpEndHz)
        assertEquals(-20.0, p.chirpDbfs)

        // Peak ceiling.
        assertEquals(-1.0, p.peakCeilingDbfs)
        assertEquals(0.8913, p.peakCeiling, 1e-4)
    }

    @Test
    fun profilesBeyondTheLevelBudgetAreRefused() {
        // Five slots at the slot maximum plus the chirp must stay at or below the ceiling.
        assertFailsWith<IllegalArgumentException> { ProbeProfile(slotMaxDbfs = -10.0) }
        assertFailsWith<IllegalArgumentException> { ProbeProfile(chirpDbfs = -3.0) }
        assertFailsWith<IllegalArgumentException> { ProbeProfile(levelTopDb = 1.0) }
        assertFailsWith<IllegalArgumentException> { ProbeProfile(muteRampMs = 2_001) }
        assertFailsWith<IllegalArgumentException> { ProbeProfile(slotZeroBedShare = -0.1) }
        assertFailsWith<IllegalArgumentException> { ProbeProfile(slotZeroToneShare = -0.1) }
        ProbeProfile(muteRampMs = 2_000)
    }

    @Test
    fun ceilingAboveFullScaleAndInvertedLevelRangeAreRefused() {
        // A ceiling above full scale passes the level budget and lets the output clip.
        assertFailsWith<IllegalArgumentException> { ProbeProfile(peakCeilingDbfs = 0.5) }
        assertFailsWith<IllegalArgumentException> { ProbeProfile(peakCeilingDbfs = 0.1) }
        assertFailsWith<IllegalArgumentException> { ProbeProfile(peakCeilingDbfs = Double.MIN_VALUE) }
        ProbeProfile(peakCeilingDbfs = 0.0)
        // The level floor must lie below the level top, or the curve does not rise.
        assertFailsWith<IllegalArgumentException> { ProbeProfile(levelFloorDb = 0.5) }
        assertFailsWith<IllegalArgumentException> { ProbeProfile(levelFloorDb = 0.0) }
        assertFailsWith<IllegalArgumentException> { ProbeProfile(levelFloorDb = -10.0, levelTopDb = -30.0) }
    }
}
