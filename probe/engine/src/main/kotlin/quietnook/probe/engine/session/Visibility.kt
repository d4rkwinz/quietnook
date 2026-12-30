package quietnook.probe.engine.session

/**
 * Counts the shell's started Activities, which the shell reports in `onStart` and `onStop`.
 * Play is allowed only while at least one is visible. Main thread only.
 */
class Visibility {
    private var started = 0

    val anyVisible: Boolean get() = started > 0

    fun activityStarted() {
        started++
    }

    fun activityStopped() {
        if (started > 0) started--
    }
}
