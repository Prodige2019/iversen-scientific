package com.example.iversen_mobile

import android.graphics.BitmapFactory
import android.graphics.Rect
import com.google.android.gms.tasks.Tasks
import com.google.mlkit.vision.common.InputImage
import com.google.mlkit.vision.text.TextRecognition
import com.google.mlkit.vision.text.latin.TextRecognizerOptions
import java.util.concurrent.TimeUnit

/**
 * Pont Python (Chaquopy) -> ML Kit Text Recognition v2, pour offrir un OCR
 * natif sur Android sans dependre d'un binaire externe (voir
 * ocr/README.md cote Python : Tesseract/pytesseract ne peut pas tourner
 * en sandbox Android). On utilise ici la variante "bundled" de ML Kit
 * (`com.google.mlkit:text-recognition`, sans le suffixe "-bundled" mais
 * bien la lib bundled contrairement a la variante Play Services) : le
 * modele est embarque dans l'APK au build, donc disponible immediatement,
 * hors-ligne, des l'installation — pas de telechargement au premier
 * lancement, contrairement a la variante "unbundled" (Play Services).
 *
 * API volontairement minimale (deux methodes, texte + JSON fait main) pour
 * rester facile a parser cote Python sans ajouter de dependance JSON
 * supplementaire ici. `@JvmStatic` sur un `object` (et pas seulement un
 * `companion object`) genere de vraies methodes statiques Java, ce qui
 * permet un appel direct cote Python : `OcrBridge.recognizeText(path)`,
 * sans passer par `.INSTANCE`.
 *
 * IMPORTANT — threading : ces methodes bloquent (via `Tasks.await`) jusqu'a
 * la fin de la reconnaissance. C'est volontaire et sans danger ICI car elles
 * ne sont jamais appelees depuis le thread principal Android : le serveur
 * FastAPI tourne dans un thread Python d'arriere-plan (voir
 * android_entry.py), et chaque requete OCR est elle-meme isolee dans son
 * propre thread (voir `run_isolated` dans app.py). `Tasks.await` leverait
 * une IllegalStateException si on l'appelait depuis le thread UI — ce n'est
 * jamais le cas dans ce flux.
 */
object OcrBridge {
    private const val TIMEOUT_SECONDS = 20L

    private val recognizer by lazy {
        TextRecognition.getClient(TextRecognizerOptions.DEFAULT_OPTIONS)
    }

    /**
     * Reconnaissance plein texte. Prevue pour une image deja recadree sur une
     * seule ligne (equivalent du mode `single_line=True` / psm 7 cote
     * Tesseract), mais fonctionne aussi sur un bloc multi-lignes : dans ce
     * cas le texte de chaque ligne est simplement concatene.
     */
    @JvmStatic
    fun recognizeText(imagePath: String): String {
        val result = Tasks.await(
            recognizer.process(decodeImage(imagePath)),
            TIMEOUT_SECONDS, TimeUnit.SECONDS,
        )
        return result.text
    }

    /**
     * Reconnaissance ligne par ligne (photo pleine page, pas pre-recadree) :
     * renvoie un JSON (liste de `{text, left, top, right, bottom}`), un objet
     * par ligne detectee, dans l'ordre de lecture. Cote Python,
     * `ocr/reader.py` s'occupe du classement par vraisemblance
     * mathematique (meme logique que pour le backend Tesseract).
     */
    @JvmStatic
    fun recognizeLines(imagePath: String): String {
        val result = Tasks.await(
            recognizer.process(decodeImage(imagePath)),
            TIMEOUT_SECONDS, TimeUnit.SECONDS,
        )

        val json = StringBuilder("[")
        var first = true
        for (block in result.textBlocks) {
            for (line in block.lines) {
                if (!first) json.append(",")
                first = false
                val box: Rect = line.boundingBox ?: Rect(0, 0, 0, 0)
                json.append("{\"text\":\"").append(escapeJson(line.text)).append("\",")
                    .append("\"left\":").append(box.left).append(",")
                    .append("\"top\":").append(box.top).append(",")
                    .append("\"right\":").append(box.right).append(",")
                    .append("\"bottom\":").append(box.bottom).append("}")
            }
        }
        json.append("]")
        return json.toString()
    }

    private fun decodeImage(imagePath: String): InputImage {
        val bitmap = BitmapFactory.decodeFile(imagePath)
            ?: throw IllegalArgumentException("Image illisible (decodage impossible) : $imagePath")
        // Rotation 0 : le fichier vient d'ImagePicker (dart:image_picker), qui
        // livre deja une image correctement orientee (l'EXIF est applique en
        // amont cote Flutter) — pas de rotation supplementaire a appliquer ici.
        return InputImage.fromBitmap(bitmap, 0)
    }

    /** Echappement JSON minimal fait main (pas de dependance JSON ajoutee
     * pour un pont aussi simple) : le texte OCR peut contenir guillemets,
     * antislashs ou retours a la ligne qui casseraient sinon le JSON produit. */
    private fun escapeJson(s: String): String {
        val sb = StringBuilder(s.length + 8)
        for (c in s) {
            when (c) {
                '"' -> sb.append("\\\"")
                '\\' -> sb.append("\\\\")
                '\n' -> sb.append("\\n")
                '\r' -> sb.append("\\r")
                '\t' -> sb.append("\\t")
                else -> if (c.code < 0x20) sb.append("\\u%04x".format(c.code)) else sb.append(c)
            }
        }
        return sb.toString()
    }
}
