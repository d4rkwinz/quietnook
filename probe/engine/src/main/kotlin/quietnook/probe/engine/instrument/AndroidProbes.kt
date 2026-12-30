package quietnook.probe.engine.instrument

import android.app.ActivityManager
import android.app.KeyguardManager
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.media.AudioManager
import android.media.AudioTimestamp
import android.media.AudioTrack
import android.os.BatteryManager
import android.os.Build
import android.os.Debug
import androidx.core.content.ContextCompat

/**
 * The Android readings behind [SampleSource], read on the logger thread. The live track comes
 * from [track], a volatile reference the render thread clears before it releases the track; a
 * read on a track released in between fails and is recorded with `ok` 0. Only the routed device
 * type is read, never its name or address.
 *
 * @param service the session service while it exists, for its foreground state and type.
 * @param playing whether a loop is playing.
 * @param monoStartNs `System.nanoTime()` at run start, subtracted from `AudioTimestamp.nanoTime`.
 */
class AndroidProbes(
    private val context: Context,
    private val track: () -> AudioTrack?,
    private val service: () -> Service?,
    private val playing: () -> Boolean,
    private val monoStartNs: Long,
) : SampleSource {
    private val activityManager = context.getSystemService(ActivityManager::class.java)
    private val keyguard = context.getSystemService(KeyguardManager::class.java)
    private val audio = context.getSystemService(AudioManager::class.java)
    private val battery = context.getSystemService(BatteryManager::class.java)
    private val stamp = AudioTimestamp()

    override fun underrunCount(): Long = track()?.underrunCount?.toLong() ?: -1L

    override fun timestamp(out: LongArray): Boolean {
        val t = track() ?: return false
        if (!t.getTimestamp(stamp)) return false
        out[0] = stamp.framePosition
        out[1] = stamp.nanoTime - monoStartNs
        return true
    }

    override fun state(out: LongArray) {
        val svc = service()
        out[0] = foreground(svc)
        out[1] = fgsType(svc)
        out[2] = runCatching { if (keyguard.isKeyguardLocked) 1L else 0L }.getOrDefault(-1L)
        out[3] = runCatching { audio.getStreamVolume(AudioManager.STREAM_MUSIC).toLong() }.getOrDefault(-1L)
        out[4] = runCatching { track()?.routedDevice?.type?.toLong() ?: -1L }.getOrDefault(-1L)
        out[5] = if (playing()) 1L else 0L
    }

    override fun device(out: LongArray) {
        val sticky = runCatching {
            ContextCompat.registerReceiver(context, null, IntentFilter(Intent.ACTION_BATTERY_CHANGED), ContextCompat.RECEIVER_NOT_EXPORTED)
        }.getOrNull()
        if (sticky != null) {
            val level = sticky.getIntExtra(BatteryManager.EXTRA_LEVEL, -1)
            val scale = sticky.getIntExtra(BatteryManager.EXTRA_SCALE, -1)
            out[0] = if (level >= 0 && scale > 0) level * 100L / scale else -1L
            out[2] = sticky.getIntExtra(BatteryManager.EXTRA_TEMPERATURE, -1).toLong()
            out[3] = sticky.getIntExtra(BatteryManager.EXTRA_PLUGGED, -1).toLong()
        }
        out[1] = runCatching { battery.getLongProperty(BatteryManager.BATTERY_PROPERTY_CHARGE_COUNTER) }.getOrDefault(-1L)
        out[4] = runCatching { Debug.getPss() }.getOrDefault(-1L)
        out[5] = runtimeStat("art.gc.gc-count")
        out[6] = runtimeStat("art.gc.bytes-allocated")
    }

    /** 1 when the session service runs in the foreground, 0 when not, -1 when unknown. */
    @Suppress("DEPRECATION") // getRunningServices still returns the caller's own services.
    private fun foreground(svc: Service?): Long {
        if (svc == null) return 0L
        return runCatching {
            val name = svc.javaClass.name
            val mine = activityManager.getRunningServices(Int.MAX_VALUE).firstOrNull { it.service.className == name }
            if (mine?.foreground == true) 1L else 0L
        }.getOrDefault(-1L)
    }

    /** The foreground service type on API 29+, 0 when not in the foreground, -1 below API 29. */
    private fun fgsType(svc: Service?): Long {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.Q) return -1L
        if (svc == null) return 0L
        return runCatching { svc.foregroundServiceType.toLong() }.getOrDefault(-1L)
    }

    private fun runtimeStat(name: String): Long = runCatching { Debug.getRuntimeStat(name)?.toLong() ?: -1L }.getOrDefault(-1L)
}
