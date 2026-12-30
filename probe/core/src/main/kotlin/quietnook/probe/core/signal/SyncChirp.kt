package quietnook.probe.core.signal

import quietnook.probe.core.ProbeProfile

/**
 * The sync chirp: a linear sweep from chirpStartHz to chirpEndHz over chirpFrames, at
 * chirpDbfs. [sample] gives sample k of the chirp, for k in 0 until chirpFrames.
 */
class SyncChirp(profile: ProbeProfile) {
    private val sampleRate = profile.sampleRate.toDouble()
    private val startHz = profile.chirpStartHz
    private val rate = (profile.chirpEndHz - profile.chirpStartHz) / (profile.chirpFrames / sampleRate)
    private val gain = profile.chirpGain
    val frames: Int = profile.chirpFrames

    init {
        require(profile.chirpEndHz < sampleRate / 2.0) { "the chirp must stay below Nyquist" }
        require(gain <= 1.0) { "the chirp must stay within full scale" }
    }

    fun sample(k: Int): Float {
        val t = k.toDouble() / sampleRate
        val cycles = startHz * t + 0.5 * rate * t * t
        return (gain * StrictMath.sin(2.0 * Math.PI * cycles)).toFloat()
    }
}

/**
 * Chirps scheduled at absolute frames and added into a rendered signal. A chirp in the
 * past, or one that overlaps a chirp already scheduled, is refused with
 * IllegalArgumentException. At most [capacity] chirps (eight by default) wait at once,
 * scheduled and not yet finished; one more is refused with IllegalStateException.
 * Nothing is allocated after construction.
 */
class ChirpTrack(profile: ProbeProfile, private val capacity: Int = 8) {
    private val chirp = SyncChirp(profile)
    private val starts = LongArray(capacity)
    private var count = 0

    /** The next frame [mixInto] adds into. */
    var frame: Long = 0L
        private set

    fun schedule(atFrame: Long) {
        require(atFrame >= frame) { "a chirp cannot start before frame $frame" }
        for (i in 0 until count) {
            val s = starts[i]
            require(atFrame >= s + chirp.frames || atFrame + chirp.frames <= s) { "a chirp overlaps the chirp at frame $s" }
        }
        check(count < capacity) { "at most $capacity chirps can be scheduled" }
        starts[count++] = atFrame
    }

    /** Adds the scheduled chirps into [frames] samples of [out] from [offset], then advances [frame]. */
    fun mixInto(out: FloatArray, offset: Int, frames: Int) {
        val end = frame + frames
        var i = 0
        while (i < count) {
            val s = starts[i]
            val from = maxOf(s, frame)
            val to = minOf(s + chirp.frames, end)
            for (f in from until to) {
                val idx = offset + (f - frame).toInt()
                out[idx] += chirp.sample((f - s).toInt())
            }
            if (s + chirp.frames <= end) {
                // Done: drop it by moving the last entry into its place.
                starts[i] = starts[count - 1]
                count--
            } else {
                i++
            }
        }
        frame = end
    }
}
