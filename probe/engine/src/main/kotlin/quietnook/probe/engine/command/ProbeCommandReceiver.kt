package quietnook.probe.engine.command

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import quietnook.probe.engine.session.ProbeController

/**
 * adb Play and Stop: actions `quietnook.probe.action.PLAY` and `quietnook.probe.action.STOP`
 * with an optional long extra `intent_id`. Exported, protected by `android.permission.DUMP`, no
 * intent filter; adb names the component. Play follows the same rules as the Activity's button.
 */
class ProbeCommandReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        val controller = ProbeController.get(context)
        val intentId = intent.getLongExtra(ProbeController.EXTRA_INTENT_ID, 0L)
        when (intent.action) {
            ProbeController.ACTION_PLAY -> controller.play(intentId)
            ProbeController.ACTION_STOP -> controller.stop(intentId)
        }
    }
}
