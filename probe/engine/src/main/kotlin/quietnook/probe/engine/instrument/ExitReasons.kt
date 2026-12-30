package quietnook.probe.engine.instrument

import android.app.ActivityManager
import android.content.Context
import android.os.Build

/**
 * The previous process exit of this app, on API 30+: reason, status and importance only, no
 * timestamp and no description. Below API 30 nothing is recorded.
 */
object ExitReasons {
    /** Writes `reason`, `status`, `importance` to [out] and returns true when a previous exit is known. */
    fun previous(context: Context, out: LongArray): Boolean {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.R) return false
        val am = context.getSystemService(ActivityManager::class.java) ?: return false
        val info = runCatching { am.getHistoricalProcessExitReasons(context.packageName, 0, 1).firstOrNull() }.getOrNull() ?: return false
        out[0] = info.reason.toLong()
        out[1] = info.status.toLong()
        out[2] = info.importance.toLong()
        return true
    }
}
