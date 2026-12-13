# Modifications à appliquer à `iversen_mobile/lib/main.dart` (vérifiées avec le vrai analyseur Dart 3.14 contre des stubs : « No issues found »)

1. Imports : ajouter `import 'package:flutter/services.dart';`
2. Dans `_IversenWebViewState` ajouter : `static const MethodChannel _files = MethodChannel('iversen/files');`
3. Dans `_onWebMessage`, après la branche `scan`, ajouter :
```dart
    } else if (msg['action'] == 'pickDocument') {
      await _pickDocument();
    }
```
4. Remplacer `_scan` par (le recadrage + ML Kit passent dans `_scanPath`) :
```dart
  Future<void> _scan(ImageSource source, bool crop) async {
    try {
      final picked = await ImagePicker().pickImage(source: source, maxWidth: 2400, imageQuality: 92);
      if (picked == null) { await _sendToPage({'cancelled': true}); return; }
      await _scanPath(picked.path, crop);
    } catch (e) {
      await _sendToPage({'error': "Lecture de l'image impossible : $e"});
    }
  }

  /// Recadrage (rotation, rognage) puis lecture du texte par ML Kit, hors-ligne.
  Future<void> _scanPath(String sourcePath, bool crop) async {
    try {
      var path = sourcePath;
      if (crop) {
        final cropped = await ImageCropper().cropImage(
          sourcePath: path,
          uiSettings: [
            AndroidUiSettings(
              toolbarTitle: "Recadrer l'exercice",
              toolbarColor: kInk,
              toolbarWidgetColor: Colors.white,
              activeControlsWidgetColor: kInk,
              initAspectRatio: CropAspectRatioPreset.original,
              lockAspectRatio: false,
              hideBottomControls: false,
            ),
          ],
        );
        if (cropped == null) { await _sendToPage({'cancelled': true}); return; }
        path = cropped.path;
      }
      final recognizer = TextRecognizer(script: TextRecognitionScript.latin);
      try {
        final result = await recognizer.processImage(InputImage.fromFilePath(path));
        final lines = <String>[];
        for (final block in result.blocks) {
          for (final line in block.lines) {
            final t = line.text.trim();
            if (t.isNotEmpty) lines.add(t);
          }
        }
        await _sendToPage({'lines': lines, 'engine': 'mlkit'});
      } finally {
        await recognizer.close();
      }
    } catch (e) {
      await _sendToPage({'error': "Lecture de l'image impossible : $e"});
    }
  }

  /// Sélecteur de documents Android (voir MainActivity.kt). Images -> ML Kit ; autres fichiers -> moteur local.
  Future<void> _pickDocument() async {
    try {
      final path = await _files.invokeMethod<String>('pickDocument');
      if (path == null) { await _sendToPage({'cancelled': true}); return; }
      final ext = path.toLowerCase().split('.').last;
      if (const ['png', 'jpg', 'jpeg', 'webp', 'bmp'].contains(ext)) { await _scanPath(path, true); return; }
      final json = await _uploadToEngine(path, ext);
      await _controller.runJavaScript('window.onNativeImport && window.onNativeImport(JSON.parse(${jsonEncode(json)}));');
    } catch (e) {
      await _sendToPage({'error': 'Import du document impossible : $e'});
    }
  }

  /// POST multipart vers le moteur local ; renvoie la réponse JSON brute.
  Future<String> _uploadToEngine(String path, String ext) async {
    final boundary = '----iversen${DateTime.now().microsecondsSinceEpoch}';
    final client = HttpClient()..connectionTimeout = const Duration(seconds: 10);
    try {
      final req = await client.postUrl(Uri.parse('$kServerUrl/api/import-document'));
      req.headers.set('Content-Type', 'multipart/form-data; boundary=$boundary');
      req.add(utf8.encode('--$boundary\r\nContent-Disposition: form-data; name="file"; filename="document.$ext"\r\nContent-Type: application/octet-stream\r\n\r\n'));
      await req.addStream(File(path).openRead());
      req.add(utf8.encode('\r\n--$boundary--\r\n'));
      final res = await req.close();
      final body = await res.transform(utf8.decoder).join();
      if (res.statusCode != 200) {
        String detail = 'Le moteur a refusé ce document (code ${res.statusCode}).';
        try { final d = jsonDecode(body); if (d is Map && d['detail'] is String) detail = d['detail'] as String; } catch (_) {}
        throw detail;
      }
      return body;
    } finally {
      client.close();
    }
  }
```
5. Attente du serveur : `Duration(seconds: 150)` (au lieu de 60) et texte de démarrage « première ouverture : jusqu'à une minute ».
6. Côté page (JS) : `window.onNativeImport(data)` reçoit la réponse de `/api/import-document` ; `window.onNativeScan({lines|cancelled|error})` reçoit les lignes ML Kit (voir series_ui.js).
