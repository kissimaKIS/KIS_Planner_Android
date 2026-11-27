# KIS Planner Android — Documentation Technique (Gérant)

Ce document détaille l'architecture interne, les mécanismes de sécurité et les procédures de maintenance de l'application **KIS Planner Android**.

## 1. Architecture Générale
L'application est une solution hybride combinant la performance native d'Android et la flexibilité de Django.

-   **Frontend Mobile** : Activité native Kotlin utilisant un `WebView` haute performance.
-   **Serveur Local** : Serveur Django 5.0.6 s'exécutant sur le téléphone via **Chaquopy**.
-   **Base de données** : SQLite 3, stockée dans le dossier privé de l'application.
-   **Communication** : L'interface web communique avec le serveur local via `127.0.0.1` sur un port aléatoire choisi à chaque démarrage (voir 4 bis).

## 2. Emplacements des fichiers (Sur le téléphone)
Tous les fichiers de données sont situés dans `/data/data/com.kisplanner.app/files/` :
-   **Base de données** : `kis_planner.sqlite3`
-   **Licence** : `licence.dat` (JSON contenant la clé et l'expiration).
-   **Horloge de sécurité** : `sys_cache.bin` (Empêche la fraude par changement de date).
-   **Sauvegardes** : Dossier `backups/` (sous-dossiers `auto` et `manuel`).
-   **Médias** : Dossier `media/` (logos et documents).

## 3. Système de Licence (Logique logicielle)
-   **Identifiant Unique (ID)** : Basé sur le `ANDROID_ID` du téléphone. Affiché sous le format `CUV-XXXXXX`.
-   **Format accepté (depuis 1.1.0)** : uniquement les clés **v4**, `KIS-V4-<TYPE>-<ED>-S<série>-<JOURS>-<AAAAMMJJ>-<SIGNATURE>`, signées en **Ed25519** par le portail KIS. L'application ne contient que la clé publique (`PUBLIC_KEYS` dans `kis_license_client.py`) : elle peut vérifier une clé, pas en fabriquer.
-   **Anciennes clés (v1 à v3)** : refusées, à l'activation comme à chaque vérification (une licence v1 déjà stockée est invalidée). Elles reposaient sur un secret partagé lisible dans l'APK. `generateur_cles_android.py` est obsolète.
-   **Contrôles** : clé liée à l'appareil, date d'expiration cohérente avec le fichier, horloge de sécurité (`sys_cache.bin`).
-   **Middleware** : `LicenceMiddleware` bloque tout accès tant que `check_license()` est faux.

## 4. Notifications d'Arrière-plan
Trois mécanismes se complètent (version 1.1.0) :
-   **Alarmes exactes** (`RappelScheduler.kt`, `AlarmManager.setExactAndAllowWhileIdle`) : une alarme par rappel (veille, X minutes avant) et un récapitulatif matinal, planifiées à chaque modification de RDV (signal Django → `KisNative.resynchroniserRappels`). Codes de requête `(id*10+k)` et `CODE_RECAP`.
-   **`RappelReceiver`** : affiche la notification et se replanifie ; relancé au redémarrage, à la mise à jour de l'app et au changement d'heure.
-   **WorkManager** (`NotificationWorker.kt`, toutes les 2 h) : filet de sécurité qui relit `kis_planner.sqlite3` en lecture seule.
-   Les RDV **reportés** comptent comme actifs (`RendezVous.STATUTS_ACTIFS`). Réglages (heures, délais) dans la table `ParametresEntreprise` (`rappel_*`).
-   Permission « alarmes et rappels » demandée sur Android 12+ ; désactiver l'optimisation batterie pour l'app sur certains téléphones.

## 4 bis. Serveur local et sécurité
-   Port **aléatoire**, jeton secret transmis par cookie (`/__bootstrap/`) ; `LocalTokenMiddleware` rejette toute requête sans jeton (comparaison `hmac.compare_digest`).
-   `DEBUG` coupé, `SECRET_KEY` propre à chaque installation, `network_security_config` (pas de trafic clair hors localhost), exclusion des bases des sauvegardes automatiques Android.
-   Sauvegardes : API de sauvegarde SQLite, contrôle d'intégrité, rétention par dossier ; chemins résolus par nom de fichier uniquement (anti traversée de répertoires) ; actions destructrices en POST.
-   Licence : résultat de `check_license()` mis en cache 60 s, invalidé si le fichier change (mtime/taille).

## 4 ter. Facturation (modèle de données)
-   `DevisFacture` (en-tête, remise, TVA, statut) + `LigneDocument` (lignes) + `Paiement` (versements) + `CompteurDocument` (dernier numéro par type et par année, incrémenté sous `select_for_update`).
-   Règles métier dans `core/services.py` (paiement, conversion, duplication, statuts automatiques) ; validation dans `core/forms.py` ; formats dans `core/formats.py` (filtre `|montant`).
-   Migration `0004` : chaque document existant reçoit une ligne unique qui reprend son total.
-   Tests : `pytest` depuis la racine du dépôt (`tests/`, base SQLite en mémoire, hors APK).

## 5. Partage et Cloud
-   **WhatsApp** : Le `WebViewClient` intercepte les schémas `whatsapp://` et `wa.me` pour ouvrir l'application externe.
-   **Exports Cloud** : Le `DownloadListener` de la WebView intercepte les téléchargements de fichiers `.sqlite3` et déclenche le menu de partage natif Android (`Intent.ACTION_SEND`).

## 6. Maintenance & Build
-   **Gradle** : Utilise le plugin Chaquopy 17.0.0.
-   **Python 3.12** : Version minimale requise.
-   **Dépendances clés** : `django-decouple`, `reportlab` (PDF), `whitenoise` (statiques), `htmx`.

> [!WARNING]
> **Avertissement Sécurité** : Ne modifiez jamais manuellement le fichier `sys_cache.bin`. Toute tentative de reculer la date système pour étendre une licence sera détectée et bloquera l'accès.
