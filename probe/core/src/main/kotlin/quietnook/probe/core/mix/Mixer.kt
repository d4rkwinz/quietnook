package quietnook.probe.core.mix

import quietnook.probe.core.ProbeProfile
import quietnook.probe.core.RoomId
import quietnook.probe.core.signal.ChirpTrack

/**
 * The probe mixer: five slots per bus, a room switch with linear retirement, a pool of
 * buses plus a spare, the sync chirp and the master mute gate, in that order.
 *
 * All calls come from one thread. Nothing is allocated after construction.
 */
class Mixer(private val profile: ProbeProfile) {
    private val buses: Array<Bus> = Array(profile.totalBuses) { Bus(profile) }
    private val levels = IntArray(ProbeProfile.SLOTS)
    private val scratch = FloatArray(profile.blockFrames)
    private val chirps = ChirpTrack(profile)

    private var latestRoom = RoomId.PORCH_STANDIN
    private var pendingRoom: RoomId? = null
    private var serial = 0L

    private var muted = false
    private var muteGain = 1.0
    private var muteTarget = 1.0
    private var muteStep = 0.0
    private var muteRemaining = 0

    /** Every bus start, the first one included. */
    var busesStarted = 0
        private set

    /** Fades cut short because every pooled bus was fading. */
    var cutFades = 0
        private set

    var framesRendered = 0L
        private set

    val activeBusCount: Int
        get() {
            var n = 0
            for (b in buses) if (b.active) n++
            return n
        }

    init {
        // The porch stand-in plays at full envelope from frame 0.
        val first = startBus(RoomId.PORCH_STANDIN)
        first.holdEnvelope(1.0)
    }

    /** Sets [slot] (0 to 4) to [level] (0 to 100) on every playing bus, smoothed. */
    fun setLevel(slot: Int, level: Int) {
        require(slot in 0 until ProbeProfile.SLOTS) { "slot must be in 0..${ProbeProfile.SLOTS - 1}" }
        require(level in 0..ProbeProfile.MAX_LEVEL) { "level must be in 0..${ProbeProfile.MAX_LEVEL}" }
        levels[slot] = level
        for (b in buses) if (b.active) b.setLevel(slot, level)
    }

    /**
     * Switches to [room]. Selecting the room already chosen does nothing. With every pooled
     * bus fading, the oldest fade is cut and the room starts on the spare. When all buses
     * play, the room waits for the next free bus and replaces any earlier waiting request;
     * if no fade is being cut, the oldest one is cut now, so the wait is at most the cut.
     */
    fun switchRoom(room: RoomId) {
        if (room == (pendingRoom ?: latestRoom)) return
        if (room == latestRoom) {
            pendingRoom = null
            return
        }
        val active = activeBusCount
        if (active < profile.poolBuses) {
            startBus(room)
        } else if (active < profile.totalBuses && cutOldestFade()) {
            startBus(room)
        } else {
            pendingRoom = room
            if (!cutInProgress()) cutOldestFade()
        }
    }

    fun setMuted(mute: Boolean) {
        if (mute == muted) return
        muted = mute
        muteTarget = if (mute) 0.0 else 1.0
        muteStep = (muteTarget - muteGain) / profile.muteRampFrames
        muteRemaining = profile.muteRampFrames
    }

    /**
     * Schedules a sync chirp at the absolute frame [atFrame]; it passes through the mute gate.
     * At most eight chirps can wait at once (scheduled and not yet finished).
     *
     * @throws IllegalArgumentException if [atFrame] is before [framesRendered] or the chirp
     *   overlaps a chirp already scheduled.
     * @throws IllegalStateException if eight chirps are already waiting.
     */
    fun scheduleChirp(atFrame: Long) = chirps.schedule(atFrame)

    /** Renders [frames] samples into [out] from index 0. */
    fun render(out: FloatArray, frames: Int) {
        require(frames in 0..out.size) { "frames must fit the buffer" }
        var done = 0
        while (done < frames) {
            val n = minOf(scratch.size, frames - done)
            mixBuses(out, done, n)
            chirps.mixInto(out, done, n)
            gate(out, done, n)
            framesRendered += n
            retireFinished()
            done += n
        }
    }

    private fun mixBuses(out: FloatArray, offset: Int, n: Int) {
        var first = true
        for (b in buses) {
            if (!b.active) continue
            b.render(scratch, 0, n)
            if (first) {
                for (i in 0 until n) out[offset + i] = (b.nextEnvelope() * scratch[i]).toFloat()
                first = false
            } else {
                for (i in 0 until n) out[offset + i] += (b.nextEnvelope() * scratch[i]).toFloat()
            }
        }
        if (first) out.fill(0f, offset, offset + n)
    }

    /** The master mute gate: a linear ramp that ends exactly on 0.0 or 1.0; at 0.0 it writes 0f. */
    private fun gate(out: FloatArray, offset: Int, n: Int) {
        if (muteRemaining == 0 && muteGain == 1.0) return
        for (i in offset until offset + n) {
            if (muteRemaining > 0) {
                muteRemaining--
                muteGain = if (muteRemaining == 0) muteTarget else muteGain + muteStep
            }
            out[i] = if (muteGain == 0.0) 0f else (muteGain * out[i]).toFloat()
        }
    }

    private fun startBus(room: RoomId): Bus {
        var bus: Bus? = null
        for (b in buses) if (!b.active) { bus = b; break }
        checkNotNull(bus) { "no free bus" }
        // Every other bus that is not yet retiring fades from where it is to 0.
        for (b in buses) {
            if (b.active && !b.outgoing) {
                b.outgoing = true
                b.fadeEnvelope(0.0, profile.retirementFrames)
            }
        }
        bus.start(room, levels)
        bus.active = true
        bus.outgoing = false
        bus.cut = false
        bus.serial = ++serial
        bus.holdEnvelope(0.0)
        bus.fadeEnvelope(1.0, profile.retirementFrames)
        busesStarted++
        latestRoom = room
        return bus
    }

    /**
     * Cuts the oldest retiring fade to the mute-ramp time, or keeps its own end when that is
     * sooner. False when every retiring bus is already cut.
     */
    private fun cutOldestFade(): Boolean {
        var oldest: Bus? = null
        for (b in buses) {
            if (b.active && b.outgoing && !b.cut && (oldest == null || b.serial < oldest.serial)) oldest = b
        }
        if (oldest == null) return false
        oldest.cut = true
        oldest.fadeEnvelope(0.0, minOf(profile.muteRampFrames, oldest.fadeRemaining))
        cutFades++
        return true
    }

    private fun cutInProgress(): Boolean {
        for (b in buses) if (b.active && b.cut) return true
        return false
    }

    private fun retireFinished() {
        for (b in buses) {
            if (b.active && b.outgoing && b.fadeDone) {
                b.active = false
                b.outgoing = false
                b.cut = false
            }
        }
        val pending = pendingRoom
        if (pending != null && activeBusCount < profile.totalBuses) {
            pendingRoom = null
            startBus(pending)
        }
    }
}
