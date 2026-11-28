package com.kisplanner.app

import android.Manifest
import android.app.AlarmManager
import android.annotation.SuppressLint
import android.app.NotificationChannel
import android.app.NotificationManager
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.PowerManager
import android.provider.Settings
import android.util.Log
import android.view.View
import android.webkit.CookieManager
import android.webkit.JavascriptInterface
import android.webkit.MimeTypeMap
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.TextView
import android.widget.Toast
import androidx.activity.OnBackPressedCallback
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import androidx.core.content.FileProvider
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import com.chaquo.python.PyException
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import java.io.File
import java.io.FileOutputStream
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLDecoder
import java.util.concurrent.TimeUnit
import org.json.JSONObject

class MainActivity : AppCompatActivity() {

    private lateinit var webView: WebView
    private lateinit var statutTexte: TextView

    private val TAG = "KisPlanner"

    /** Chemin local à ouvrir une fois le serveur prêt (ex. "/rdv/12/", depuis une notification). */
    private var cheminAOuvrir: String = "/"

    private var doubleBackToExitPressedOnce = false

    // --- Sélecteur de fichier pour le formulaire "Importer une sauvegarde" ---
    private var fileChooserCallback: ValueCallback<Array<Uri>>? = null
    private val fileChooserLauncher = registerForActivityResult(
        ActivityResultContracts.StartActivityForResult()
    ) { result ->
        val data = result.data
        val uris: Array<Uri>? = if (result.resultCode == RESULT_OK && data?.data != null) {
            arrayOf(data.data!!)
        } else null
        fileChooserCallback?.onReceiveValue(uris)
        fileChooserCallback = null
    }

    // --- Choix d'un contact du répertoire (formulaires client / technicien) ---
    // ACTION_PICK sur les numéros : Android donne un accès temporaire à la ligne choisie, aucune
    // permission « Contacts » n'est nécessaire, et l'application ne voit que le contact sélectionné.
    private val contactLauncher = registerForActivityResult(
        ActivityResultContracts.StartActivityForResult()
    ) { result ->
        val uri = result.data?.data
        if (result.resultCode != RESULT_OK || uri == null) return@registerForActivityResult
        try {
            contentResolver.query(
                uri,
                arrayOf(
                    android.provider.ContactsContract.CommonDataKinds.Phone.DISPLAY_NAME,
                    android.provider.ContactsContract.CommonDataKinds.Phone.NUMBER
                ),
                null, null, null
            )?.use { curseur ->
                if (curseur.moveToFirst()) {
                    val nom = curseur.getString(0).orEmpty()
                    val numero = curseur.getString(1).orEmpty()
                    // JSONObject.quote échappe correctement les guillemets et retours à la ligne.
                    webView.evaluateJavascript(
                        "window.kisContactChoisi && window.kisContactChoisi(" +
                            JSONObject.quote(nom) + "," + JSONObject.quote(numero) + ")", null
                    )
                }
            }
        } catch (e: Exception) {
            Log.e(TAG, "Lecture du contact impossible", e)
            Toast.makeText(this, "Contact illisible", Toast.LENGTH_SHORT).show()
        }
    }

    // --- Restauration : l'application copie elle-même le fichier choisi dans son dossier tmp, puis le
    // serveur local l'importe. La WebView n'a plus à téléverser le fichier (échecs « 400 » constatés
    // avec des fichiers reçus par WhatsApp/Bluetooth). Le contrôle du contenu reste fait par le serveur.
    private val sauvegardeLauncher = registerForActivityResult(
        ActivityResultContracts.StartActivityForResult()
    ) { result ->
        val uri = result.data?.data
        if (result.resultCode != RESULT_OK || uri == null) return@registerForActivityResult
        Toast.makeText(this, "Lecture de la sauvegarde…", Toast.LENGTH_SHORT).show()
        Thread {
            try {
                val dossier = File(filesDir, "tmp")
                dossier.mkdirs()
                val nom = "import_android_" +
                    java.text.SimpleDateFormat("yyyyMMdd_HHmmss", java.util.Locale.US).format(java.util.Date()) +
                    ".sqlite3"
                val flux = contentResolver.openInputStream(uri)
                    ?: throw java.io.IOException("Fichier illisible")
                flux.use { entree -> FileOutputStream(File(dossier, nom)).use { sortie -> entree.copyTo(sortie) } }
                runOnUiThread {
                    webView.evaluateJavascript(
                        "window.kisSauvegardeChoisie && window.kisSauvegardeChoisie(" + JSONObject.quote(nom) + ")", null
                    )
                }
            } catch (e: Exception) {
                Log.e(TAG, "Copie de la sauvegarde impossible", e)
                runOnUiThread {
                    Toast.makeText(this, "Impossible de lire ce fichier : ${e.message}", Toast.LENGTH_LONG).show()
                }
            }
        }.start()
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)

        webView = findViewById(R.id.webview)
        statutTexte = findViewById(R.id.statut_demarrage)

        cheminAOuvrir = lireCheminDemande(intent)

        configurerWebView()
        configurerRetour()
        demarrerDjangoPuisCharger()
        initNotifications()
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        cheminAOuvrir = lireCheminDemande(intent)
        // Si le serveur tourne déjà, on ouvre directement la page demandée.
        if (ServeurLocal.demarre && webView.visibility == View.VISIBLE) {
            webView.loadUrl(ServeurLocal.urlBootstrap(cheminAOuvrir))
        }
    }

    /** Chemin local transmis par une notification ; tout ce qui n'est pas un chemin local est ignoré. */
    private fun lireCheminDemande(intent: Intent?): String {
        val chemin = intent?.getStringExtra(EXTRA_OUVRIR) ?: return "/"
        return if (chemin.startsWith("/") && !chemin.startsWith("//")) chemin else "/"
    }

    private fun initNotifications() {
        Notifications.creerCanaux(this)
        demanderPermissionNotification()
        planifierNotificationsArrierePlan()
        // Recalcule les alarmes de rappel (hors thread principal : lecture SQLite)
        Thread { RappelScheduler.planifier(applicationContext) }.start()
    }

    private fun demanderPermissionNotification() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            if (ContextCompat.checkSelfPermission(this, Manifest.permission.POST_NOTIFICATIONS) !=
                PackageManager.PERMISSION_GRANTED
            ) {
                registerForActivityResult(ActivityResultContracts.RequestPermission()) {}.launch(
                    Manifest.permission.POST_NOTIFICATIONS
                )
            }
        }
    }

    /** Filet de sécurité : toutes les 3 h, WorkManager recalcule les alarmes (voir NotificationWorker). */
    private fun planifierNotificationsArrierePlan() {
        val workRequest = PeriodicWorkRequestBuilder<NotificationWorker>(3, TimeUnit.HOURS)
            .setInitialDelay(15, TimeUnit.MINUTES)
            .build()

        // UPDATE : remplace l'ancienne planification (toutes les 2 h, qui notifiait en boucle).
        WorkManager.getInstance(this).enqueueUniquePeriodicWork(
            "NotificationCheck",
            ExistingPeriodicWorkPolicy.UPDATE,
            workRequest
        )
    }

    @SuppressLint("SetJavaScriptEnabled")
    private fun configurerWebView() {
        webView.settings.javaScriptEnabled = true
        webView.addJavascriptInterface(PontNatif(), "KisNative")
        webView.settings.domStorageEnabled = true
        webView.settings.databaseEnabled = true
        webView.settings.allowFileAccess = false
        webView.settings.allowContentAccess = false
        webView.webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(view: WebView, url: String): Boolean {
                if (url.startsWith("whatsapp://") || url.startsWith("https://wa.me") || url.contains("whatsapp.com")) {
                    try {
                        val intent = Intent(Intent.ACTION_VIEW, Uri.parse(url))
                        startActivity(intent)
                        return true
                    } catch (e: Exception) {
                        Toast.makeText(this@MainActivity, "WhatsApp non installé", Toast.LENGTH_SHORT).show()
                        return true
                    }
                }

                if (url.startsWith("tel:")) {
                    try {
                        val intent = Intent(Intent.ACTION_DIAL, Uri.parse(url))
                        startActivity(intent)
                        return true
                    } catch (e: Exception) {
                        Toast.makeText(this@MainActivity, "Erreur lors de l'appel", Toast.LENGTH_SHORT).show()
                        return true
                    }
                }
                return false
            }

            override fun onReceivedError(
                view: WebView,
                errorCode: Int,
                description: String,
                failingUrl: String
            ) {
                // Si l'erreur concerne le serveur local, on retente le chargement
                if (ServeurLocal.port != 0 && failingUrl.startsWith(ServeurLocal.url)) {
                    Handler(Looper.getMainLooper()).postDelayed({
                        webView.loadUrl(ServeurLocal.urlBootstrap(cheminAOuvrir))
                    }, 2000)
                }
            }
        }

        // Ouvre le sélecteur de fichier natif pour <input type="file"> (import de sauvegarde)
        webView.webChromeClient = object : WebChromeClient() {
            override fun onShowFileChooser(
                view: WebView,
                filePathCallback: ValueCallback<Array<Uri>>,
                fileChooserParams: FileChooserParams
            ): Boolean {
                fileChooserCallback = filePathCallback
                val intent = Intent(Intent.ACTION_GET_CONTENT).apply {
                    type = "*/*"
                    addCategory(Intent.CATEGORY_OPENABLE)
                }
                return try {
                    fileChooserLauncher.launch(Intent.createChooser(intent, "Choisir un fichier"))
                    true
                } catch (e: Exception) {
                    fileChooserCallback = null
                    false
                }
            }
        }

        // Intercepte les téléchargements (ex: "Télécharger" une sauvegarde) pour les partager
        // via le sélecteur natif Android (WhatsApp, Bluetooth, Drive, etc.)
        webView.setDownloadListener { url, _, contentDisposition, mimetype, _ ->
            telechargerEtPartager(url, contentDisposition, mimetype)
        }
    }

    private fun telechargerEtPartager(url: String, contentDisposition: String?, mimetype: String?) {
        Toast.makeText(this, "Préparation du fichier…", Toast.LENGTH_SHORT).show()

        Thread {
            try {
                val nomFichier = extraireNomFichier(contentDisposition, mimetype)
                val dossierPartage = File(cacheDir, "sauvegardes_partagees")
                dossierPartage.mkdirs()
                val fichierDestination = File(dossierPartage, nomFichier)

                val connexion = URL(url).openConnection() as HttpURLConnection
                connexion.connectTimeout = 5000
                // Le serveur exige le cookie d'accès de la WebView.
                CookieManager.getInstance().getCookie(url)?.let { connexion.setRequestProperty("Cookie", it) }
                connexion.inputStream.use { entree ->
                    FileOutputStream(fichierDestination).use { sortie ->
                        entree.copyTo(sortie)
                    }
                }
                connexion.disconnect()

                val uriPartage = FileProvider.getUriForFile(
                    this@MainActivity,
                    "com.kisplanner.app.fileprovider",
                    fichierDestination
                )

                // Un PDF de facture téléchargé avec ?wa=<numéro> s'ouvre directement dans WhatsApp,
                // fichier déjà joint et message prêt : un seul geste au lieu de deux messages.
                val demande = Uri.parse(url)
                val numeroWa = demande.getQueryParameter("wa")?.filter { it.isDigit() }.orEmpty()
                val texteWa = demande.getQueryParameter("txt").orEmpty()
                val estPdf = mimetype == "application/pdf" || nomFichier.endsWith(".pdf", ignoreCase = true)

                runOnUiThread {
                    val intentPartage = Intent(Intent.ACTION_SEND).apply {
                        type = mimetype ?: "application/octet-stream"
                        putExtra(Intent.EXTRA_STREAM, uriPartage)
                        if (texteWa.isNotEmpty()) putExtra(Intent.EXTRA_TEXT, texteWa)
                        addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                    }
                    if (estPdf && ouvrirDansWhatsApp(intentPartage, numeroWa)) return@runOnUiThread
                    val titre = if (estPdf) "Partager le document" else "Partager la sauvegarde"
                    startActivity(Intent.createChooser(intentPartage, titre))
                }
            } catch (e: Exception) {
                Log.e(TAG, "Erreur de téléchargement", e)
                runOnUiThread {
                    Toast.makeText(
                        this@MainActivity,
                        "Impossible de préparer le fichier : ${e.message}",
                        Toast.LENGTH_LONG
                    ).show()
                }
            }
        }.start()
    }

    /**
     * Ouvre WhatsApp (ou WhatsApp Business) avec le fichier joint. Avec un numéro, la conversation
     * du client s'ouvre directement ; si cette option n'est pas reconnue, WhatsApp propose ses contacts.
     * Retourne false si aucun des deux n'est installé (l'appelant affiche alors le sélecteur normal).
     */
    private fun ouvrirDansWhatsApp(intentPartage: Intent, numero: String): Boolean {
        for (paquet in listOf("com.whatsapp", "com.whatsapp.w4b")) {
            try {
                val intent = Intent(intentPartage).setPackage(paquet)
                if (numero.isNotEmpty()) intent.putExtra("jid", "$numero@s.whatsapp.net")
                startActivity(intent)
                return true
            } catch (e: android.content.ActivityNotFoundException) {
                // essayer l'autre application
            }
        }
        return false
    }

    private fun extraireNomFichier(contentDisposition: String?, mimetype: String?): String {
        val regex = Regex("filename=\"?([^\"]+)\"?")
        val trouve = contentDisposition?.let { regex.find(it)?.groupValues?.get(1) }
        if (!trouve.isNullOrBlank()) {
            return try { URLDecoder.decode(trouve, "UTF-8") } catch (e: Exception) { trouve }
        }
        val extension = mimetype?.let { MimeTypeMap.getSingleton().getExtensionFromMimeType(it) }
        return "sauvegarde_kis_planner." + (extension ?: "sqlite3")
    }

    private fun demarrerDjangoPuisCharger() {
        statutTexte.text = getString(R.string.demarrage_en_cours)

        Thread {
            try {
                if (!ServeurLocal.demarre) {
                    if (!Python.isStarted()) {
                        Python.start(AndroidPlatform(this))
                    }
                    val python = Python.getInstance()
                    val module = python.getModule("android_server")

                    // Dossier privé et inscriptible de l'app (survit aux mises à jour)
                    val dataDir = filesDir.absolutePath
                    val androidId = Settings.Secure.getString(contentResolver, Settings.Secure.ANDROID_ID) ?: "unknown"

                    ServeurLocal.port = ServeurLocal.trouverPortLibre()
                    module.callAttr("start", dataDir, androidId, ServeurLocal.port, ServeurLocal.jeton)
                    ServeurLocal.demarre = true
                }

                attendreServeurPuisCharger()
            } catch (e: PyException) {
                afficherErreur("Erreur Python : ${e.message}")
            } catch (e: Exception) {
                afficherErreur("Erreur au démarrage : ${e.message}")
            }
        }.start()
    }

    /** Le serveur Django met une seconde ou deux à démarrer : on sonde avant de charger la WebView. */
    private fun attendreServeurPuisCharger() {
        var pret = false
        var tentatives = 0

        while (!pret && tentatives < 120) {
            try {
                val connexion = URL(ServeurLocal.url).openConnection() as HttpURLConnection
                connexion.connectTimeout = 500
                connexion.requestMethod = "GET"
                // 403 = le serveur répond (il refuse simplement les requêtes sans jeton).
                pret = connexion.responseCode in 200..499
                connexion.disconnect()
            } catch (e: Exception) {
                pret = false
            }
            if (!pret) {
                Thread.sleep(250)
                tentatives++
            }
        }

        runOnUiThread {
            if (pret) {
                statutTexte.visibility = View.GONE
                webView.visibility = View.VISIBLE
                webView.loadUrl(ServeurLocal.urlBootstrap(cheminAOuvrir))
            } else {
                afficherErreur(getString(R.string.erreur_demarrage))
            }
        }
    }

    private fun afficherErreur(message: String) {
        runOnUiThread {
            statutTexte.text = message
        }
    }

    private fun configurerRetour() {
        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() {
                gererRetour()
            }
        })
    }

    private fun gererRetour() {
        val urlCourante = webView.url ?: ""
        val chemin = Uri.parse(urlCourante).path ?: "/"

        // Pages d'accueil : Retour demande à quitter au lieu de remonter l'historique
        val estSurAccueil = chemin == "/" || chemin == "/dashboard/" || chemin == "/connexion/"

        // Si on est sur "Créer client" et qu'on vient du flux RDV, Retour ramène au RDV
        if (chemin.startsWith("/clients/creer/") && urlCourante.contains("source=rdv")) {
            webView.loadUrl(ServeurLocal.url + "rdv/creer/")
            return
        }

        if (webView.canGoBack() && !estSurAccueil) {
            webView.goBack()
        } else {
            if (doubleBackToExitPressedOnce) {
                finish()
                return
            }

            doubleBackToExitPressedOnce = true
            Toast.makeText(this, "Appuyez à nouveau pour quitter", Toast.LENGTH_SHORT).show()

            Handler(Looper.getMainLooper()).postDelayed({
                doubleBackToExitPressedOnce = false
            }, 2000)
        }
    }

    /**
     * Fonctions Android appelables depuis les pages de l'application (window.KisNative).
     * Exposé uniquement à la WebView, qui ne charge que le serveur local protégé par jeton.
     */
    inner class PontNatif {
        /** État des conditions nécessaires à des rappels fiables, en JSON. */
        @JavascriptInterface
        fun etatRappels(): String {
            val notifications = NotificationManagerCompat.from(this@MainActivity).areNotificationsEnabled()
            val alarmes = getSystemService(Context.ALARM_SERVICE) as AlarmManager
            val exactes = Build.VERSION.SDK_INT < Build.VERSION_CODES.S || alarmes.canScheduleExactAlarms()
            val energie = getSystemService(Context.POWER_SERVICE) as PowerManager
            val batterieLibre = energie.isIgnoringBatteryOptimizations(packageName)
            return JSONObject()
                .put("notifications", notifications)
                .put("alarmesExactes", exactes)
                .put("batterieLibre", batterieLibre)
                .toString()
        }

        /** Ouvre le sélecteur de fichiers ; la sauvegarde choisie est copiée puis importée par le serveur. */
        @JavascriptInterface
        fun choisirSauvegarde() {
            runOnUiThread {
                try {
                    sauvegardeLauncher.launch(
                        Intent.createChooser(
                            Intent(Intent.ACTION_GET_CONTENT).apply {
                                type = "*/*"
                                addCategory(Intent.CATEGORY_OPENABLE)
                            },
                            "Choisir la sauvegarde"
                        )
                    )
                } catch (e: Exception) {
                    Toast.makeText(this@MainActivity, "Sélecteur de fichiers indisponible", Toast.LENGTH_SHORT).show()
                }
            }
        }

        /** Ouvre le répertoire du téléphone ; le résultat revient par window.kisContactChoisi(nom, numero). */
        @JavascriptInterface
        fun choisirContact() {
            runOnUiThread {
                try {
                    contactLauncher.launch(
                        Intent(Intent.ACTION_PICK, android.provider.ContactsContract.CommonDataKinds.Phone.CONTENT_URI)
                    )
                } catch (e: Exception) {
                    Toast.makeText(this@MainActivity, "Répertoire indisponible", Toast.LENGTH_SHORT).show()
                }
            }
        }

        @JavascriptInterface
        fun ouvrirReglagesNotifications() = lancerReglage {
            Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(Settings.EXTRA_APP_PACKAGE, packageName)
        }

        @JavascriptInterface
        fun ouvrirAlarmesExactes() = lancerReglage {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
                Intent(Settings.ACTION_REQUEST_SCHEDULE_EXACT_ALARM, Uri.parse("package:$packageName"))
            } else null
        }

        @JavascriptInterface
        fun demanderExclusionBatterie() = lancerReglage {
            Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, Uri.parse("package:$packageName"))
        }

        private fun lancerReglage(construire: () -> Intent?) {
            runOnUiThread {
                try {
                    construire()?.let { startActivity(it) }
                } catch (e: Exception) {
                    Toast.makeText(this@MainActivity, "Réglage indisponible sur ce téléphone", Toast.LENGTH_SHORT).show()
                }
            }
        }
    }

    companion object {
        /** Extra d'Intent : chemin local à ouvrir (ex. "/rdv/12/"). */
        const val EXTRA_OUVRIR = "kis_ouvrir_chemin"
    }
}
