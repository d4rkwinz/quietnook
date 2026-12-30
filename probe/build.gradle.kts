// M0 probe root build. Every plugin is declared here once, so all modules share one plugin
// classloader: the core (Kotlin JVM), the engine (Android library) and the app (Android application).
plugins {
    alias(libs.plugins.kotlin.jvm) apply false
    alias(libs.plugins.android.library) apply false
    alias(libs.plugins.android.application) apply false
}
