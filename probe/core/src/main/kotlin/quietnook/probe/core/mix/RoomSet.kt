package quietnook.probe.core.mix

import quietnook.probe.core.ProbeProfile
import quietnook.probe.core.RoomId
import quietnook.probe.core.signal.Sine

/**
 * The five tone generators of one room stand-in, one per slot, made once. A bus holds
 * a set for each stand-in and picks one at its start frame, so a switch allocates nothing.
 */
internal class RoomSet(profile: ProbeProfile, val room: RoomId) {
    private val tones: Array<Sine> = Array(ProbeProfile.SLOTS) { Sine(profile.tonesOf(room)[it], profile.sampleRate) }

    /** The tone generator of [slot] in this room. */
    fun tone(slot: Int): Sine = tones[slot]
}
