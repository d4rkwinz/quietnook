package quietnook.probe.engine.export

import android.content.ContentProvider
import android.content.ContentValues
import android.database.Cursor
import android.database.MatrixCursor
import android.net.Uri
import android.os.ParcelFileDescriptor
import quietnook.probe.engine.session.ProbeController
import java.io.FileNotFoundException

/**
 * Status and export over `adb shell content`, also while the service is stopped. Exported,
 * protected by `android.permission.DUMP`. `status` is one row (blueprint, "Status row");
 * `run/<run id>` serves a run file read-only, only for an ID of exactly 32 lowercase hex
 * characters that names an existing file, after a logger flush for the current run. Insert,
 * update and delete are not supported. Creating the provider starts the run at the latest.
 */
class ProbeExportProvider : ContentProvider() {
    private val controller: ProbeController
        get() = ProbeController.get(requireNotNull(context))

    override fun onCreate(): Boolean {
        ProbeController.get(requireNotNull(context))
        return true
    }

    override fun query(uri: Uri, projection: Array<out String>?, selection: String?, selectionArgs: Array<out String>?, sortOrder: String?): Cursor? {
        if (uri.pathSegments != listOf(STATUS)) return null
        val row = controller.status()
        val cursor = MatrixCursor(row.keys.toTypedArray(), 1)
        cursor.addRow(row.values.toTypedArray())
        return cursor
    }

    override fun openFile(uri: Uri, mode: String): ParcelFileDescriptor {
        if (mode != "r") throw FileNotFoundException("read only")
        val segments = uri.pathSegments
        if (segments.size != 2 || segments[0] != RUN) throw FileNotFoundException("no such export")
        val id = segments[1]
        if (!RunId.isValid(id)) throw FileNotFoundException("invalid run ID")
        val c = controller
        if (id == c.runId) c.logger.flush(FLUSH_TIMEOUT_MS)
        val file = c.runFile(id)
        if (!file.isFile) throw FileNotFoundException("no such run")
        return ParcelFileDescriptor.open(file, ParcelFileDescriptor.MODE_READ_ONLY)
    }

    override fun getType(uri: Uri): String? = when (uri.pathSegments.firstOrNull()) {
        STATUS -> "vnd.android.cursor.item/vnd.quietnook.probe.status"
        RUN -> "application/x-ndjson"
        else -> null
    }

    override fun insert(uri: Uri, values: ContentValues?): Uri? = throw UnsupportedOperationException("read only")

    override fun update(uri: Uri, values: ContentValues?, selection: String?, selectionArgs: Array<out String>?): Int =
        throw UnsupportedOperationException("read only")

    override fun delete(uri: Uri, selection: String?, selectionArgs: Array<out String>?): Int = throw UnsupportedOperationException("read only")

    private companion object {
        const val STATUS = "status"
        const val RUN = "run"
        const val FLUSH_TIMEOUT_MS = 2_000L
    }
}
