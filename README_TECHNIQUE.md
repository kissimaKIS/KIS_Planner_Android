# KIS Planner Android — Documentation Technique (Gérant)

Ce document détaille l'architecture interne, les mécanismes de sécurité et les procédures de maintenance de l'application **KIS Planner Android**.

## 1. Architecture Générale
L'application est une solution hybride combinant la performance native d'Android et la flexibilité de Django.

-   **Frontend Mobile** : Activité native Kotlin utilisant un `WebView` haute performance.
-   **Serveur Local** : Serveur Django 5.0.6 s'exécutant sur le téléphone via **Chaquopy**.
-   **Base de données** : SQLite 3, stockée dans le dossier privé de l'application.
-   **Communication** : L'interface web communique avec le serveur local via `127.0.0.1:8000`.

## 2. Emplacements des fichiers (Sur le téléphone)
Tous les fichiers de données sont situés dans `/data/data/com.kisplanner.app/files/` :
-   **Base de données** : `kis_planner.sqlite3`
-   **Licence** : `licence.dat` (JSON contenant la clé et l'expiration).
-   **Horloge de sécurité** : `sys_cache.bin` (Empêche la fraude par changement de date).
-   **Sauvegardes** : Dossier `backups/` (sous-dossiers `auto` et `manuel`).
-   **Médias** : Dossier `media/` (logos et documents).

## 3. Système de Licence (Logique logicielle)
Le système de protection est calqué sur votre écosystème KIS Windows.

-   **Identifiant Unique (ID)** : Basé sur le `ANDROID_ID` du téléphone. Affiché sous le format `CUV-XXXXXX`.
-   **Secret de Signature** : `KIS_SECRET_2026`.
-   **Algorithme** : SHA-256 (`machine_id + SECRET + jours + date_expiration`).
-   **Format de Clé** : `KIS-XXXX-XXXX-JOURS-AAAAMMDD`.
-   **Middleware** : Un filtre Django (`LicenceMiddleware`) bloque tout accès tant que `check_license()` est faux.

## 4. Notifications d'Arrière-plan
Les rappels sont gérés par le composant Android **WorkManager** :
-   **Classe** : `NotificationWorker.kt`.
-   **Fréquence** : Vérification toutes les 2 heures.
-   **Logique** : Le Worker Kotlin ouvre directement le fichier SQLite `kis_planner.sqlite3` en lecture seule pour extraire les rendez-vous et livraisons du jour.
-   **Interaction** : Cliquer sur une notification déclenche un `Intent` qui réveille la `MainActivity`.

## 5. Partage et Cloud
-   **WhatsApp** : Le `WebViewClient` intercepte les schémas `whatsapp://` et `wa.me` pour ouvrir l'application externe.
-   **Exports Cloud** : Le `DownloadListener` de la WebView intercepte les téléchargements de fichiers `.sqlite3` et déclenche le menu de partage natif Android (`Intent.ACTION_SEND`).

## 6. Maintenance & Build
-   **Gradle** : Utilise le plugin Chaquopy 17.0.0.
-   **Python 3.12** : Version minimale requise.
-   **Dépendances clés** : `django-decouple`, `reportlab` (PDF), `whitenoise` (statiques), `htmx`.

> [!WARNING]
> **Avertissement Sécurité** : Ne modifiez jamais manuellement le fichier `sys_cache.bin`. Toute tentative de reculer la date système pour étendre une licence sera détectée et bloquera l'accès.
