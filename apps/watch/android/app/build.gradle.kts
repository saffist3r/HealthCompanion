import java.util.Properties


plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
}

android {
    namespace = "com.saffist3r.healthcompanion.watch"
    compileSdk = 35

    // Must match the phone app's signing key or the watch and phone cannot talk. The phone from
    // Google Play is signed with the owner's app signing key, kept outside the repo; without it
    // (another machine) this falls back to the shared debug key.
    val hcKeys = Properties().apply {
        val f = File(System.getProperty("user.home"), ".android-keys/healthcompanion/keys.properties")
        if (f.exists()) f.inputStream().use { load(it) }
    }
    signingConfigs {
        create("healthcompanion") {
            if (hcKeys.getProperty("appStoreFile") != null) {
                storeFile = file(hcKeys.getProperty("appStoreFile"))
                storePassword = hcKeys.getProperty("appStorePassword")
                keyAlias = hcKeys.getProperty("appKeyAlias")
                keyPassword = hcKeys.getProperty("appStorePassword")
            } else {
                storeFile = file("${rootProject.projectDir}/../../mobile/android/app/debug.keystore")
                storePassword = "android"
                keyAlias = "androiddebugkey"
                keyPassword = "android"
            }
        }
    }

    defaultConfig {
        applicationId = "com.saffist3r.healthcompanion"
        minSdk = 30
        targetSdk = 33
        versionCode = 1
        versionName = "1.0.0"
    }

    buildTypes {
        getByName("debug") {
            signingConfig = signingConfigs.getByName("healthcompanion")
        }
        release {
            signingConfig = signingConfigs.getByName("healthcompanion")
            isMinifyEnabled = false
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro"
            )
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions {
        jvmTarget = "17"
    }
    buildFeatures {
        compose = true
    }
    lint {
        baseline = file("lint-baseline.xml")
    }
}

dependencies {
    implementation("androidx.core:core-ktx:1.15.0")
    implementation("androidx.lifecycle:lifecycle-runtime-ktx:2.8.7")
    implementation("androidx.lifecycle:lifecycle-viewmodel-compose:2.8.7")
    implementation("androidx.compose.runtime:runtime-livedata")
    implementation("androidx.activity:activity-compose:1.9.3")
    implementation(platform("androidx.compose:compose-bom:2024.11.00"))
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.ui:ui-graphics")
    implementation("androidx.compose.ui:ui-tooling-preview")
    implementation("androidx.compose.animation:animation")
    implementation("androidx.compose.material3:material3")
    implementation("androidx.compose.foundation:foundation")
    implementation("androidx.wear.compose:compose-material:1.3.1")
    implementation("androidx.wear.compose:compose-foundation:1.3.1")
    implementation("com.google.android.gms:play-services-wearable:18.1.0")
    implementation("androidx.wear.watchface:watchface:1.2.0-alpha06")
    implementation("androidx.health:health-services-client:1.0.0")
    implementation("com.google.guava:guava:33.3.1-android")

    testImplementation("junit:junit:4.13.2")
}
