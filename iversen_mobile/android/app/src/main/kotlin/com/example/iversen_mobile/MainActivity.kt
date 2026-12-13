package com.example.iversen_mobile

import android.os.Bundle
import io.flutter.embedding.android.FlutterActivity
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform

class MainActivity : FlutterActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        // Démarrage de Python ET import du moteur (SymPy, FastAPI, matplotlib...) dans un thread
        // d'arrière-plan : sur un téléphone, cet import peut durer 10 à 40 s ; fait ici sur le thread
        // principal, il provoquerait le message Android « L'application ne répond pas » (ANR).
        // L'écran Flutter affiche « Démarrage du moteur » et attend /api/health (voir main.dart).
        val appContext = applicationContext
        val dataDir = java.io.File(filesDir, "iversen").apply { mkdirs() }
        Thread {
            try {
                if (!Python.isStarted()) {
                    Python.start(AndroidPlatform(appContext))
                }
                val py = Python.getInstance()
                // Dossier privé de l'app : seul endroit garanti en écriture (historique, réglages).
                py.getModule("os").get("environ")?.callAttr("__setitem__", "IVERSEN_DATA_DIR", dataDir.absolutePath)
                // Lance le serveur local (voir android_entry.py) dans un thread Python.
                py.getModule("android_entry").callAttr("start_server_in_background", 8000)
            } catch (e: Throwable) {
                android.util.Log.e("Iversen", "Démarrage du moteur Python impossible", e)
            }
        }.start()
    }
}