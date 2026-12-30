package quietnook.probe.app

import android.app.Activity
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.view.Gravity
import android.widget.Button
import android.widget.LinearLayout
import android.widget.TextView
import quietnook.probe.engine.render.LoopEnd
import quietnook.probe.engine.session.ProbeController

/**
 * The probe's one screen: Play, Stop and a status text refreshed once a second while visible.
 * Platform Views built in code, no layout file, no animation. It reports its visibility to the
 * engine, which allows Play only while an Activity is visible. Probe only; not the product UI.
 */
class ProbeActivity : Activity() {
    private lateinit var controller: ProbeController
    private lateinit var status: TextView
    private val handler = Handler(Looper.getMainLooper())
    private var nextIntentId = 1L

    private val refresh = object : Runnable {
        override fun run() {
            showStatus()
            handler.postDelayed(this, 1_000)
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        controller = ProbeController.get(this)
        val pad = (16 * resources.displayMetrics.density).toInt()
        val play = Button(this).apply {
            text = getString(R.string.action_play)
            setOnClickListener {
                controller.play(nextIntentId++)
                showStatus()
            }
        }
        val stop = Button(this).apply {
            text = getString(R.string.action_stop)
            setOnClickListener {
                controller.stop(nextIntentId++)
                showStatus()
            }
        }
        status = TextView(this).apply { setPadding(0, pad, 0, 0) }
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER_HORIZONTAL
            setPadding(pad, pad, pad, pad)
            addView(play)
            addView(stop)
            addView(status)
        }
        setContentView(root)
    }

    override fun onStart() {
        super.onStart()
        controller.activityStarted()
        handler.post(refresh)
    }

    override fun onStop() {
        handler.removeCallbacks(refresh)
        controller.activityStopped()
        super.onStop()
    }

    private fun showStatus() {
        val row = controller.status()
        val state = when (row["state"]) {
            "playing" -> getString(R.string.state_playing)
            "stopping" -> getString(R.string.state_stopping)
            "stopped" -> getString(if (controller.lastEnd == LoopEnd.WRITE_ERROR) R.string.state_write_error else R.string.state_stopped)
            else -> getString(R.string.state_idle)
        }
        // The underrun count is -1 while no track exists (before Play, after Stop): show "n/a".
        val underruns = row["underruns"] as Long
        val counts = getString(R.string.status_counts, row["frames_rendered"] as Long, if (underruns < 0) getString(R.string.status_na) else underruns.toString())
        val run = getString(R.string.status_run, controller.runId.take(8))
        status.text = state + "\n" + counts + "\n" + run
    }
}
