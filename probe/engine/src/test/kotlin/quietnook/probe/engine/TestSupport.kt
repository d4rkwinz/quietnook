// Shared helpers for the M0 probe engine tests: allocation counting and the test JVM flags.
// Engineering evidence only: JVM results on a desktop machine. They do not count for QN-01,
// QN-02 or any M0 threshold; those need a physical phone.
package quietnook.probe.engine

import java.lang.management.ManagementFactory
import kotlin.test.assertTrue

internal object Alloc {
    private val bean = ManagementFactory.getThreadMXBean() as com.sun.management.ThreadMXBean

    /** Bytes allocated so far by the calling thread. */
    fun current(): Long = bean.currentThreadAllocatedBytes

    /** What reading the counter twice costs on the calling thread, the smallest of several reads. */
    fun readCost(): Long {
        var best = Long.MAX_VALUE
        repeat(8) {
            val a = current()
            val b = current()
            best = minOf(best, b - a)
        }
        return best
    }

    /** Escape analysis off and C1 only, as in the core, so every allocation the code makes is counted. */
    fun assertTestJvmFlags() {
        val args = ManagementFactory.getRuntimeMXBean().inputArguments
        assertTrue("-XX:-DoEscapeAnalysis" in args, "the test JVM must run without escape analysis: $args")
        assertTrue("-XX:TieredStopAtLevel=1" in args, "the test JVM must run with C1 only: $args")
    }
}

/** Spins for about [nanos] without sleeping. */
internal fun busyWait(nanos: Long) {
    val end = System.nanoTime() + nanos
    while (System.nanoTime() < end) Thread.onSpinWait()
}

/** Runs [body] on a new thread named [name] and returns what it threw, if anything. */
internal fun onThread(name: String, body: () -> Unit): Throwable? {
    var thrown: Throwable? = null
    val t = Thread({
        try {
            body()
        } catch (e: Throwable) {
            thrown = e
        }
    }, name)
    t.start()
    t.join(10_000)
    return thrown
}
