// M0 probe signal core: plain Kotlin on the JVM, tested offline.
plugins {
    alias(libs.plugins.kotlin.jvm)
}

kotlin {
    jvmToolchain(17)
    compilerOptions {
        allWarningsAsErrors.set(true)
    }
}

dependencies {
    testImplementation(kotlin("test"))
}

dependencyLocking {
    lockAllConfigurations()
    lockMode.set(LockMode.STRICT)
}

tasks.test {
    useJUnitPlatform()
    jvmArgs("-XX:-DoEscapeAnalysis")
}
