package com.example.iversen_mobile

import android.app.Activity
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.provider.OpenableColumns
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel
import java.io.File

// VERSION FINALE (vérifiée avec kotlinc contre des stubs Android/Flutter/Chaquopy ; exit code 0).
// À copier vers : iversen_mobile/android/app/src/main/kotlin/com/example/iversen_mobile/MainActivity.kt
class MainActivity : FlutterActivity() {
    private var pendingPick: MethodChannel.Result? = null
    private val pickDocumentRequest = 7411

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        // Python + import du moteur en arrière-plan (évite le message Android « ne répond pas » / ANR).
        val appContext = applicationContext
        val dataDir = File(filesDir, "iversen").apply { mkdirs() }
        Thread {
            try {
                if (!Python.isStarted()) {
                    Python.start(AndroidPlatform(appContext))
                }
                val py = Python.getInstance()
                py.getModule("os").get("environ")?.callAttr("__setitem__", "IVERSEN_DATA_DIR", dataDir.absolutePath)
                py.getModule("android_entry").callAttr("start_server_in_background", 8000)
            } catch (e: Throwable) {
                android.util.Log.e("Iversen", "Démarrage du moteur Python impossible", e)
            }
        }.start()
    }

    // Sélecteur de documents (PDF, Word, texte, images) via l'API Android standard (aucune dépendance).
    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "iversen/files")
            .setMethodCallHandler { call, result ->
                if (call.method != "pickDocument") {
                    result.notImplemented()
                } else if (pendingPick != null) {
                    result.error("busy", "Une sélection est déjà en cours.", null)
                } else {
                    pendingPick = result
                    val intent = Intent(Intent.ACTION_OPEN_DOCUMENT)
                    intent.addCategory(Intent.CATEGORY_OPENABLE)
                    intent.type = "*/*"
                    intent.putExtra(
                        Intent.EXTRA_MIME_TYPES,
                        arrayOf(
                            "application/pdf",
                            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                            "text/plain",
                            "image/*",
                        ),
                    )
                    try {
                        startActivityForResult(intent, pickDocumentRequest)
                    } catch (e: Exception) {
                        pendingPick = null
                        result.error("no_picker", "Aucun sélecteur de fichiers disponible.", null)
                    }
                }
            }
    }

    @Deprecated("Deprecated in Java")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode != pickDocumentRequest) return
        val result = pendingPick ?: return
        pendingPick = null
        val uri: Uri? = data?.data
        if (resultCode != Activity.RESULT_OK || uri == null) {
            result.success(null)
            return
        }
        Thread {
            try {
                var name = "document"
                contentResolver.query(uri, null, null, null, null)?.use { c ->
                    val i = c.getColumnIndex(OpenableColumns.DISPLAY_NAME)
                    if (i >= 0 && c.moveToFirst()) name = c.getString(i) ?: name
                }
                val safe = name.replace(Regex("[^A-Za-z0-9._-]"), "_").takeLast(80)
                val out = File(cacheDir, "import_" + System.currentTimeMillis() + "_" + safe)
                contentResolver.openInputStream(uri)?.use { input ->
                    out.outputStream().use { output -> input.copyTo(output) }
                }
                runOnUiThread { result.success(out.absolutePath) }
            } catch (e: Exception) {
                runOnUiThread { result.error("read_failed", "Lecture du fichier impossible : " + e.message, null) }
            }
        }.start()
    }
}
