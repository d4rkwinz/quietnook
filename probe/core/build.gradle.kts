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
    // Escape analysis off and C1 only, so the allocation tests count every allocation the code
    // makes and none from the switch to C2 code.
    jvmArgs("-XX:-DoEscapeAnalysis", "-XX:TieredStopAtLevel=1")
    // Print the assertion message, such as a byte count, in the build log.
    testLogging {
        exceptionFormat = org.gradle.api.tasks.testing.logging.TestExceptionFormat.FULL
    }
}
