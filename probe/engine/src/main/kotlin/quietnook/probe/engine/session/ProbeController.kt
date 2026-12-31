package quietnook.probe.engine.session

import android.app.KeyguardManager
import android.app.Service
import android.content.BroadcastReceiver
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.PowerManager
import android.os.Process
import android.os.SystemClock
import androidx.media3.session.MediaController
import androidx.media3.session.SessionToken
import com.google.common.util.concurrent.ListenableFuture
import quietnook.probe.core.mix.Mixer
import quietnook.probe.engine.ProbeAudioConfig
import quietnook.probe.engine.command.CommandRefusal
import quietnook.probe.engine.command.Op
import quietnook.probe.engine.export.DeviceHeader
import quietnook.probe.engine.export.RunId
import quietnook.probe.engine.instrument.AndroidProbes
import quietnook.probe.engine.instrument.EventKind
import quietnook.probe.engine.instrument.ExitReasons
import quietnook.probe.engine.instrument.LoggerThread
import quietnook.probe.engine.instrument.MainEventQueue
import quietnook.probe.engine.instrument.ServiceState
import quietnook.probe.engine.instrument.registerNotExported
import quietnook.probe.engine.render.AudioTrackSink
import quietnook.probe.engine.render.CoreMixTarget
import quietnook.probe.engine.render.LoopEnd
import quietnook.probe.engine.render.PlayResult
import quietnook.probe.engine.render.RenderSession
import quietnook.probe.engine.render.RenderThread
import java.io.File

/**
 * The engine's main-thread facade, one per process. It starts the run (run ID, logger, run file)
 * the first time any component asks for it, and turns Play and Stop from the Activity, the
 * session and adb into render loops: Play is refused with `play_refused_background` when no
 * Activity is visible and with `not_ended` while a loop is stopping. Status values for the
 * provider are readable from any thread.
 */
class ProbeController private constructor(private val app: Context) {
    val runId: String = RunId.create()
    val runStartNs: Long = SystemClock.elapsedRealtimeNanos()
    private val monoStartNs: Long = System.nanoTime()
    val events = MainEventQueue()
    val visibility = Visibility()
    private val main = Handler(Looper.getMainLooper())

    @Volatile
    private var service: Service? = null

    @Volatile
    var state: String = "idle"
        private set

    @Volatile
    var commandsRefused = 0L
        private set

    @Volatile
    var lastEnd: LoopEnd? = null
        private set

    private var mediaController: ListenableFuture<MediaController>? = null
    private var lastServiceType = -2L
    private var receiversRegistered = false

    val session: RenderSession = RenderSession(
        newTarget = { CoreMixTarget(Mixer(ProbeAudioConfig.profile)) },
        newSink = { AudioTrackSink(onRoute = ::routeChanged, routeHandler = main) },
        post = { main.post(it) },
        wallClock = RenderThread.wallClock,
        cpuClock = RenderThread.cpuClock,
        onEnded = ::loopEnded,
        onLoopStarting = { logger.register(it) },
        startThread = RenderThread::start,
    )

    val player: ProbePlayer = ProbePlayer(
        title = app.applicationInfo.loadLabel(app.packageManager).toString(),
        onPlay = { play(0) },
        onStop = { stop(0) },
    )

    private val probes: AndroidProbes = AndroidProbes(
        context = app,
        track = { (session.liveSink as? AudioTrackSink)?.track },
        service = { service },
        playing = { session.isPlaying },
        monoStartNs = monoStartNs,
    )

    val logger: LoggerThread = LoggerThread(
        file = File(File(app.filesDir, RUN_DIR), "$runId.jsonl"),
        runId = runId,
        runStartNs = runStartNs,
        engine = ENGINE,
        source = sourceRevision(),
        device = DeviceHeader.from(deviceFields()),
        events = events,
        samples = probes,
        clock = { SystemClock.elapsedRealtimeNanos() },
    )

    private val screenAndPower = object : BroadcastReceiver() {
        override fun onReceive(context: Context, intent: Intent) {
            when (intent.action) {
                Intent.ACTION_SCREEN_ON, Intent.ACTION_SCREEN_OFF, Intent.ACTION_USER_PRESENT -> recordScreen()
                Intent.ACTION_POWER_CONNECTED -> events.offer(EventKind.POWER, now(), 1)
                Intent.ACTION_POWER_DISCONNECTED -> events.offer(EventKind.POWER, now(), 0)
            }
            logger.flush(0)
        }
    }

    private val serviceCheck = object : Runnable {
        override fun run() {
            recordServiceType()
            if (service != null) main.postDelayed(this, 1_000)
        }
    }

    private fun start() {
        events.offer(EventKind.RUN_START, runStartNs)
        val exit = LongArray(3)
        if (ExitReasons.previous(app, exit)) events.offer(EventKind.PREV_EXIT, now(), exit[0], exit[1], exit[2])
        logger.start()
    }

    /**
     * The shell's Activity became visible: counted for Play, and a `MediaController` connects to
     * the session service, as a media app's screen does.
     */
    fun activityStarted() {
        visibility.activityStarted()
        if (mediaController == null) {
            // The application context: this process-wide object must not hold an Activity.
            val token = SessionToken(app, ComponentName(app, ProbeSessionService::class.java))
            mediaController = MediaController.Builder(app, token).buildAsync()
        }
    }

    fun activityStopped() {
        visibility.activityStopped()
        if (!visibility.anyVisible) {
            mediaController?.let { MediaController.releaseFuture(it) }
            mediaController = null
        }
    }

    /** Play, on the main thread. Returns true when a loop plays afterwards. */
    fun play(intentId: Long): Boolean {
        val t = now()
        if (!visibility.anyVisible) return refuseBackground(t)
        if (session.isStopping) {
            refused(Op.PLAY, CommandRefusal.NOT_ENDED)
            return false
        }
        if (!session.isPlaying) {
            // The service first, then the loop: if the system refuses the start, nothing plays.
            // Allowed while an Activity is visible; Media3 then moves the service to the foreground.
            try {
                app.startService(Intent(app, ProbeSessionService::class.java))
            } catch (e: IllegalStateException) {
                return refuseBackground(t)
            }
        }
        return when (session.play(intentId)) {
            PlayResult.STARTED -> {
                events.offer(EventKind.PLAY, t, intentId)
                state = "playing"
                lastEnd = null
                player.setPlaying(true)
                logger.flush(0)
                true
            }
            PlayResult.ALREADY_PLAYING -> true
            PlayResult.NOT_ENDED -> {
                refused(Op.PLAY, CommandRefusal.NOT_ENDED)
                false
            }
        }
    }

    private fun refuseBackground(t: Long): Boolean {
        events.offer(EventKind.PLAY_REFUSED_BACKGROUND, t)
        player.setPlaying(false)
        logger.flush(0)
        return false
    }

    /** Stop, on the main thread; never waits for the render thread. */
    fun stop(intentId: Long) {
        if (!session.isPlaying) {
            player.setPlaying(false)
            return
        }
        session.stop()
        events.offer(EventKind.STOP, now(), intentId)
        state = "stopping"
        player.setPlaying(false)
        logger.flush(0)
    }

    fun refused(op: Long, reason: CommandRefusal) {
        commandsRefused++
        events.offer(EventKind.COMMAND_REFUSED, now(), op, reason.ordinal.toLong())
    }

    fun serviceCreated(svc: Service) {
        service = svc
        events.offer(EventKind.SERVICE, now(), SERVICE_CREATED, 0)
        lastServiceType = -2L
        if (!receiversRegistered) {
            val filter = IntentFilter().apply {
                addAction(Intent.ACTION_SCREEN_ON)
                addAction(Intent.ACTION_SCREEN_OFF)
                addAction(Intent.ACTION_USER_PRESENT)
                addAction(Intent.ACTION_POWER_CONNECTED)
                addAction(Intent.ACTION_POWER_DISCONNECTED)
            }
            registerNotExported(app, screenAndPower, filter)
            receiversRegistered = true
        }
        recordScreen()
        main.post(serviceCheck)
    }

    fun serviceDestroyed(svc: Service) {
        if (service !== svc) return
        // Without the service the loop would play with no foreground service, which Android may
        // silence or kill without a trace; stop it and record the stop.
        if (session.isPlaying) stop(0)
        main.removeCallbacks(serviceCheck)
        service = null
        events.offer(EventKind.SERVICE, now(), SERVICE_DESTROYED, 0)
        if (receiversRegistered) {
            app.unregisterReceiver(screenAndPower)
            receiversRegistered = false
        }
        logger.flush(0)
    }

    private fun loopEnded(end: LoopEnd) {
        lastEnd = end
        state = "stopped"
        player.setPlaying(false)
        logger.loopEnded()
        logger.flush(0)
    }

    private fun routeChanged(type: Int) {
        events.offer(EventKind.ROUTE, now(), type.toLong())
    }

    private fun recordScreen() {
        val power = app.getSystemService(PowerManager::class.java)
        val keyguard = app.getSystemService(KeyguardManager::class.java)
        val on = if (power?.isInteractive == true) 1L else 0L
        val locked = if (keyguard?.isKeyguardLocked == true) 1L else 0L
        events.offer(EventKind.SCREEN, now(), on, locked)
    }

    /** Records `service` foreground or background when the foreground type changes (API 29+). */
    private fun recordServiceType() {
        // Below API 29 the type cannot be read; `state_sample` still holds `foreground`.
        if (service == null || Build.VERSION.SDK_INT < Build.VERSION_CODES.Q) return
        val type = fgsType()
        if (type == lastServiceType) return
        lastServiceType = type
        events.offer(EventKind.SERVICE, now(), if (type > 0) SERVICE_FOREGROUND else SERVICE_BACKGROUND, type)
    }

    /** The foreground type on API 29+, 0 when no service or not in the foreground, -1 below API 29. */
    fun fgsType(): Long = ServiceState.type(app, service)

    /** The provider's status row. */
    fun status(): Map<String, Any> = linkedMapOf(
        "state" to state,
        "run_id" to runId,
        "pid" to Process.myPid().toLong(),
        "elapsed_ns" to SystemClock.elapsedRealtimeNanos(),
        "run_elapsed_ns" to SystemClock.elapsedRealtimeNanos() - runStartNs,
        "frames_rendered" to session.framesWritten,
        "underruns" to ((session.liveSink as? AudioTrackSink)?.let { runCatching { it.track.underrunCount.toLong() }.getOrNull() } ?: -1L),
        "short_writes" to session.shortWrites,
        "fgs_type" to fgsType(),
        "events_dropped" to logger.renderDropped + events.dropped,
        "commands_refused" to commandsRefused,
    )

    fun runFile(id: String): File = File(File(app.filesDir, RUN_DIR), "$id.jsonl")

    private fun now(): Long = SystemClock.elapsedRealtimeNanos()

    private fun sourceRevision(): String = runCatching {
        app.packageManager.getPackageInfo(app.packageName, 0).versionName
    }.getOrNull() ?: "unknown"

    private fun deviceFields(): Map<String, String> = mapOf(
        "manufacturer" to Build.MANUFACTURER,
        "model" to Build.MODEL,
        "release" to Build.VERSION.RELEASE,
        "sdk" to Build.VERSION.SDK_INT.toString(),
        "build_id" to Build.ID,
        "security_patch" to Build.VERSION.SECURITY_PATCH,
    )

    companion object {
        const val ACTION_PLAY = "quietnook.probe.action.PLAY"
        const val ACTION_STOP = "quietnook.probe.action.STOP"
        const val EXTRA_INTENT_ID = "intent_id"
        private const val RUN_DIR = "probe-runs"
        private const val ENGINE = "quietnook-probe-engine/1"
        private const val SERVICE_CREATED = 0L
        private const val SERVICE_FOREGROUND = 1L
        private const val SERVICE_BACKGROUND = 2L
        private const val SERVICE_DESTROYED = 3L

        @Volatile
        private var instance: ProbeController? = null

        /** The process's controller; the first call, on the main thread, starts the run. */
        fun get(context: Context): ProbeController = instance ?: synchronized(this) {
            instance ?: ProbeController(context.applicationContext).also {
                instance = it
                it.start()
            }
        }
    }
}
