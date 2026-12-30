package quietnook.probe.core.mix

import quietnook.probe.core.ProbeProfile
import quietnook.probe.core.RoomId

/**
 * Five slots playing one room stand-in. [render] writes the slot sum without any fade;
 * the mixer applies the bus envelope. All buffers are made at construction.
 */
internal class Bus(private val profile: ProbeProfile) {
    private val porch = RoomSet(profile, RoomId.PORCH_STANDIN)
    private val cafe = RoomSet(profile, RoomId.CAFE_STANDIN)
    private val slots: Array<Slot> = Array(ProbeProfile.SLOTS) { Slot(profile, it) }

    var room: RoomId = RoomId.PORCH_STANDIN
        private set

    fun slot(index: Int): Slot = slots[index]

    /** Starts [room] at [levels] (one per slot), resetting every generator, seeded noise included. */
    fun start(room: RoomId, levels: IntArray) {
        require(levels.size == ProbeProfile.SLOTS) { "one level per slot" }
        val set = if (room == RoomId.PORCH_STANDIN) porch else cafe
        for (i in 0 until ProbeProfile.SLOTS) slots[i].start(set.tone(i), levels[i])
        this.room = room
    }

    fun setLevel(slot: Int, level: Int) = slots[slot].setLevel(level)

    /** Writes [frames] samples of the slot sum into [out] from [offset]. */
    fun render(out: FloatArray, offset: Int, frames: Int) {
        var done = 0
        while (done < frames) {
            val n = minOf(profile.blockFrames, frames - done)
            val at = offset + done
            out.fill(0f, at, at + n)
            for (s in slots) s.renderAdd(out, at, n)
            done += n
        }
    }

    // Mixer state: whether the bus plays, whether it is retiring, and its envelope.
    internal var active = false
    internal var outgoing = false
    internal var cut = false
    internal var serial = 0L
    private var fadeFrom = 0.0
    private var fadeTo = 0.0
    private var fadeLen = 0
    private var fadeK = 0

    /** The envelope value of the next sample. */
    internal fun envelope(): Double =
        if (fadeK >= fadeLen) fadeTo else fadeFrom + (fadeTo - fadeFrom) * fadeK / fadeLen

    /** Returns the envelope value of this sample and advances by one. Ends exactly on the target. */
    internal fun nextEnvelope(): Double {
        val v = envelope()
        if (fadeK < fadeLen) fadeK++
        return v
    }

    /** Holds the envelope at [value]. */
    internal fun holdEnvelope(value: Double) {
        fadeFrom = value
        fadeTo = value
        fadeLen = 0
        fadeK = 0
    }

    /** Ramps the envelope linearly from its current value to [target] over [frames] samples. */
    internal fun fadeEnvelope(target: Double, frames: Int) {
        fadeFrom = envelope()
        fadeTo = target
        fadeLen = frames
        fadeK = 0
    }

    internal val fadeDone: Boolean get() = fadeK >= fadeLen

    /** Samples left until the envelope reaches its target. */
    internal val fadeRemaining: Int get() = maxOf(0, fadeLen - fadeK)
}
