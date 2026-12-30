package quietnook.probe.engine.export

/**
 * The `device` record: the six allowlisted fields only, taken from a provided map of build
 * values. Every other key of the map is ignored. A missing text field is empty; a missing or
 * unreadable `sdk` is -1.
 */
class DeviceHeader private constructor(val fields: Map<String, Any>) {
    companion object {
        fun from(build: Map<String, String>): DeviceHeader {
            val fields = LinkedHashMap<String, Any>()
            for (name in ExportSchema.FIELDS.getValue("device")) {
                val value = build[name]
                fields[name] = if (name == "sdk") value?.toLongOrNull() ?: -1L else value ?: ""
            }
            return DeviceHeader(fields)
        }
    }
}
