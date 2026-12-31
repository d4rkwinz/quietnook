package quietnook.probe.engine.instrument

import android.app.ActivityManager
import android.app.Service
import android.content.Context
import android.os.Build

/**
 * The session service's foreground state, read the same way by the logger, the status row and the
 * `service` records. `getForegroundServiceType` alone is not enough after `stopForeground`, so a
 * type counts only while `getRunningServices` (which still returns the caller's own services)
 * reports the service in the foreground.
 */
object ServiceState {
    /** 1 when [svc] runs in the foreground, 0 when not or when there is no service, -1 when unknown. */
    @Suppress("DEPRECATION")
    fun foreground(context: Context, svc: Service?): Long {
        if (svc == null) return 0L
        return runCatching {
            val am = context.getSystemService(ActivityManager::class.java)
            val name = svc.javaClass.name
            val mine = am.getRunningServices(Int.MAX_VALUE).firstOrNull { it.service.className == name }
            if (mine?.foreground == true) 1L else 0L
        }.getOrDefault(-1L)
    }

    /** The foreground service type on API 29+, 0 when not in the foreground, -1 below API 29 or unknown. */
    fun type(context: Context, svc: Service?): Long {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.Q) return -1L
        return when (foreground(context, svc)) {
            0L -> 0L
            1L -> runCatching { svc!!.foregroundServiceType.toLong() }.getOrDefault(-1L)
            else -> -1L
        }
    }
}
