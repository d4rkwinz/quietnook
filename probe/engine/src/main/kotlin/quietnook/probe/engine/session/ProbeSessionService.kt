package quietnook.probe.engine.session

import androidx.annotation.OptIn
import androidx.media3.common.util.UnstableApi
import androidx.media3.session.MediaSession
import androidx.media3.session.MediaSessionService

/**
 * The media session service, not exported. Media3 puts it in the foreground with type
 * `mediaPlayback` while [ProbePlayer] plays. The foreground service timeout is 0, so a stopped
 * player leaves the foreground at once instead of after the default 10 minutes. A stopped player
 * shows no notification: its Play action would start this service in the foreground while no
 * Activity is visible, where the engine refuses Play and `startForeground` is never called.
 */
@OptIn(markerClass = [UnstableApi::class])
class ProbeSessionService : MediaSessionService() {
    private var session: MediaSession? = null

    override fun onCreate() {
        super.onCreate()
        setForegroundServiceTimeoutMs(0)
        setShowNotificationForIdlePlayer(MediaSessionService.SHOW_NOTIFICATION_FOR_IDLE_PLAYER_NEVER)
        val controller = ProbeController.get(this)
        session = MediaSession.Builder(this, controller.player).setId(SESSION_ID).build()
        controller.serviceCreated(this)
    }

    override fun onGetSession(controllerInfo: MediaSession.ControllerInfo): MediaSession? = session

    override fun onDestroy() {
        ProbeController.get(this).serviceDestroyed(this)
        session?.release()
        session = null
        super.onDestroy()
    }

    private companion object {
        const val SESSION_ID = "quietnook-probe"
    }
}
