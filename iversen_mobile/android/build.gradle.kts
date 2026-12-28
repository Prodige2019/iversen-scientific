allprojects {
    repositories {
        google()
        mavenCentral()
    }
}

val newBuildDir: Directory =
    rootProject.layout.buildDirectory
        .dir("../../build")
        .get()
rootProject.layout.buildDirectory.value(newBuildDir)

subprojects {
    val newSubprojectBuildDir: Directory = newBuildDir.dir(project.name)
    project.layout.buildDirectory.value(newSubprojectBuildDir)
}
subprojects {
    project.evaluationDependsOn(":app")
}

// Les vérifications « lintVital » (lint exécuté avant chaque build release) analysent aussi le code Java des
// plugins tiers : elles ont déjà planté (NoSuchMethodError dans image_picker_android) sans rapport avec notre code.
// Elles ne servent qu'à signaler des avertissements ; on les désactive pour qu'un bug de lint ne bloque jamais l'APK.
subprojects {
    tasks.configureEach {
        if (name.startsWith("lintVital")) {
            enabled = false
        }
    }
}

tasks.register<Delete>("clean") {
    delete(rootProject.layout.buildDirectory)
}
