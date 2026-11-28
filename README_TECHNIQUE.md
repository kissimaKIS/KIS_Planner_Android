# KIS Planner Android — Documentation Technique (Gérant)

Ce document détaille l'architecture interne, les mécanismes de sécurité et les procédures de maintenance de l'application **KIS Planner Android** (version 1.1.1, build 3).

## 1. Architecture Générale
L'application est une solution hybride combinant la performance native d'Android et la flexibilité de Django.

-   **Frontend Mobile** : Activité native Kotlin utilisant un `WebView` haute performance.
-   **Serveur Local** : Serveur Django 5.0.6 s'exécutant sur le téléphone via **Chaquopy**.
-   **Base de données** : SQLite 3, stockée dans le dossier privé de l'application.
-   **Communication** : L'interface web communique avec le serveur local via `127.0.0.1` sur un port aléatoire choisi à chaque démarrage (voir 4 bis).

## 2. Emplacements des fichiers (Sur le téléphone)
Tous les fichiers de données sont situés dans `/data/data/com.kisplanner.app/files/` :
-   **Base de données** : `kis_planner.sqlite3`
-   **Licence** : `licence.dat` (JSON contenant la clé et l'expiration) ; `identite.json` (nom et téléphone mémorisés pour le renouvellement).
-   **Horloge de sécurité** : `sys_cache.bin` (Empêche la fraude par changement de date).
-   **Sauvegardes** : Dossier `backups/` (sous-dossiers `auto`, `manuel`, `securite_avant_import`, `securite_avant_restauration`). **Supprimé avec l'application à la désinstallation.**
-   **Médias** : Dossier `media/` (logos et documents). Le logo est aussi copié dans la base (`ParametresEntreprise.logo_donnees`) pour survivre à une restauration.
-   **Import** : `tmp/` (fichier choisi via le sélecteur natif, supprimé après import).

## 3. Système de Licence (Logique logicielle)
-   **Identifiant Unique (ID)** : Basé sur le `ANDROID_ID` du téléphone. Affiché sous le format `CUV-XXXXXX`.
-   **Format accepté (depuis 1.1.0)** : uniquement les clés **v4**, `KIS-V4-<TYPE>-<ED>-S<série>-<JOURS>-<AAAAMMJJ>-<SIGNATURE>`, signées en **Ed25519** par le portail KIS. L'application ne contient que la clé publique (`PUBLIC_KEYS` dans `kis_license_client.py`) : elle peut vérifier une clé, pas en fabriquer.
-   **Anciennes clés (v1 à v3)** : refusées, à l'activation comme à chaque vérification. `generateur_cles_android.py` est obsolète.
-   **Affichage** : « Permanente » si JOURS ≥ 9999 ou type PER, sinon « Commerciale ». Le champ JOURS est la durée facturée, pas le temps restant : les jours restants viennent de l'échéance.
-   **Renouvellement** : `licence_utils.renouveler()` redemande la clé au portail avec l'identité mémorisée ; la licence n'est remplacée que par une clé plus lointaine.
-   **Contrôles** : clé liée à l'appareil, date d'expiration cohérente avec le fichier, horloge de sécurité (`sys_cache.bin`).
-   **Middleware** : `LicenceMiddleware` bloque tout accès tant que `check_license()` est faux.

## 4. Notifications d'Arrière-plan
Trois mécanismes se complètent :
-   **Alarmes exactes** (`RappelScheduler.kt`, `AlarmManager.setExactAndAllowWhileIdle`) : une alarme par rappel (veille à 18 h, X minutes avant) et un récapitulatif matinal, planifiées à chaque modification de RDV (signal Django → `KisNative.resynchroniserRappels`). Codes de requête `(id*10+k)` et `CODE_RECAP`.
-   **`RappelReceiver`** : affiche la notification et se replanifie ; relancé au redémarrage, à la mise à jour de l'app et au changement d'heure.
-   **WorkManager** (`NotificationWorker.kt`, toutes les 2 h) : filet de sécurité qui relit `kis_planner.sqlite3` en lecture seule.
-   Les RDV **reportés** comptent comme actifs (`RendezVous.STATUTS_ACTIFS`). Réglages dans `ParametresEntreprise` (`rappel_veille`, `rappel_avant_1` = 60, `rappel_avant_2` = 15, `rappel_recap_heure` = 07:30).
-   Permissions : `POST_NOTIFICATIONS`, `SCHEDULE_EXACT_ALARM` (≤ Android 12), `USE_EXACT_ALARM`, `RECEIVE_BOOT_COMPLETED`. La page Paramètres affiche un **diagnostic** (notifications, alarmes exactes, optimisation batterie) avec un bouton de correction par cas.
-   **Rappel au client** : `services.message_rappel_rdv` produit le texte WhatsApp (modèle `ParametresEntreprise.modele_rappel_client`, variables `{client}` `{titre}` `{date}` `{heure}` `{adresse}` `{technicien}` `{entreprise}`) ; lien `wa.me` sur la fiche du RDV.

## 4 bis. Serveur local et sécurité
-   Port **aléatoire**, jeton secret transmis par cookie (`/__bootstrap/`) ; `LocalTokenMiddleware` rejette toute requête sans jeton (comparaison `hmac.compare_digest`).
-   `DEBUG` coupé, `SECRET_KEY` propre à chaque installation, `network_security_config` (pas de trafic clair hors localhost). `backup_rules.xml` / `data_extraction_rules.xml` : exclusion des bases des sauvegardes automatiques Android (le domaine `cache` n'est pas valide dans `backup_rules.xml` : il bloquait le build release via lint).
-   **Code PIN optionnel** (`VerrouPinMiddleware`, après `AutoLoginMiddleware`) : empreinte `make_password` dans `ParametresEntreprise.code_pin_hash` ; session verrouillée si aucune activité depuis 300 s ; 5 essais puis pause de 30 s ; requêtes HTMX verrouillées → `HX-Redirect: /verrou/`. L'écran `/verrou/` doit rendre `content` ET `login_content` (l'utilisateur est toujours connecté automatiquement).
-   Sauvegardes : API de sauvegarde SQLite, contrôle d'intégrité (en-tête `SQLite format 3` + `PRAGMA integrity_check` + tables requises), rétention par dossier ; chemins résolus par nom de fichier uniquement (anti traversée de répertoires) ; actions destructrices en POST.
-   **Restauration** : la base entière est remplacée, **y compris la table des sessions** : après `_appliquer_base`, la vue appelle `request.session.cycle_key()` (sinon `SessionInterrupted` → « Bad Request (400) » alors que la restauration a réussi). Le cache des réglages est vidé et le fichier du logo recréé (`ParametresEntreprise.reparer_logo`).
-   **Import** : le sélecteur natif (`KisNative.choisirSauvegarde`) copie le fichier dans `tmp/` puis la page POSTe son nom (`importer_sauvegarde_locale`, nom validé par expression régulière) ; l'ancien formulaire multipart reste en secours. Le contrôle porte sur le contenu, jamais sur l'extension.
-   Licence : résultat de `check_license()` mis en cache 60 s, invalidé si le fichier change (mtime/taille).

## 4 ter. Facturation (modèle de données)
-   `DevisFacture` (en-tête, remise, TVA, statut) + `LigneDocument` (lignes) + `Paiement` (versements) + `CompteurDocument` (dernier numéro par type et par année, incrémenté sous `select_for_update`). Types : devis (`DEVIS`), facture (`FACT`), **avoir** (`AV`).
-   **Avoirs** : `services.creer_avoir` (brouillon, lignes copiées, `document_origine` = la facture) et `services.emettre_avoir` (contrôle du plafond : TTC facture − avoirs déjà émis). `solde_restant = TTC − paiements − avoirs émis`. Si l'avoir couvre tout : facture `annulee` (rien payé) ou `payee` (paiements existants). Statistiques : revenu net des avoirs émis dans le mois (`_avoirs_du_mois`).
-   Règles métier dans `core/services.py` ; validation dans `core/forms.py` ; formats dans `core/formats.py` (filtre `|montant`). Le message WhatsApp d'un document : `services.message_document`.
-   Agenda : `core/agenda.py` (conflits d'horaire d'un technicien), appelé à la création **et** à la modification d'un RDV.
-   Paramètres lus souvent (`decimales`, `validite_devis_jours`, `livraisons_actives`, `code_pin_hash`) : `ParametresEntreprise.valeurs_courantes()`, cache 5 s vidé à chaque `save()`.
-   Migrations : `0004` (lignes/paiements), `0005` (copie du logo), `0006` (modèle de rappel client), `0007` (code PIN), `0008` (type avoir).
-   Tests : `pytest` depuis la racine du dépôt (`tests/`, base SQLite en mémoire, hors APK) et `tests_licence/`. `tests/test_restauration_e2e.py` lance un vrai serveur sur une base fichier (la restauration ne se teste pas en mémoire).

## 5. Partage et Cloud
-   **WhatsApp** : Le `WebViewClient` intercepte les schémas `whatsapp://` et `wa.me` pour ouvrir l'application externe. Pour un PDF de facture, le lien de téléchargement porte `?wa=<numéro>&txt=<message>` : `MainActivity.telechargerEtPartager` ouvre alors WhatsApp (`com.whatsapp` ou `com.whatsapp.w4b`) directement sur la conversation (extra `jid`) avec le PDF joint.
-   **Contacts** : `PontNatif.choisirContact()` utilise `Intent.ACTION_PICK` (accès temporaire au contact choisi, aucune permission `READ_CONTACTS`).
-   **Exports Cloud** : Le `DownloadListener` de la WebView intercepte les téléchargements de fichiers `.sqlite3` et déclenche le menu de partage natif Android (`Intent.ACTION_SEND`, FileProvider `sauvegardes_partagees/`).

## 6. Maintenance & Build
-   **Gradle** : Utilise le plugin Chaquopy 17.0.0, Android Gradle Plugin 9.3.2.
-   **Python 3.12** : Version minimale requise.
-   **Dépendances clés** : `django-decouple`, `reportlab` (PDF), `whitenoise` (statiques), `htmx`.
-   **Version** : `APP_VERSION` / `APP_BUILD` dans `settings.py` doivent égaler `versionName` / `versionCode` de `app/build.gradle` (vérifié par `tests/test_version.py`).
-   **Release** : le dossier `release/` (APK) est ignoré par git. Un build release exécute lint : une erreur fatale (ex. règle de sauvegarde invalide) l'interrompt.

> [!WARNING]
> **Avertissement Sécurité** : Ne modifiez jamais manuellement le fichier `sys_cache.bin`. Toute tentative de reculer la date système pour étendre une licence sera détectée et bloquera l'accès.
