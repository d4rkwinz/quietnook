// M0 probe app (APK): a bare platform Activity with Play, Stop and one fixed preset over the
// probe engine. Probe only; not the product app.
plugins {
    alias(libs.plugins.android.application)
}

// The head revision the APK is built from; its version name carries the first 12 characters.
val sourceRevision: String = providers.gradleProperty("probe.sourceRevision").getOrElse("local")

android {
    namespace = "quietnook.probe.app"
    compileSdk = 37

    defaultConfig {
        applicationId = "quietnook.internal.probe.nativeshell"
        minSdk = 24
        targetSdk = 36
        versionCode = 1
        versionName = "m0-" + sourceRevision.take(12)
    }

    buildTypes {
        getByName("release") {
            isMinifyEnabled = true
            isShrinkResources = true
            isDebuggable = false
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
            // The machine's own debug key: nothing to keep secret, and nothing is published.
            signingConfig = signingConfigs.getByName("debug")
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}

kotlin {
    jvmToolchain(17)
}

dependencies {
    implementation(project(":engine"))
}

dependencyLocking {
    lockAllConfigurations()
    lockMode.set(LockMode.STRICT)
}
