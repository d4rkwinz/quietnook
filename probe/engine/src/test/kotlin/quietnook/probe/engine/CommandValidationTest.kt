// CommandValidationTest: invalid commands are refused and logged before they reach the ring.
// Engineering evidence only: JVM results on a desktop machine. They do not count for QN-01,
// QN-02 or any M0 threshold; those need a physical phone.
package quietnook.probe.engine

import quietnook.probe.engine.command.CommandQueue
import quietnook.probe.engine.command.CommandRefusal
import quietnook.probe.engine.command.CommandSender
import quietnook.probe.engine.command.Op
import quietnook.probe.engine.command.SendResult
import kotlin.test.Test
import kotlin.test.assertEquals

class CommandValidationTest {
    @Test
    fun invalidLevelSlotOrRoomNeverReachesQueue() {
        val q = CommandQueue()
        val refused = mutableListOf<Pair<Long, CommandRefusal>>()
        val sender = CommandSender(q, clock = { 42L }) { op, reason -> refused += op to reason }

        assertEquals(SendResult.INVALID, sender.level(slot = 5, level = 10, intentId = 1))
        assertEquals(SendResult.INVALID, sender.level(slot = -1, level = 10, intentId = 2))
        assertEquals(SendResult.INVALID, sender.level(slot = 0, level = 101, intentId = 3))
        assertEquals(SendResult.INVALID, sender.level(slot = 0, level = -1, intentId = 4))
        assertEquals(SendResult.INVALID, sender.room(room = 2, intentId = 5))
        assertEquals(SendResult.INVALID, sender.room(room = -1, intentId = 6))
        assertEquals(0, q.size, "nothing invalid was offered to the ring")
        assertEquals(List(4) { Op.LEVEL to CommandRefusal.INVALID } + List(2) { Op.ROOM to CommandRefusal.INVALID }, refused)

        assertEquals(SendResult.SENT, sender.level(slot = 4, level = 100, intentId = 7))
        assertEquals(SendResult.SENT, sender.level(slot = 0, level = 0, intentId = 8))
        assertEquals(SendResult.SENT, sender.room(room = 1, intentId = 9))
        assertEquals(SendResult.SENT, sender.mute(muted = true, intentId = 10))
        assertEquals(SendResult.SENT, sender.preset(intentId = 11))
        assertEquals(5, q.size)
        assertEquals(6, refused.size, "valid commands are not refused")
    }
}
