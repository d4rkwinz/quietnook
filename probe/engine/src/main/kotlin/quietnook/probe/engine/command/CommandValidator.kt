package quietnook.probe.engine.command

import quietnook.probe.core.ProbeProfile

/** The ranges a command must meet before it reaches the ring. */
object CommandValidator {
    /** Rooms by command argument: 0 the porch stand-in, 1 the café stand-in. */
    const val ROOM_COUNT = 2

    fun validLevel(slot: Long, level: Long): Boolean =
        slot >= 0 && slot < ProbeProfile.SLOTS && level >= 0 && level <= ProbeProfile.MAX_LEVEL

    fun validRoom(room: Long): Boolean = room >= 0 && room < ROOM_COUNT

    fun validMute(muted: Long): Boolean = muted == 0L || muted == 1L
}

/**
 * Validates commands on the main thread and offers only valid ones to [queue]. An invalid slot,
 * level or room never reaches the ring; it is reported to [onRefused] with the opcode, as is a
 * full ring. [clock] gives the received time.
 */
class CommandSender(
    private val queue: CommandQueue,
    private val clock: () -> Long,
    private val onRefused: (op: Long, reason: CommandRefusal) -> Unit,
) {
    fun level(slot: Int, level: Int, intentId: Long): SendResult =
        if (CommandValidator.validLevel(slot.toLong(), level.toLong())) {
            send(Op.LEVEL, slot.toLong(), level.toLong(), intentId)
        } else {
            refuse(Op.LEVEL)
        }

    /** [room] is 0 for the porch stand-in and 1 for the café stand-in. */
    fun room(room: Int, intentId: Long): SendResult =
        if (CommandValidator.validRoom(room.toLong())) send(Op.ROOM, room.toLong(), 0, intentId) else refuse(Op.ROOM)

    fun mute(muted: Boolean, intentId: Long): SendResult = send(Op.MUTE, if (muted) 1 else 0, 0, intentId)

    /** The trial preset of `ProbeAudioConfig`. */
    fun preset(intentId: Long): SendResult = send(Op.PRESET, 0, 0, intentId)

    private fun send(op: Long, a: Long, b: Long, intentId: Long): SendResult {
        if (queue.offer(op, a, b, intentId, clock())) return SendResult.SENT
        onRefused(op, CommandRefusal.QUEUE_FULL)
        return SendResult.QUEUE_FULL
    }

    private fun refuse(op: Long): SendResult {
        onRefused(op, CommandRefusal.INVALID)
        return SendResult.INVALID
    }
}
