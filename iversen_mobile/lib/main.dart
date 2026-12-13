import 'dart:convert';
import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:google_mlkit_text_recognition/google_mlkit_text_recognition.dart';
import 'package:image_cropper/image_cropper.dart';
import 'package:image_picker/image_picker.dart';
import 'package:webview_flutter/webview_flutter.dart';
import 'package:webview_flutter_android/webview_flutter_android.dart';

const String kServerUrl = 'http://127.0.0.1:8000';
const Color kInk = Color(0xFF1B2A45);
const Color kPaper = Color(0xFFF7F6F3);

void main() {
  runApp(const MyApp());
}

class MyApp extends StatelessWidget {
  const MyApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Iversen Scientific',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        colorScheme: ColorScheme.fromSeed(seedColor: kInk),
        scaffoldBackgroundColor: kPaper,
      ),
      home: const IversenWebView(),
    );
  }
}

class IversenWebView extends StatefulWidget {
  const IversenWebView({super.key});

  @override
  State<IversenWebView> createState() => _IversenWebViewState();
}

class _IversenWebViewState extends State<IversenWebView> {
  late final WebViewController _controller;
  bool _serverReady = false;
  String? _startupError;
  static const MethodChannel _files = MethodChannel('iversen/files');

  @override
  void initState() {
    super.initState();
    _controller = WebViewController()
      ..setJavaScriptMode(JavaScriptMode.unrestricted)
      ..setBackgroundColor(kPaper)
      // Pont JavaScript -> Flutter : la page appelle
      //   IversenNative.postMessage(JSON.stringify({action:'scan', source:'camera'}))
      // et reçoit le résultat via window.onNativeScan(objet).
      ..addJavaScriptChannel('IversenNative', onMessageReceived: _onWebMessage);

    // Repli pour un <input type="file"> déclenché dans la page (ex. import
    // d'image côté web) : on propose appareil photo OU galerie.
    if (Platform.isAndroid) {
      final androidController =
          _controller.platform as AndroidWebViewController;
      androidController.setOnShowFileSelector(_onShowFileSelector);
    }
    _waitForServerThenLoad();
  }

  /// Le serveur Python (Chaquopy) démarre dans un thread d'arrière-plan : le
  /// premier chargement de 127.0.0.1:8000 échouait donc souvent. On attend ici
  /// que /api/health réponde (150 s max : le premier démarrage charge SymPy) avant d'afficher la page.
  Future<void> _waitForServerThenLoad() async {
    final client = HttpClient()..connectionTimeout = const Duration(seconds: 2);
    final deadline = DateTime.now().add(const Duration(seconds: 150));
    while (DateTime.now().isBefore(deadline)) {
      try {
        final req = await client.getUrl(Uri.parse('$kServerUrl/api/health'));
        final res = await req.close();
        await res.drain();
        if (res.statusCode == 200) {
          client.close();
          await _controller.loadRequest(Uri.parse(kServerUrl));
          if (mounted) setState(() => _serverReady = true);
          return;
        }
      } catch (_) {
        // serveur pas encore prêt : on réessaie
      }
      await Future<void>.delayed(const Duration(milliseconds: 700));
    }
    client.close();
    if (mounted) {
      setState(
        () => _startupError = "Le moteur de calcul n'a pas démarré. Fermez puis rouvrez l'application.",
      );
    }
  }

  // ------------------------------------------------------------------ scan
  Future<void> _onWebMessage(JavaScriptMessage message) async {
    Map<String, dynamic> msg;
    try {
      msg = jsonDecode(message.message) as Map<String, dynamic>;
    } catch (_) {
      return;
    }
    if (msg['action'] == 'scan') {
      final source = msg['source'] == 'gallery'
          ? ImageSource.gallery
          : ImageSource.camera;
      final crop = msg['crop'] != false;
      await _scan(source, crop);
    } else if (msg['action'] == 'pickDocument') {
      await _pickDocument();
    }
  }

  Future<void> _sendToPage(Map<String, dynamic> payload) async {
    final encoded = jsonEncode(jsonEncode(payload));
    await _controller.runJavaScript(
      'window.onNativeScan && window.onNativeScan(JSON.parse($encoded));',
    );
  }

  /// Photo / galerie -> recadrage + rotation -> OCR hors-ligne (Google ML Kit).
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

  // ------------------------------------------- repli <input type="file">
  Future<List<String>> _onShowFileSelector(FileSelectorParams params) async {
    final source = await showModalBottomSheet<ImageSource>(
      context: context,
      builder: (ctx) => SafeArea(
        child: Wrap(
          children: [
            ListTile(
              leading: const Icon(Icons.photo_camera),
              title: const Text('Prendre une photo'),
              onTap: () => Navigator.pop(ctx, ImageSource.camera),
            ),
            ListTile(
              leading: const Icon(Icons.photo_library),
              title: const Text('Choisir dans la galerie'),
              onTap: () => Navigator.pop(ctx, ImageSource.gallery),
            ),
          ],
        ),
      ),
    );
    if (source == null) return [];
    final photo = await ImagePicker().pickImage(
      source: source,
      maxWidth: 2400,
      imageQuality: 92,
    );
    if (photo == null) return [];
    return [Uri.file(photo.path).toString()];
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: SafeArea(
        child: Stack(
          children: [
            WebViewWidget(controller: _controller),
            if (!_serverReady)
              Container(
                color: kPaper,
                alignment: Alignment.center,
                padding: const EdgeInsets.all(32),
                child: _startupError != null
                    ? Text(_startupError!, textAlign: TextAlign.center)
                    : const Column(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          CircularProgressIndicator(color: kInk),
                          SizedBox(height: 18),
                          Text(
                            'Démarrage du moteur de calcul…\n(première ouverture : jusqu\'à une minute)',
                            textAlign: TextAlign.center,
                          ),
                        ],
                      ),
              ),
          ],
        ),
      ),
    );
  }
}
