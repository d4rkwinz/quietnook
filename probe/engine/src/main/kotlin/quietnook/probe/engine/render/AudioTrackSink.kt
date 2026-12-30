package quietnook.probe.engine.render

import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioRouting
import android.media.AudioTrack
import android.os.Handler
import quietnook.probe.engine.ProbeAudioConfig

/**
 * The streaming `AudioTrack` of one loop: 48 000 Hz mono float, `USAGE_MEDIA` and
 * `CONTENT_TYPE_MUSIC`, a buffer of `max(getMinBufferSize, 38 400)` bytes, written with
 * `WRITE_BLOCKING`. It is created, written and released on the render thread; only [pause]
 * comes from the main thread. A negative minimum buffer size refuses to start.
 *
 * [onRoute] receives the routed device type (`AudioDeviceInfo.getType()` only, -1 when none) on
 * [routeHandler]'s thread at each routing change.
 */
class AudioTrackSink(onRoute: (Int) -> Unit, routeHandler: Handler) : AudioSink {
    val track: AudioTrack
    @Volatile
    private var routeReported = false

    private val routing = AudioRouting.OnRoutingChangedListener { router ->
        routeReported = true
        onRoute(router.routedDevice?.type ?: -1)
    }

    init {
        val min = AudioTrack.getMinBufferSize(ProbeAudioConfig.SAMPLE_RATE, AudioFormat.CHANNEL_OUT_MONO, AudioFormat.ENCODING_PCM_FLOAT)
        val bytes = ProbeAudioConfig.bufferBytes(min)
        track = AudioTrack.Builder()
            .setAudioAttributes(
                AudioAttributes.Builder()
                    .setUsage(AudioAttributes.USAGE_MEDIA)
                    .setContentType(AudioAttributes.CONTENT_TYPE_MUSIC)
                    .build(),
            )
            .setAudioFormat(
                AudioFormat.Builder()
                    .setSampleRate(ProbeAudioConfig.SAMPLE_RATE)
                    .setChannelMask(AudioFormat.CHANNEL_OUT_MONO)
                    .setEncoding(AudioFormat.ENCODING_PCM_FLOAT)
                    .build(),
            )
            .setTransferMode(AudioTrack.MODE_STREAM)
            .setBufferSizeInBytes(bytes)
            .build()
        if (track.state != AudioTrack.STATE_INITIALIZED) {
            track.release()
            throw IllegalStateException("the audio track did not initialize")
        }
        try {
            track.addOnRoutingChangedListener(routing, routeHandler)
            track.play()
        } catch (e: RuntimeException) {
            track.removeOnRoutingChangedListener(routing)
            track.release()
            throw e
        }
        // The first route is recorded even if no routing change is reported at start: a read on a
        // track released in between gives -1.
        routeHandler.postDelayed({
            if (!routeReported) {
                routeReported = true
                onRoute(runCatching { track.routedDevice?.type ?: -1 }.getOrDefault(-1))
            }
        }, FIRST_ROUTE_DELAY_MS)
    }

    override fun write(buf: FloatArray, off: Int, frames: Int): Int = track.write(buf, off, frames, AudioTrack.WRITE_BLOCKING)

    override fun pause() {
        // The render thread may release the track at the same moment; a released track throws.
        try {
            track.pause()
        } catch (e: IllegalStateException) {
            // Nothing to return: the loop is ending anyway.
        }
    }

    override fun release() {
        track.removeOnRoutingChangedListener(routing)
        try {
            track.stop()
        } catch (e: IllegalStateException) {
            // Already stopped or paused and flushed.
        }
        track.release()
    }

    override val bufferFrames: Int get() = track.bufferSizeInFrames
    override val sampleRate: Int get() = track.sampleRate

    private companion object {
        const val FIRST_ROUTE_DELAY_MS = 1_000L
    }
}
