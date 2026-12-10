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
        versionCode = 1
        versionName = "1.0.0"
    }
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
    testImplementation("junit:junit:4.13.2")
}
