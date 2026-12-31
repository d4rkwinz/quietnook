package quietnook.probe.engine.session

import android.os.Looper
import androidx.annotation.OptIn
import androidx.media3.common.MediaItem
import androidx.media3.common.MediaMetadata
import androidx.media3.common.Player
import androidx.media3.common.SimpleBasePlayer
import androidx.media3.common.SimpleBasePlayer.MediaItemData
import androidx.media3.common.SimpleBasePlayer.State
import androidx.media3.common.util.UnstableApi
import com.google.common.util.concurrent.Futures
import com.google.common.util.concurrent.ListenableFuture

/**
 * The player Media3 sees. It holds one `MediaItem` (media ID `probe`) and reports `STATE_READY`
 * with `playWhenReady` true while a loop plays, and `STATE_IDLE` with `playWhenReady` false
 * after Stop: Media3 1.11.2 enters the foreground only for a non-empty timeline that is ready
 * or buffering with `playWhenReady` true. Play and Stop from a controller go to [onPlay] and
 * [onStop], which decide; the state follows [setPlaying]. Main thread only.
 */
@OptIn(markerClass = [UnstableApi::class])
class ProbePlayer(
    title: String,
    private val onPlay: () -> Unit,
    private val onStop: () -> Unit,
) : SimpleBasePlayer(Looper.getMainLooper()) {
    private var playing = false

    private val item = MediaItemData.Builder(MEDIA_ID)
        .setMediaItem(
            MediaItem.Builder()
                .setMediaId(MEDIA_ID)
                .setMediaMetadata(MediaMetadata.Builder().setTitle(title).build())
                .build(),
        )
        .build()

    private val commands = Player.Commands.Builder()
        .addAll(
            Player.COMMAND_PLAY_PAUSE,
            Player.COMMAND_STOP,
            Player.COMMAND_GET_CURRENT_MEDIA_ITEM,
            Player.COMMAND_GET_TIMELINE,
            Player.COMMAND_GET_METADATA,
        )
        .build()

    fun setPlaying(value: Boolean) {
        if (playing == value) return
        playing = value
        invalidateState()
    }

    override fun getState(): State = State.Builder()
        .setAvailableCommands(commands)
        .setPlaylist(listOf(item))
        .setPlayWhenReady(playing, Player.PLAY_WHEN_READY_CHANGE_REASON_USER_REQUEST)
        .setPlaybackState(if (playing) Player.STATE_READY else Player.STATE_IDLE)
        .build()

    override fun handleSetPlayWhenReady(playWhenReady: Boolean): ListenableFuture<*> {
        if (playWhenReady) onPlay() else onStop()
        return Futures.immediateVoidFuture()
    }

    override fun handleStop(): ListenableFuture<*> {
        onStop()
        return Futures.immediateVoidFuture()
    }

    private companion object {
        const val MEDIA_ID = "probe"
    }
}
