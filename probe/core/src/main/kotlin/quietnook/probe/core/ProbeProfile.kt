package quietnook.probe.core

import kotlin.math.pow

/**
 * The declared values of the M0 probe. These are probe values, not product values:
 * product mixes, rooms and sounds stay open under decision D7.
 *
 * Slots are indexed 0 to 4. Slot index 0 is the first slot (product slot 1); it holds
 * the bed and a tone, each at half the slot maximum.
 */
data class ProbeProfile(
    val sampleRate: Int = 48_000,
    val blockFrames: Int = 480,
    val levelFloorDb: Double = -60.0,
    val levelTopDb: Double = 0.0,
    val slotMaxDbfs: Double = -17.0,
    val slotZeroBedShare: Double = 0.5,
    val slotZeroToneShare: Double = 0.5,
    val smoothingMs: Int = 50,
    val retirementMs: Int = 2_000,
    val muteRampMs: Int = 20,
    val poolBuses: Int = 4,
    val spareBuses: Int = 1,
    val porchTonesHz: List<Double> = listOf(870.0, 1_270.0, 1_520.0, 1_700.0, 1_900.0),
    val cafeTonesHz: List<Double> = listOf(550.0, 810.0, 1_050.0, 1_400.0, 1_460.0),
    val bedEnabled: Boolean = true,
    val bedSeed: Long = 0x5EEDL,
    val chirpMs: Int = 100,
    val chirpStartHz: Double = 2_500.0,
    val chirpEndHz: Double = 6_000.0,
    val chirpDbfs: Double = -20.0,
    val peakCeilingDbfs: Double = -1.0,
) {
    init {
        require(sampleRate > 0 && blockFrames > 0) { "sample rate and block must be positive" }
        require(porchTonesHz.size == SLOTS && cafeTonesHz.size == SLOTS) { "each room has $SLOTS tones" }
        require(poolBuses >= 1 && spareBuses >= 1) { "the pool needs a bus and a spare" }
        require(smoothingMs > 0 && retirementMs > 0 && muteRampMs > 0 && chirpMs > 0) { "durations must be positive" }
        require(slotZeroBedShare >= 0.0 && slotZeroToneShare >= 0.0) { "slot index 0 shares must not be negative" }
        require(slotZeroBedShare + slotZeroToneShare <= 1.0) { "slot index 0 must stay within the slot maximum" }
        require(levelTopDb <= 0.0) { "level 100 must not exceed the slot maximum" }
        require(levelFloorDb < levelTopDb) { "the level floor must lie below the level top" }
        require(peakCeilingDbfs <= 0.0) { "the peak ceiling must not exceed full scale" }
        require(muteRampMs <= retirementMs) { "a cut fade must not outlast the retirement interval" }
        // The mixer has no limiter: the level budget alone keeps the peak at or below the ceiling.
        require(SLOTS * slotMaxGain + chirpGain <= peakCeiling) {
            "five slots at the slot maximum plus the chirp must stay at or below the peak ceiling"
        }
    }

    val smoothingFrames: Int get() = framesOf(smoothingMs)
    val retirementFrames: Int get() = framesOf(retirementMs)
    val muteRampFrames: Int get() = framesOf(muteRampMs)
    val chirpFrames: Int get() = framesOf(chirpMs)
    val totalBuses: Int get() = poolBuses + spareBuses

    /** Linear gain of a slot at level 100. */
    val slotMaxGain: Double get() = dbToGain(slotMaxDbfs)
    val chirpGain: Double get() = dbToGain(chirpDbfs)
    val peakCeiling: Double get() = dbToGain(peakCeilingDbfs)

    fun tonesOf(room: RoomId): List<Double> = when (room) {
        RoomId.PORCH_STANDIN -> porchTonesHz
        RoomId.CAFE_STANDIN -> cafeTonesHz
    }

    /** Level 0 is silence; levels 1 to 100 are linear in dB from levelFloorDb to levelTopDb of the slot maximum. */
    fun levelToGain(level: Int): Double {
        require(level in 0..MAX_LEVEL) { "level must be in 0..$MAX_LEVEL" }
        if (level == 0) return 0.0
        val db = levelFloorDb + (level - 1) * (levelTopDb - levelFloorDb) / (MAX_LEVEL - 1)
        return slotMaxGain * dbToGain(db)
    }

    private fun framesOf(ms: Int): Int = (sampleRate.toLong() * ms / 1_000).toInt()

    companion object {
        const val SLOTS = 5
        const val MAX_LEVEL = 100

        fun dbToGain(db: Double): Double = 10.0.pow(db / 20.0)
    }
}

/** Room stand-ins of the probe; not the product rooms. */
enum class RoomId { PORCH_STANDIN, CAFE_STANDIN }
