package quietnook.probe.engine.export

import java.security.SecureRandom
import java.util.Random

/** A run ID: 32 lowercase hex characters, random per process lifetime. */
object RunId {
    private val pattern = Regex("[0-9a-f]{32}")

    fun create(random: Random = SecureRandom()): String {
        val bytes = ByteArray(16)
        random.nextBytes(bytes)
        val sb = StringBuilder(32)
        for (b in bytes) {
            val v = b.toInt() and 0xff
            sb.append(HEX[v ushr 4]).append(HEX[v and 0xf])
        }
        return sb.toString()
    }

    /** Exactly 32 lowercase hex characters; nothing else names a run file. */
    fun isValid(id: String): Boolean = pattern.matches(id)

    private const val HEX = "0123456789abcdef"
}
