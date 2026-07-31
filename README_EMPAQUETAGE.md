# KIS Planner — App Android autonome (guide d'empaquetage)

## Ce que c'est
KIS Planner tourne désormais **entièrement sur le téléphone**, sans PC ni serveur
externe :
- Django (vues, factures PDF, HTMX...) tourne **localement** dans l'app via **Chaquopy**.
- La base de données est **SQLite** (remplace PostgreSQL), stockée dans le
  dossier privé de l'app.
- **Un seul utilisateur**, connecté automatiquement — plus d'écran de connexion.
- Une **WebView** affiche l'interface, exactement comme le PWA, mais servie
  depuis `127.0.0.1:8000` sur le téléphone lui-même.

Comme convenu : pas d'import des anciennes données PostgreSQL — l'app démarre
avec une base vide.

---

## Étape 1 — Ouvrir le projet dans Android Studio

1. Lancez **Android Studio**.
2. `File > Open...` puis sélectionnez le dossier `android_project/` (celui qui
   contient `build.gradle`, `settings.gradle`, et le dossier `app/`).
3. Laissez Android Studio faire le **Gradle Sync** (première fois : télécharge
   Gradle, le SDK Android et le plugin Chaquopy — nécessite une connexion
   Internet, ça peut prendre plusieurs minutes).

Si Android Studio vous demande d'installer un SDK/NDK manquant, acceptez —
Chaquopy a besoin du NDK pour embarquer Python.

---

## Étape 2 — Vérifier la configuration (déjà faite, à titre indicatif)

- `app/build.gradle` : plugin `com.chaquo.python` + dépendances Python
  (`django`, `whitenoise`, `reportlab`, `python-decouple`) déjà déclarées.
- `app/src/main/python/` : contient toute l'app Django (déjà préparée : SQLite,
  auto-login, fichiers statiques déjà compilés avec `collectstatic`).
- `MainActivity.kt` : démarre Django au lancement, puis charge la WebView.

Vous n'avez rien à modifier ici, sauf si vous voulez changer le nom de l'app,
l'icône, etc.

---

## Étape 3 — (Recommandé) Remplacer l'icône par une icône propre

J'ai mis une icône provisoire (agrandissement de `icon-512.png`). Pour une
icône nette et adaptative :

1. Clic droit sur `app` dans l'explorateur de projet → `New > Image Asset`.
2. Choisissez votre image source (ex. `app/src/main/python/static/images/icon-512.png`).
3. Générez — cela remplace proprement les dossiers `mipmap-*`.

---

## Étape 4 — Tester sur un téléphone/émulateur

1. Branchez un téléphone Android (mode développeur + débogage USB activé),
   ou démarrez un émulateur.
2. Cliquez sur **Run ▶** dans Android Studio.
3. Premier lancement plus lent (quelques secondes) : Django migre la base et
   crée l'utilisateur unique. Ensuite le dashboard s'affiche.

Si l'app reste bloquée sur "Démarrage de KIS Planner…", regardez le
**Logcat** dans Android Studio (filtrez par `python.stdout` ou `python.stderr`)
pour voir l'erreur Python exacte.

---

## Étape 5 — Générer l'APK final

### APK de test (non signé, à installer manuellement)
`Build > Build Bundle(s) / APK(s) > Build APK(s)`
→ l'APK se trouve dans `app/build/outputs/apk/debug/app-debug.apk`

### APK signé (pour distribution / installation propre)
`Build > Generate Signed Bundle / APK`
1. Choisissez **APK**.
2. Créez un nouveau keystore (gardez-le précieusement, il vous servira pour
   toutes les futures mises à jour de l'app).
3. Choisissez `release`.
4. L'APK signé sort dans `app/build/outputs/apk/release/`.

Vous pouvez ensuite transférer cet APK directement sur le téléphone (le
Play Store n'est pas nécessaire, vous m'avez indiqué un usage interne).

---

## Notes techniques importantes

- **Taille de l'app** : plus lourde qu'une app native classique (~50-90 Mo),
  à cause de l'interpréteur Python embarqué. C'est normal avec cette approche.
- **Démarrage** : le serveur Django met 1 à 3 secondes à démarrer à chaque
  ouverture de l'app (le temps que Python s'initialise). L'écran "Démarrage…"
  gère ça proprement.
- **Sauvegardes** : `Paramètres > Sauvegardes` copie le fichier SQLite dans
  le dossier privé de l'app. Le bouton **"Télécharger"** ouvre directement le
  sélecteur de partage natif Android (WhatsApp, Bluetooth, Drive...) — j'ai
  ajouté le pont nécessaire (`setDownloadListener` + `FileProvider`) pour que
  ça fonctionne dans la WebView. Le bloc **"Importer une sauvegarde reçue
  d'un autre appareil"** fonctionne aussi : j'ai ajouté le sélecteur de
  fichier natif (`onShowFileChooser`) requis pour que `<input type="file">`
  ouvre bien l'explorateur de fichiers Android.
- **Mot de passe de l'utilisateur unique** : `kis` / `kis-planner-2026`,
  utilisé uniquement en interne (aucun écran de connexion n'est affiché).
  Vous pouvez le changer dans `app/src/main/python/android_server.py` avant
  de compiler si vous préférez autre chose.

---

## Si le build échoue

### Erreur "Unable to load class 'org.gradle.util.VersionNumber'"
C'est l'erreur la plus probable si vous rencontrez un souci au premier Sync :
elle veut dire qu'Android Studio a choisi une version de Gradle trop récente
(9.x) pour l'ancienne version du plugin Chaquopy. **J'ai corrigé ça** dans
cette livraison :
- Android Gradle Plugin fixé à **9.1.1**
- Chaquopy fixé à **17.0.0** (compatible AGP 7.3 → 9.2, corrige ce bug)
- `gradle/wrapper/gradle-wrapper.properties` force Gradle **8.13** (satisfait
  le minimum requis par AGP 9.1/9.2, testé avec Chaquopy 17)

### Erreur "Unknown command-line option '--jvm-vendor'"
Rencontrée avec une combinaison Gradle trop ancienne (8.9) pour la fonction
"Daemon JVM criteria" utilisée par les versions récentes d'Android Studio.
Résolu en passant à **Gradle 8.13** + **AGP 9.1.1** (voir ci-dessus).

Si Android Studio vous propose de "réparer"/"régénérer" le wrapper Gradle au
premier Sync, acceptez — c'est normal, le fichier `gradle-wrapper.jar`
(binaire) n'est pas inclus dans cette archive.

Si malgré tout Android Studio insiste pour utiliser une autre version de
Gradle : `File > Settings > Build, Execution, Deployment > Build Tools >
Gradle`, et vérifiez que "Gradle JDK" et la version du wrapper correspondent
bien à ce qui est dans `gradle-wrapper.properties`.

**Note sur Kotlin** : depuis AGP 9.0, plus besoin d'appliquer le plugin
`org.jetbrains.kotlin.android` — la compilation Kotlin est intégrée
nativement à AGP. Le projet n'en a donc volontairement pas besoin.

### Autres erreurs
Le point le plus probable : Chaquopy nécessite une licence gratuite mais doit
pouvoir télécharger ses composants depuis Google Maven au premier build —
vérifiez simplement que le PC utilisé pour Android Studio a Internet.

Si une erreur Python apparaît au build (`pip install` échoue sur une librairie),
dites-moi le message exact et j'ajusterai les versions dans `app/build.gradle`.
