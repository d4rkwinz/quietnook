package quietnook.probe.engine.export

/**
 * Writes the export as JSON lines to [out]: the header, the `device` record, then one line per
 * record as `{"k":<kind>,"t":<ns since run start>,…}` with the fields of [ExportSchema] in
 * order. A kind or field outside the allowlist, a missing field, an unknown enum value, a time
 * before [runStartNs] or an invalid run ID is refused with [IllegalArgumentException], and
 * nothing is written: each line is built first and appended whole.
 */
class ExportWriter(private val out: Appendable, private val runStartNs: Long) {
    fun header(runId: String, engine: String, source: String) {
        require(RunId.isValid(runId)) { "invalid run ID" }
        val sb = StringBuilder()
        sb.append("{\"schema\":").appendString(ExportSchema.SCHEMA)
        sb.append(",\"run_id\":").appendString(runId)
        sb.append(",\"shell\":").appendString("native")
        sb.append(",\"engine\":").appendString(engine)
        sb.append(",\"source\":").appendString(source)
        sb.append("}\n")
        out.append(sb)
    }

    fun device(header: DeviceHeader) {
        val sb = StringBuilder("{\"k\":\"device\"")
        for (name in ExportSchema.FIELDS.getValue("device")) {
            sb.append(",\"").append(name).append("\":")
            when (val v = header.fields.getValue(name)) {
                is Long -> sb.append(v)
                else -> sb.appendString(v.toString())
            }
        }
        sb.append("}\n")
        out.append(sb)
    }

    /** A record given by name; numbers as [Long] or [Int], enum fields as their strings. */
    fun record(kind: String, t: Long, fields: Map<String, Any>) {
        val names = allowed(kind)
        require(fields.keys == names.toSet()) { "$kind takes exactly the fields $names" }
        val sb = start(kind, t)
        for (name in names) {
            sb.append(",\"").append(name).append("\":")
            val enum = ExportSchema.ENUMS["$kind.$name"]
            when (val v = fields.getValue(name)) {
                is String -> {
                    require(enum != null && v in enum) { "$kind.$name does not take '$v'" }
                    sb.appendString(v)
                }
                is Long, is Int -> {
                    require(enum == null) { "$kind.$name is an enum field" }
                    sb.append(v)
                }
                else -> throw IllegalArgumentException("$kind.$name has an unsupported type")
            }
        }
        sb.append("}\n")
        out.append(sb)
    }

    /** A record from a ring or queue: [kind] code, time and values from [v] at [off]. */
    fun event(kind: Long, t: Long, v: LongArray, off: Int) {
        val name = ExportSchema.kindName(kind) ?: throw IllegalArgumentException("unknown kind $kind")
        val names = allowed(name)
        val sb = start(name, t)
        for ((i, field) in names.withIndex()) {
            sb.append(",\"").append(field).append("\":")
            val value = v[off + i]
            val enum = ExportSchema.ENUMS["$name.$field"]
            if (enum == null) {
                sb.append(value)
            } else {
                require(value >= 0 && value < enum.size) { "$name.$field has no value $value" }
                sb.appendString(enum[value.toInt()])
            }
        }
        sb.append("}\n")
        out.append(sb)
    }

    private fun allowed(kind: String): List<String> {
        require(kind != "device") { "the device record is written by device()" }
        return ExportSchema.FIELDS[kind] ?: throw IllegalArgumentException("kind $kind is not in the allowlist")
    }

    private fun start(kind: String, t: Long): StringBuilder {
        require(t >= runStartNs) { "a record before run start" }
        return StringBuilder("{\"k\":\"").append(kind).append("\",\"t\":").append(t - runStartNs)
    }

    private fun StringBuilder.appendString(s: String): StringBuilder {
        append('"')
        for (c in s) {
            when {
                c == '"' -> append("\\\"")
                c == '\\' -> append("\\\\")
                c < ' ' -> append(String.format("\\u%04x", c.code))
                else -> append(c)
            }
        }
        return append('"')
    }
}
