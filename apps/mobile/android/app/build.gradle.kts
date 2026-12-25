import java.io.FileInputStream
import java.util.Properties

plugins {
    id("com.android.application")
    id("kotlin-android")
    // The Flutter Gradle Plugin must be applied after the Android and Kotlin Gradle plugins.
    id("dev.flutter.flutter-gradle-plugin")
}

// Release signing comes from android/key.properties (never committed, see
// docs/operations/PILOT_GO_LIVE.md) or from EDUNOVA_ANDROID_* environment
// variables in CI. Without them a release build falls back to the debug key,
// which is fine for testing but refused by the Play Store; set
// EDUNOVA_REQUIRE_RELEASE_SIGNING=true to make that fallback an error.
val keystoreProperties = Properties().apply {
    val file = rootProject.file("key.properties")
    if (file.exists()) FileInputStream(file).use { load(it) }
}

fun releaseSigningValue(property: String, environment: String): String? =
    (keystoreProperties.getProperty(property) ?: System.getenv(environment))?.takeIf { it.isNotBlank() }

val releaseStoreFile = releaseSigningValue("storeFile", "EDUNOVA_ANDROID_KEYSTORE_PATH")
val releaseStorePassword = releaseSigningValue("storePassword", "EDUNOVA_ANDROID_KEYSTORE_PASSWORD")
val releaseKeyAlias = releaseSigningValue("keyAlias", "EDUNOVA_ANDROID_KEY_ALIAS")
val releaseKeyPassword = releaseSigningValue("keyPassword", "EDUNOVA_ANDROID_KEY_PASSWORD")
val hasReleaseSigning = listOf(releaseStoreFile, releaseStorePassword, releaseKeyAlias, releaseKeyPassword).all { it != null }
val requireReleaseSigning = System.getenv("EDUNOVA_REQUIRE_RELEASE_SIGNING") == "true"

android {
    namespace = "tech.volcano.edunova"
    compileSdk = flutter.compileSdkVersion
    ndkVersion = flutter.ndkVersion

    compileOptions {
        isCoreLibraryDesugaringEnabled = true
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    kotlinOptions {
        jvmTarget = JavaVersion.VERSION_17.toString()
    }

    defaultConfig {
        // Store identity. Changing it after the first Play Store upload creates a different app.
        applicationId = "tech.volcano.edunova"
        // You can update the following values to match your application needs.
        // For more information, see: https://flutter.dev/to/review-gradle-config.
        minSdk = flutter.minSdkVersion
        targetSdk = flutter.targetSdkVersion
        versionCode = flutter.versionCode
        versionName = flutter.versionName
    }

    signingConfigs {
        if (hasReleaseSigning) {
            create("release") {
                storeFile = file(releaseStoreFile!!)
                storePassword = releaseStorePassword
                keyAlias = releaseKeyAlias
                keyPassword = releaseKeyPassword
            }
        }
    }

    buildTypes {
        release {
            signingConfig = when {
                hasReleaseSigning -> signingConfigs.getByName("release")
                requireReleaseSigning -> throw GradleException(
                    "Release signing is required: provide android/key.properties or the EDUNOVA_ANDROID_KEYSTORE_* variables."
                )
                else -> {
                    logger.warn("EduNova: release build signed with the DEBUG key. Not publishable on the Play Store.")
                    signingConfigs.getByName("debug")
                }
            }
        }
    }
}

flutter {
    source = "../.."
}

dependencies {
    coreLibraryDesugaring("com.android.tools:desugar_jdk_libs:2.1.4")
}
