// M0 probe engine (AAR): plays the core on an AudioTrack render thread inside a Media3
// session service, with instruments, an event log and a private export. Probe only.
plugins {
    alias(libs.plugins.android.library)
}

android {
    namespace = "quietnook.probe.engine"
    compileSdk = 37

    defaultConfig {
        minSdk = 24
        consumerProguardFiles("consumer-rules.pro")
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    testOptions {
        unitTests.all { it.useJUnitPlatform() }
        // Escape analysis off and C1 only, as in the core: the allocation tests then count every
        // allocation the code makes and none from the switch to C2 code.
        unitTests.all { it.jvmArgs("-XX:-DoEscapeAnalysis", "-XX:TieredStopAtLevel=1") }
    }
}

kotlin {
    jvmToolchain(17)
}

dependencies {
    api(project(":core"))
    implementation(libs.media3.session)
    implementation(libs.media3.common)
    testImplementation(libs.kotlin.test.junit5)
    testRuntimeOnly(libs.junit.platform.launcher)
}

dependencyLocking {
    lockAllConfigurations()
    lockMode.set(LockMode.STRICT)
}
