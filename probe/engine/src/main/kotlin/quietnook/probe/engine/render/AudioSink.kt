package quietnook.probe.engine.render

/** Where the render loop writes; the Android side is a streaming `AudioTrack`. */
interface AudioSink {
    /** Writes up to [frames] frames from [buf] at [off]; returns the frames written or a negative error. */
    fun write(buf: FloatArray, off: Int, frames: Int): Int

    /** Called from the main thread on Stop: returns a blocked write. */
    fun pause()

    /** Called once, from the render thread, when the loop ends. */
    fun release()

    /** The real buffer size in frames, logged in `track`; -1 when unknown. */
    val bufferFrames: Int get() = -1

    /** The real sample rate, logged in `track`; -1 when unknown. */
    val sampleRate: Int get() = -1
}
