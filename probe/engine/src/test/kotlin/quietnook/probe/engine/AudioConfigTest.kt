// AudioConfigTest: the declared audio values of the M0 probe engine match the change blueprint.
// Engineering evidence only: JVM results on a desktop machine. They do not count for QN-01,
// QN-02 or any M0 threshold; those need a physical phone.
package quietnook.probe.engine

import quietnook.probe.core.ProbeProfile
import quietnook.probe.core.RoomId
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertFalse
import kotlin.test.assertTrue

class AudioConfigTest {
    @Test
    fun declaredAudioValuesMatchBlueprint() {
        val c = ProbeAudioConfig
        assertEquals(48_000, c.SAMPLE_RATE)
        assertEquals(1, c.CHANNEL_COUNT)
        assertEquals(4, c.BYTES_PER_FRAME)
        assertEquals(480, c.BLOCK_FRAMES)
        assertEquals(ProbeProfile().blockFrames, c.BLOCK_FRAMES)
        assertEquals(ProbeProfile().sampleRate, c.SAMPLE_RATE)

        // max(getMinBufferSize, 9 600 frames x 4 bytes); a negative minimum refuses to start.
        assertEquals(38_400, c.MIN_BUFFER_BYTES)
        assertEquals(38_400, c.bufferBytes(3_840))
        assertEquals(76_800, c.bufferBytes(76_800))
        assertFailsWith<IllegalArgumentException> { c.bufferBytes(-2) }

        assertEquals(256, c.COMMAND_RING_RECORDS)
        assertEquals(5, c.COMMAND_RECORD_LONGS)
        assertEquals(4_096, c.RENDER_RING_RECORDS)
        assertEquals(10, c.RENDER_RECORD_LONGS)
        assertEquals(1_024, c.MAIN_QUEUE_CAPACITY)

        assertEquals(1_000_000_000L, c.UNDERRUN_INTERVAL_NS)
        assertEquals(1_000_000_000L, c.STATE_INTERVAL_NS)
        assertEquals(10_000_000_000L, c.TIMESTAMP_INTERVAL_NS)
        assertEquals(60_000_000_000L, c.DEVICE_INTERVAL_NS)
        assertEquals(48_000L, c.RENDER_STATS_FRAMES)

        // The trial preset: porch stand-in, bed on, levels [64, 38, 33, 12, 47], not muted.
        assertEquals(RoomId.PORCH_STANDIN, c.PRESET_ROOM)
        assertEquals(listOf(64, 38, 33, 12, 47), c.PRESET_LEVELS)
        assertFalse(c.PRESET_MUTED)
        assertTrue(c.profile.bedEnabled)
    }
}
