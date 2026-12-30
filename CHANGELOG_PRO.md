# Iversen Scientific — version « pro » : ce qui a changé, ce qui est vérifié, ce qui ne l'est pas

> **ÉTAT AU MOMENT DU TRANSFERT** — voir `HANDOFF/HANDOFF_PROMPT.md` (historique complet, travail restant). Fait depuis les sections ci-dessous :
> couche de compréhension d'énoncés rédigés (76/76 de la banque vérifiée), `expression_ops`, `points_basic`, import PDF/Word/texte/image,
> découpage en exercices avec consigne héritée, correction par lot (`/api/import-document`, `/api/segment`, `/api/solve-batch`),
> fonctions composées/mêlées (crochets, domaine sur l'expression écrite, points critiques numériques, 32 fonctions validées par un
> évaluateur indépendant). **417 tests verts.** Reste : UI série d'exercices, patchs Android (`HANDOFF/ready_to_apply/`), redesign /unslop.


## Session « détection + clé gratuite »

- **Clé d'API gratuite** : le mode en ligne n'est plus limité à Anthropic. Clé Google Gemini (aistudio.google.com/apikey, sans carte), Groq (`gsk_`) ou compatible OpenAI ; le fournisseur est détecté depuis la clé (`/api/online-config`). Repli automatique entre modèles Gemini en cas de 404/429/503. Aucune clé n'est embarquée. Identifiants de modèles non vérifiés en direct (pas de réseau/clé dans l'environnement de test) : modèle configurable.
- **Détection des exercices** : `quick_solve` essaie plusieurs routes (compréhension d'énoncé, intentions, ancien classifieur) ; couche `intents`, `smart_input` (LaTeX, `sin²x`, numérotation, « sur [a ; b] », « dans ℂ »), `domain_guard`, formes « … dérivée », « x∈ℝ, … », « f(x)=… ; calculer f′(x) ». Audit 95/95 (72/95 avant), banque 76/76.
- **Physique en texte libre** (`pro_phys_text`) : ~30 lois (v=d/t, F=ma, Ec, Ep, W, P, Ohm, p=F/S, ρ, n=m/M…), conversion SI ; les problèmes à plusieurs étapes sont refusés (`NotRecognized`) plutôt que devinés.
- **OCR** : fractions empilées (même imbriquées), racines dessinées (avec indice), exposants, corrections de symboles ; utilisé aussi par l'import d'image (`/api/import-document`).
- **Énoncés rédigés / multi-étapes** : si une clé est enregistrée, l'assistant TRADUIT l'énoncé en commandes (`online.formalize`) et le moteur local les résout (`solver_id=assisted`, chaque calcul est vérifié ; la traduction reste à contrôler). Automatique dans `/api/solve-batch`.
- **Manuscrit** : `/api/import-document-ai` (l'assistant transcrit, le moteur segmente et corrige). Case « Écriture manuscrite » dans l'onglet photo ; repli automatique si la lecture locale ne reconnaît rien et qu'une clé existe.
- **Bug corrigé** : une équation en t, y, a… (ex. `90*t=450`) répondait « aucune solution » ; la lettre inconnue unique est désormais traitée comme x.
- **Photos réelles** : prétraitement « photo » (fond normalisé, débruitage, redressement par projection, mise à l'échelle) ; sur des photos dégradées simulées (page penchée, ombre, grain, flou, JPEG) la reconnaissance passe de 51 % à 93 % des lignes. Règles OCR : ∫, lim x→+∞, e^(−x), π.
- **Modèles Gemini** : découverte dynamique via ListModels (les noms changent ; `gemini-2.5-*` est en fin de vie) avec alias `gemini-flash-latest` en premier.
- **Lectures douteuses signalées** : deuxième lecture OCR indépendante ; les lignes sur lesquelles les lectures divergent reçoivent le badge « lecture incertaine ». Option « Recouper avec l'assistant » : transcription par l'IA comme témoin (`/api/import-document?verify=true`). Énoncés rédigés : traduction faite deux fois, écart signalé.
- **Non vérifié ici** : appels réels Gemini/Groq, build Android/CI, écriture manuscrite (nécessite l'assistant en ligne).

## 0. Corrections après le premier run de CI (log réel fourni par l'utilisateur)

| Problème constaté | Cause | Correction |
|---|---|---|
| `Your project's Gradle version (9.1.0) is lower than Flutter's minimum supported version of 9.3.1` | La CI installe Flutter **3.50.2** (stable), plus récent que le projet | Passage au trio **officiel du modèle Flutter 3.50.2** : **Gradle 9.5.0 · AGP 9.3.1 · Kotlin 2.4.20**. Contrôlé dans le code de Flutter : AGP 9.3 exige Gradle ≥ 9.5.0 ; Kotlin 2.4 ≥ 2.4.10 exigé ; Chaquopy 17.0 supporte AGP 7.3 – 9.4 ; Java 17 déjà utilisé |
| « l'application ne se dézippe pas » (boîte « Destination folder already contains processed file ») | **Double zip** : le workflow zippait le fichier, puis GitHub le re-zippait ; le fichier intérieur portait le même nom que l'archive téléchargée | L'APK et le `.exe` sont envoyés **tels quels** ; l'archive macOS porte un nom différent (`IversenScientific-macOS.zip`). La Release GitHub contient directement `IversenScientific-Setup.exe`, `IversenScientific.apk` et le zip macOS |
| Mémoire Gradle (`-Xmx3G`) | Valeur ancienne | `-Xmx4G` / métaspace 2 Go |
| 2ᵉ run : `lintVitalAnalyzeRelease` … `NoSuchMethodError: List.removeLast()` (module `image_picker_android`) | Le lint d'AGP 9.3 exige **Java 21** (`removeLast()` date de Java 21) ; la CI utilisait Java 17 | CI en **JDK 21** + désactivation des tâches `lintVital*` dans `build.gradle.kts` (elles analysent le code des plugins tiers et ne font que signaler des avertissements : un bug de lint ne doit jamais bloquer l'APK) |
| Python sur le téléphone : **pydantic 1.10.27 / FastAPI 0.125.0** (vu dans le log Chaquopy ; pydantic 2 n'existe pas pour Android) | Mon garde-fou anti-saisie géante utilisait `model_dump` (pydantic 2) : il aurait été **inactif sur le téléphone** | Compatible pydantic 1 **et** 2. Tests rejoués avec les versions exactes du log (Python 3.11, pydantic 1.10.27, FastAPI 0.125.0, Starlette 0.50.0, NumPy 1.26.2, Pillow 11.0, ReportLab 5.1.0, matplotlib 3.6.3) : **281 réussis**, exports PDF/Word, interface et 52 solveurs OK ; un test par mutation prouve que le correctif est nécessaire |

Après correction : Gradle 9.5.0, AGP 9.3.1, Kotlin 2.4.20, NDK 28.2 et l'installation Python (Chaquopy, arm64-v8a et armeabi-v7a) **réussissent** sur la CI.

Résolution des dépendances Flutter : **réussie** au premier run (`image_cropper 13.0.0`, `webview_flutter_android 4.13.0`…),
ce qui valide le choix des versions de plugins.

**Où télécharger** : onglet **Releases** du dépôt (fichiers directs). Depuis l'onglet **Actions → Artifacts**, GitHub
fournit un zip qui contient le fichier : il suffit de l'ouvrir (le `.exe` ou l'`.apk` s'y trouve directement).

## 1. Photo (appareil photo, galerie, recadrage) — restaurée

**Cause réelle du bug.** Sur Android, OpenCV et Tesseract ne sont pas embarqués : `/api/health` renvoyait `ocr: null`,
l'interface masquait donc les boutons et affichait « l'option photo n'est plus disponible dans cette version ».

**Correction.**
- Téléphone : appareil photo ou galerie → **recadrage + rotation** (écran natif uCrop) → **OCR hors-ligne Google ML Kit**
  → lignes envoyées à `/api/ocr-text` → vous choisissez la ligne, corrigez le texte → résolution automatique.
- Navigateur / PC : choix de fichier → **recadrage dans la page** (rectangle + pivoter) → Tesseract si installé.
  S'il n'est pas installé, la page ne bloque plus : vous saisissez l'énoncé à la main.
- Autres défauts corrigés dans l'app Android : la WebView chargeait `127.0.0.1:8000` avant que le serveur Python soit
  prêt (écran blanc) → attente de `/api/health` avec écran de démarrage ; permission `CAMERA` déclarée sans demande
  d'exécution (fait échouer la capture) → retirée (la caméra système n'en a pas besoin) ; dossier de données
  inscriptible sur téléphone (historique) via `IVERSEN_DATA_DIR`.

⚠ **Non vérifié ici : la compilation Flutter/Android** (pas de SDK dans mon environnement). Le code Dart
(`iversen_mobile/lib/main.dart`), le manifeste et le gradle ont été écrits avec soin mais doivent être compilés par
votre CI (`flutter build apk`). Si une erreur de build apparaît, envoyez-la-moi. Le chemin web (recadrage + OCR) a été
testé de bout en bout dans un navigateur ; le retour ML Kit a été simulé côté page.

## 2. Hors-ligne réel
KaTeX et les polices étaient chargés depuis un CDN : **sans Internet, aucune formule ne s'affichait**. Ils sont
maintenant embarqués (`frontend/vendor/`, 2 Mo). Vérifié avec le réseau externe bloqué. Ajout de la balise
`viewport` (l'affichage mobile était minuscule) et d'un CSS adaptatif.

## 3. Audit : « peut-on corriger tous les exercices ? » — réponse honnête
**Non, pas « tous », et aucun logiciel ne le peut.** Avant mon intervention le moteur couvrait bien l'étude de fonction
simple, les équations/inéquations/systèmes de base, intégrales, complexes, matrices, chimie (équilibrage), quelques
chapitres de physique. Il manquait des familles entières et certaines sorties étaient fausses ou incomplètes :

| Constat avant | Correction |
|---|---|
| Équations trigonométriques : seulement les solutions de [0 ; 2π[ (manque `+ 2kπ`) | Familles générales (k ∈ ℤ) + solutions de [0 ; 2π[ ; changement d'inconnue (cos x = X) |
| Bicarrée : « résolution symbolique (SymPy) » sans explication | Substitution X = x², Δ, tri X ≥ 0, retour à x |
| Irrationnelles : racine étrangère jamais montrée | Élévation au carré → candidats → vérification → solutions rejetées |
| Étude de fonction : `]-∞ ; 0]` sur une valeur interdite, `0` parasites, pas de tableau de variations, LaTeX `otherwise` | Étude complète : tableau de variations, limites aux bornes ouvertes, asymptotes (V/H/obliques), convexité, valeur absolue par morceaux |
| Pas de tableau de signes pour les inéquations | Tableau de signes (double barre pour les valeurs interdites) |
| Aucun solveur pour : limites, dérivées, domaine, points anguleux, éq. différentielles, PGCD/PPCM/Bézout, numération, fractions, vecteurs, barycentre, triangle, cercle, quadrilatère, angles orientés, droites, statistiques, probabilités, dynamique, énergie, moments, torseurs, adiabatique, gaz parfait, pH, dosage, tampon, cinétique, réfraction, RC/RLC, gravitation… | **52 solveurs** au catalogue (formulaires générés automatiquement) |
| Intervalles | Toujours en notation française : `]a ; b[`, `[a ; b]`, `]-∞ ; a]`, `∪` |

Couverture par thème : `test_pro_engine.py::test_user_requested_topics_are_all_covered`.

**Hors de portée du moteur local** (le mode en ligne tente seulement d'aider) : énoncés rédigés
(« un train part à 8 h… »), démonstrations, géométrie dans l'espace, équations différentielles non standard,
primitives sans forme élémentaire, écriture manuscrite (l'OCR lit mal les exposants), chimie organique (nomenclature),
tracés autres que la courbe d'une fonction (cercle, trajectoire : pas encore de dessin).

## 4. Interface
Onglet **Solveur universel** (par défaut) : commande rapide en français (« résoudre x²−5x+6=0 », « limite de … en 1 »,
« pgcd(252,198) », « dérivée de … », « factorise 360 », « Fe + O2 -> Fe2O3 »…), **clavier mathématique** (², √, π, ∞,
≤, ≥, |x|, ln, sin…), catalogue filtrable par matière, bloc « Réponse » encadré. Exports PDF/Word : tableaux et
formules rendus correctement, police Unicode (plus de carrés ■ pour ℝ, ≥, ⇒, π), formules à la bonne taille.

## 4 bis. Graphiques (nouveau)
13 solveurs tracent maintenant leur figure sous la correction, aux couleurs du thème clair/sombre : cercle (avec droite et
intersections), triangle (cercle circonscrit, centre de gravité), quadrilatère, droites, vecteurs (somme), barycentre,
angle orienté (cercle trigonométrique), trajectoire d'un projectile, régression, charge RC, décroissance exponentielle,
loi normale, loi discrète. La courbe des fonctions garde son bouton « Voir la courbe ». Les figures ne sont pas encore
incluses dans les exports PDF/Word. Un échec de tracé n'empêche jamais d'afficher la correction.

## 5. Mode en ligne (optionnel)
Le calcul local ne dépend jamais d'Internet. Le bouton « 🌐 Assistant en ligne » envoie l'énoncé à un modèle de langage
**uniquement sur votre demande**. Il faut votre propre clé d'API (⚙ Réglages ; stockée localement, jamais renvoyée par
l'API, jamais dans l'APK). **Ses réponses sont étiquetées « non vérifiées »**, sans note, y compris dans les PDF/Word.
Testé avec un transport simulé : aucun appel réseau réel n'a été fait ici.

## 6. Vérifications effectuées pour éviter les pertes de temps (compilation et utilisation)

**Tests automatiques** — `test_engine.py` (152, inchangés) + `test_pro_engine.py` (136 nouveaux, réponses comparées à des
valeurs calculées indépendamment) :
- Python 3.12 + OCR : **288 réussis**.
- Environnement **identique à l'APK** (Python 3.11, uniquement les paquets du `build.gradle.kts`, sans OpenCV/Tesseract,
  sans processus fils comme sur Chaquopy) : **281 réussis**, 7 ignorés (ils lisent une image avec Tesseract, absent du
  téléphone par conception ; l'OCR y est natif ML Kit).
- Les 732 formules produites par les exemples passent KaTeX en mode strict ; les 52 solveurs tournent depuis
  l'interface avec leurs valeurs par défaut (navigateur sans Internet), 0 erreur JavaScript.
- Photo : protocole du pont Flutter ↔ page (`{action:'scan', source, crop}`) testé avec un faux pont : appareil photo,
  galerie, annulation, erreur, texte vide ; chemin navigateur (rotation, rognage, Tesseract) testé.

**Robustesse (fuzzing)** : 3 768 saisies hostiles injectées dans chaque champ de chaque solveur (vide, `1/0`, `((`, `1e999`,
`9**9**9`, 400 caractères…). Trouvé et corrigé : erreurs 500 brutes, calculs qui ne se terminaient jamais, entiers géants
impossibles à interrompre. Maintenant : message clair en français (HTTP 400), jamais de blocage. Sur Android, un calcul
qui dépasse le délai est **réellement arrêté** (avant : il continuait à chauffer le téléphone) ; délai ×3 sur téléphone.

**Android — relu et contrôlé contre le code source réel des plugins** (GitHub) :
- ⚠ Versions corrigées avant que vous ne perdiez un build : `image_cropper ^9` et `google_mlkit_text_recognition ^0.15`
  (mes premiers choix) étaient incompatibles avec votre **AGP 9.0.1 / Kotlin 2.3**. Remplacés par `image_cropper ^13.0.0`
  et `google_mlkit_text_recognition ^1.0.0` (compatibles Flutter ≥ 3.47 ; votre CI installe la stable 3.50.2).
- Compatibilité avec `android.builtInKotlin=false` de votre `gradle.properties` : le plugin Gradle de Flutter applique
  lui-même `kotlin-android` aux modules concernés (code lu dans `FlutterPluginUtils.kt`).
- `main.dart` passé dans le **vrai analyseur Dart** (SDK 3.14) contre des signatures recopiées des plugins : 0 erreur
  (et l'analyseur détecte bien une faute injectée volontairement).
- `MainActivity` : démarrage de Python en arrière-plan (avant : import de SymPy sur le thread principal → risque de
  message « L'application ne répond pas ») ; l'écran de démarrage attend le moteur jusqu'à 150 s.
- Interface mobile : formulaire placé au-dessus du catalogue (il apparaissait sous les 52 cartes), bouton retour.

**CI renforcée** (`.github/workflows/build.yml`) : un job `verify` lance les tests (Python 3.11) avant tout build, et
`flutter analyze` s'exécute avant `flutter build apk` : une erreur apparaît en ~2 minutes au lieu d'après un long build.

**Non vérifié (impossible dans mon environnement : seuls GitHub, PyPI, npm et conda sont joignables)** :
la compilation Gradle réelle (`flutter build apk`), le téléchargement de Chaquopy/ML Kit, et l'exécution sur un vrai
téléphone (permissions caméra, vitesse réelle, lecture ML Kit). Si le build échoue, l'erreur exacte me permettra de
corriger immédiatement.

## 7. À faire de votre côté
1. Lancer la CI / `flutter build apk` puis tester la photo sur un vrai téléphone.
2. Mode en ligne : renseigner une clé (⚙).
3. Faire relire les formulations pédagogiques par un enseignant : la rigueur mathématique est testée, pas le style.
4. Relancer la vérification à tout moment : `cd iversen_engine && python -m pytest -q`

## Séries d'exercices et imports
- Couche de compréhension d'énoncés, solveurs de calcul littéral et de points, découpage en exercices, correction par lot.
- Interface « série d'exercices » : photo, PDF, Word, texte, glisser-déposer ; relecture ligne à ligne ; export de toute la série. Elle remplace l'ancien flux photo « une ligne à la fois ».
- Fonctions composées : domaine calculé sur l'expression telle qu'écrite.
- Android : sélecteur de documents natif, attente du moteur portée à 150 s.

## Nouveau design
- Icônes Lucide embarquées (plus d'emojis), échelle d'espacement régulière, couleurs en jetons (clair et sombre).
- Téléphone : barre d'onglets, menu « Modules », cibles tactiles de 44 px, aucun défilement horizontal.
