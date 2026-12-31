package quietnook.probe.engine.instrument

import android.annotation.SuppressLint
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.os.Build

/** Registers [receiver] for system broadcasts, not exported where the platform has the flag (API 33+). */
@SuppressLint("UnspecifiedRegisterReceiverFlag") // Below API 33 the flag does not exist.
fun registerNotExported(context: Context, receiver: BroadcastReceiver?, filter: IntentFilter): Intent? =
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
        context.registerReceiver(receiver, filter, Context.RECEIVER_NOT_EXPORTED)
    } else {
        context.registerReceiver(receiver, filter)
    }
