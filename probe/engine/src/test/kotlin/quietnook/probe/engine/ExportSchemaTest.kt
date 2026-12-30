// ExportSchemaTest: the export holds only allowlisted kinds and fields, times are offsets from run
// start, the device header keeps six fields, and invalid run IDs are refused.
// Engineering evidence only: JVM results on a desktop machine with a simulated run. They do not
// count for QN-01, QN-02 or any M0 threshold; those need a physical phone.
package quietnook.probe.engine

import quietnook.probe.engine.export.DeviceHeader
import quietnook.probe.engine.export.ExportSchema
import quietnook.probe.engine.export.ExportWriter
import quietnook.probe.engine.export.RunId
import quietnook.probe.engine.instrument.EventKind
import java.util.Random
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertFalse
import kotlin.test.assertTrue

class ExportSchemaTest {
    private val runStart = 5_000_000_000L
    private val runId = "0123456789abcdef0123456789abcdef"

    private fun writer(out: StringBuilder) = ExportWriter(out, runStart)

    /** The keys of one JSON line, in order. */
    private fun keys(line: String): List<String> = Regex("\"([a-z_]+)\":").findAll(line).map { it.groupValues[1] }.toList()

    @Test
    fun fieldOutsideAllowlistIsRefused() {
        val out = StringBuilder()
        val w = writer(out)
        w.header(runId, engine = "1", source = "abc123")
        val before = out.toString()

        assertFailsWith<IllegalArgumentException> { w.record("screen", runStart, mapOf("on" to 1L, "locked" to 0L, "name" to 1L)) }
        assertFailsWith<IllegalArgumentException> { w.record("screen", runStart, mapOf("on" to 1L)) }
        assertFailsWith<IllegalArgumentException> { w.record("location", runStart, mapOf("lat" to 1L)) }
        assertFailsWith<IllegalArgumentException> { w.record("route", runStart, mapOf("type" to 2L, "name" to "Headphones")) }
        assertFailsWith<IllegalArgumentException> { w.record("service", runStart, mapOf("state" to "hidden", "fgs_type" to 2L)) }
        assertFailsWith<IllegalArgumentException> { w.record("device", runStart, mapOf("model" to "x")) }
        assertFailsWith<IllegalArgumentException> { w.event(999L, runStart, LongArray(8), 0) }
        assertEquals(before, out.toString(), "a refused record writes nothing")

        w.record("screen", runStart, mapOf("on" to 1L, "locked" to 0L))
        assertEquals("{\"k\":\"screen\",\"t\":0,\"on\":1,\"locked\":0}\n", out.substring(before.length))
        for ((kind, fields) in ExportSchema.FIELDS) {
            assertTrue(fields.none { it == "k" || it == "t" }, "$kind does not redefine k or t")
        }
    }

    @Test
    fun deviceHeaderHoldsOnlyAllowlistedFields() {
        val build = mapOf(
            "manufacturer" to "Maker", "model" to "Phone 1", "release" to "17", "sdk" to "37",
            "build_id" to "AB1.234", "security_patch" to "2026-12-01",
            "serial" to "R58M12345", "fingerprint" to "maker/phone/x:17/AB1/1:user/release-keys",
            "device_name" to "Ana's phone", "android_id" to "9774d56d682e549c", "user" to "builder", "host" to "build-host",
        )
        val h = DeviceHeader.from(build)
        assertEquals(listOf("manufacturer", "model", "release", "sdk", "build_id", "security_patch"), h.fields.keys.toList())
        assertEquals(ExportSchema.FIELDS.getValue("device"), h.fields.keys.toList())

        val out = StringBuilder()
        val w = writer(out)
        w.header(runId, engine = "1", source = "abc123")
        w.device(h)
        val line = out.lines()[1]
        assertEquals(listOf("k") + ExportSchema.FIELDS.getValue("device"), keys(line), "the device record has no t and no other field")
        for (secret in listOf("R58M12345", "fingerprint", "Ana", "9774d56d682e549c", "builder", "build-host")) {
            assertFalse(out.contains(secret), "the export does not hold $secret")
        }
        assertEquals(37L, h.fields["sdk"], "sdk is a number")
        assertEquals("", DeviceHeader.from(emptyMap()).fields["model"], "a missing field is empty")
    }

    @Test
    fun simulatedRunExportHasNoPersonalDataPatterns() {
        val out = StringBuilder()
        val w = writer(out)
        w.header(RunId.create(Random(1)), engine = "1", source = "0123456789ab")
        w.device(DeviceHeader.from(mapOf("manufacturer" to "Maker", "model" to "Phone 1", "release" to "17", "sdk" to "37", "build_id" to "AB1.234", "security_patch" to "2026-12-01")))
        var t = runStart
        val v = LongArray(8) { it + 1L }
        // Every kind the rings and the logger produce, then every main-thread kind.
        for (kind in EventKind.RENDER_KINDS + EventKind.LOGGER_KINDS) {
            t += 1_000_000
            val values = if (kind == EventKind.LOOP_ENDED) longArrayOf(0, 0, 0, 0, 0, 0, 0, 0) else v
            val vv = if (kind == EventKind.COMMAND_APPLIED) longArrayOf(1, 2, 64, 3, 4, 0, 0, 0) else values
            w.event(kind, t, vv, 0)
        }
        w.record("prev_exit", t, mapOf("reason" to 10L, "status" to 0L, "importance" to 125L))
        w.record("service", t, mapOf("state" to "foreground", "fgs_type" to 2L))
        w.record("screen", t, mapOf("on" to 0L, "locked" to 1L))
        w.record("power", t, mapOf("connected" to 0L))
        w.record("route", t, mapOf("type" to 2L))
        w.record("play", t, mapOf("intent_id" to 7L))
        w.record("stop", t, mapOf("intent_id" to 8L))
        w.record("command_refused", t, mapOf("op" to "level", "reason" to "queue_full"))
        w.record("play_refused_background", t, emptyMap())
        w.record("run_start", t, emptyMap())
        val text = out.toString()

        val patterns = mapOf(
            "e-mail" to Regex("[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+"),
            "MAC address" to Regex("([0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}"),
            "IPv4 address" to Regex("\\b\\d{1,3}(\\.\\d{1,3}){3}\\b"),
            "machine path" to Regex("/(Users|home|data|sdcard|storage)/"),
            "phone number" to Regex("\\+\\d{8,}"),
        )
        for ((name, p) in patterns) assertFalse(p.containsMatchIn(text), "no $name in the export")
        val lines = text.trimEnd('\n').lines()
        assertEquals(listOf("schema", "run_id", "shell", "engine", "source"), keys(lines[0]))
        assertTrue(lines[0].startsWith("{\"schema\":\"quietnook.probe.export/1\","))
        assertTrue(lines[0].contains("\"shell\":\"native\""))
        for (line in lines.drop(1)) {
            val k = Regex("^\\{\"k\":\"([a-z_]+)\"").find(line)?.groupValues?.get(1)
            val fields = ExportSchema.FIELDS[k]
            assertTrue(fields != null, "known kind in $line")
            val expected = if (k == "device") listOf("k") + fields else listOf("k", "t") + fields
            assertEquals(expected, keys(line), "only allowlisted fields in $line")
        }
        assertEquals(ExportSchema.FIELDS.keys, lines.drop(1).map { Regex("\"k\":\"([a-z_]+)\"").find(it)!!.groupValues[1] }.toSet(), "the simulated run covers every kind")
    }

    @Test
    fun timesAreOffsetsFromRunStart() {
        val out = StringBuilder()
        val w = writer(out)
        w.header(runId, engine = "1", source = "abc123")
        w.record("power", runStart, mapOf("connected" to 1L))
        w.record("power", runStart + 1_250_000_000L, mapOf("connected" to 0L))
        w.event(EventKind.WRITE_SHORT, runStart + 3_600_000_000_000L, longArrayOf(480, 100, 0, 0, 0, 0, 0, 0), 0)
        val lines = out.trimEnd('\n').lines()
        assertTrue(lines[1].contains("\"t\":0,"))
        assertTrue(lines[2].contains("\"t\":1250000000,"))
        assertEquals("{\"k\":\"write_short\",\"t\":3600000000000,\"requested\":480,\"written\":100}", lines[3])
        val size = out.length
        assertFailsWith<IllegalArgumentException> { w.record("power", runStart - 1, mapOf("connected" to 1L)) }
        assertEquals(size, out.length)
    }

    @Test
    fun invalidRunIdsAreRefused() {
        val bad = listOf("../x", "", "0123456789abcdef0123456789abcde", "0123456789abcdef0123456789abcdef0", "0123456789ABCDEF0123456789ABCDEF", "0123456789abcdef0123456789abcdeg", "../../../../../../../../../../xx")
        for (id in bad) {
            assertFalse(RunId.isValid(id), "refused: '$id'")
            assertFailsWith<IllegalArgumentException> { writer(StringBuilder()).header(id, engine = "1", source = "abc") }
        }
        assertTrue(RunId.isValid(runId))
        val made = (1..50).map { RunId.create(Random(it.toLong())) }
        assertTrue(made.all { RunId.isValid(it) })
        assertEquals(50, made.toSet().size)
        assertTrue(RunId.isValid(RunId.create()))
    }
}
