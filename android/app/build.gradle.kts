plugins { id("com.android.application") }

// Release signing comes from the environment, so no key is ever stored in the repository.
val keystore: String? = System.getenv("VD_KEYSTORE")

android {
    namespace = "io.github.sudovinter.videodownloader"
    compileSdk = 36
    defaultConfig {
        applicationId = "io.github.sudovinter.videodownloader"
        minSdk = 29
        targetSdk = 36
        versionCode = 2
        versionName = "1.1.0"
    }
    splits {
        abi {
            isEnable = true
            reset()
            include("arm64-v8a", "x86_64")  // phones, and the emulator
            isUniversalApk = false
        }
    }
    packaging { jniLibs { useLegacyPackaging = true } }  // yt-dlp and ffmpeg run from the library folder
    signingConfigs {
        if (keystore != null) create("release") {
            storeFile = file(keystore)
            storePassword = System.getenv("VD_KEYSTORE_PASSWORD")
            keyAlias = "video-downloader"
            keyPassword = System.getenv("VD_KEYSTORE_PASSWORD")
        }
    }
    buildTypes {
        release {
            isMinifyEnabled = false
            signingConfig = signingConfigs.findByName("release")
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}

dependencies {
    implementation("androidx.webkit:webkit:1.14.0")
    implementation("androidx.core:core:1.15.0")
    implementation("io.github.junkfood02.youtubedl-android:library:0.18.1")  // yt-dlp, GPL-3.0
    implementation("io.github.junkfood02.youtubedl-android:ffmpeg:0.18.1")
    testImplementation("junit:junit:4.13.2")
}
