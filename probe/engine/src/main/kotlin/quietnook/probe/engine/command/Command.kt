package quietnook.probe.engine.command

/** Opcodes of the command ring; the value is also the export code of `op`. */
object Op {
    const val LEVEL = 0L
    const val ROOM = 1L
    const val MUTE = 2L
    const val PRESET = 3L

    /** Not a ring opcode: the `op` of a refused Play in `command_refused`. */
    const val PLAY = 4L
}

/** Receives drained commands, field by field, so draining allocates nothing. */
fun interface CommandSink {
    fun accept(op: Long, a: Long, b: Long, intentId: Long, receivedNs: Long)
}

/** Why a command or a Play was refused; the ordinal is the export code of `reason`. */
enum class CommandRefusal { INVALID, QUEUE_FULL, NOT_VISIBLE, NOT_ENDED }

enum class SendResult { SENT, INVALID, QUEUE_FULL }
