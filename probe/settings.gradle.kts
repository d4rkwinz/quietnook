// M0 probe: the JVM signal core, the Android engine (AAR) and the bare probe app (APK).
// The product stack stays undecided.
pluginManagement {
    repositories {
        google()
        gradlePluginPortal()
        mavenCentral()
    }
}

dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {
        google()
        mavenCentral()
    }
}

rootProject.name = "probe"
include(":core", ":engine", ":app")
