package quietnook.probe.core.signal

/**
 * A sound source generated in code. [render] overwrites [frames] samples of [out] from
 * [offset] with the next samples of the signal, each within [-1, 1]. It allocates nothing.
 * Generators use StrictMath, so the same calls give the same samples on every JVM.
 */
interface Generator {
    /** Returns to the first sample of the signal. */
    fun reset()

    fun render(out: FloatArray, offset: Int, frames: Int)
}
