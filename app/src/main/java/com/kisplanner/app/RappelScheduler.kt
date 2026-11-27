package com.kisplanner.app

import android.app.AlarmManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.database.sqlite.SQLiteDatabase
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.util.Log
import java.io.File
import java.text.SimpleDateFormat
import java.util.Calendar
import java.util.Date
import java.util.Locale
import java.util.TimeZone

/**
 * Planifie les rappels de rendez-vous avec AlarmManager (alarmes exactes, actives même en veille).
 *
 * Contrairement à un travail périodique WorkManager (déclenchement approximatif, retardé par
 * l'économie d'énergie), chaque rappel a son heure précise. Les alarmes sont recalculées :
 *  - par Python (core.signals -> android_bridge) dès qu'un RDV, un client ou un réglage change ;
 *  - au démarrage de l'application, au redémarrage du téléphone et après une mise à jour ;
 *  - par NotificationWorker, en filet de sécurité.
 *
 * La base SQLite est lue directement (lecture seule) : le serveur Django n'a pas besoin de tourner.
 * Les dates y sont stockées en UTC sous la forme "yyyy-MM-dd HH:mm:ss[.ffffff]" (voir le test
 * test_format_des_dates_stockees_est_celui_attendu_par_kotlin).
 */
object RappelScheduler {
    const val ACTION = "com.kisplanner.app.RAPPEL"
    const val EXTRA_TYPE = "type"
    const val EXTRA_TITRE = "titre"
    const val EXTRA_TEXTE = "texte"
    const val EXTRA_RDV_ID = "rdv_id"
    const val EXTRA_TEL = "tel"

    private const val TAG = "KisRappels"
    private const val PREFS = "kis_rappels"
    private const val CLE_CODES = "codes"
    private const val CODE_RECAP = 900_000_001
    private const val HORIZON_JOURS = 14
    private const val JOUR_MS = 86_400_000L

    private class Reglages(val veille: Boolean, val avant1: Int, val avant2: Int, val recap: String)

    private fun formatUtc() = SimpleDateFormat("yyyy-MM-dd HH:mm:ss", Locale.US).apply {
        timeZone = TimeZone.getTimeZone("UTC")
    }

    private fun ouvrirBase(ctx: Context): SQLiteDatabase? {
        val fichier = File(ctx.filesDir, "kis_planner.sqlite3")
        if (!fichier.exists()) return null
        return SQLiteDatabase.openDatabase(fichier.absolutePath, null, SQLiteDatabase.OPEN_READONLY)
    }

    /** Recalcule toutes les alarmes. Appelable depuis n'importe quel thread. */
    @JvmStatic
    fun planifier(context: Context) {
        val ctx = context.applicationContext
        synchronized(this) {
            var db: SQLiteDatabase? = null
            try {
                val anciens = lireCodes(ctx)
                val nouveaux = HashSet<Int>()
                val am = ctx.getSystemService(Context.ALARM_SERVICE) as AlarmManager

                db = ouvrirBase(ctx)
                if (db != null) {
                    val reglages = lireReglages(db)
                    planifierRendezVous(ctx, db, am, reglages, nouveaux)
                    planifierRecap(ctx, am, reglages, nouveaux)
                }

                // On n'annule qu'après avoir programmé : une erreur ne laisse jamais sans alarme.
                for (code in anciens) if (code !in nouveaux) annuler(ctx, am, code)
                sauverCodes(ctx, nouveaux)
            } catch (e: Exception) {
                Log.e(TAG, "Planification des rappels impossible", e)
            } finally {
                db?.close()
            }
        }
    }

    // ── Lecture des données ───────────────────────────────────────────────

    private fun lireReglages(db: SQLiteDatabase): Reglages {
        try {
            db.rawQuery(
                "SELECT rappel_veille, rappel_avant_1, rappel_avant_2, rappel_recap_heure " +
                    "FROM core_parametresentreprise WHERE id = 1", null
            ).use { c ->
                if (c.moveToFirst()) {
                    return Reglages(c.getInt(0) != 0, c.getInt(1), c.getInt(2), c.getString(3) ?: "")
                }
            }
        } catch (e: Exception) {
            // Base pas encore migrée (mise à jour juste installée) : valeurs par défaut.
        }
        return Reglages(true, 60, 15, "07:30")
    }

    private fun planifierRendezVous(
        ctx: Context, db: SQLiteDatabase, am: AlarmManager, r: Reglages, codes: MutableSet<Int>
    ) {
        val fmt = formatUtc()
        val maintenant = System.currentTimeMillis()
        val heure = SimpleDateFormat("HH:mm", Locale.FRANCE)

        db.rawQuery(
            "SELECT r.id, r.titre, r.date_debut, c.nom, c.prenom, c.telephone " +
                "FROM core_rendezvous r JOIN core_client c ON c.id = r.client_id " +
                "WHERE r.statut IN ('planifie', 'en_cours', 'reporte') " +
                "AND r.date_debut >= ? AND r.date_debut <= ? ORDER BY r.date_debut",
            arrayOf(fmt.format(Date(maintenant)), fmt.format(Date(maintenant + HORIZON_JOURS * JOUR_MS)))
        ).use { c ->
            while (c.moveToNext()) {
                val id = c.getLong(0)
                val titre = c.getString(1) ?: "Rendez-vous"
                val debut = parserUtc(c.getString(2)) ?: continue
                val client = "${c.getString(4) ?: ""} ${c.getString(3) ?: ""}".trim()
                val tel = c.getString(5)
                val hhmm = heure.format(Date(debut))
                val resume = if (client.isEmpty()) titre else "$titre — $client"

                val delais = LinkedHashSet<Int>()
                if (r.avant1 > 0) delais.add(r.avant1)
                if (r.avant2 > 0) delais.add(r.avant2)

                var k = 1
                for (minutes in delais) {
                    val quand = debut - minutes * 60_000L
                    if (quand > maintenant + 5_000) {
                        programmer(ctx, am, (id * 10 + k).toInt(), quand,
                            bundleRdv("Rendez-vous ${libelleDelai(minutes)}", "$hhmm : $resume", id, tel))
                        codes.add((id * 10 + k).toInt())
                    }
                    k++
                }

                if (r.veille) {
                    val quand = veilleA18h(debut)
                    if (quand > maintenant + 5_000) {
                        val code = (id * 10 + 9).toInt()
                        programmer(ctx, am, code, quand, bundleRdv("Rendez-vous demain", "$hhmm : $resume", id, tel))
                        codes.add(code)
                    }
                }
            }
        }
    }

    private fun planifierRecap(ctx: Context, am: AlarmManager, r: Reglages, codes: MutableSet<Int>) {
        val m = Regex("^([01]\\d|2[0-3]):([0-5]\\d)$").find(r.recap) ?: return
        val cal = Calendar.getInstance().apply {
            set(Calendar.HOUR_OF_DAY, m.groupValues[1].toInt())
            set(Calendar.MINUTE, m.groupValues[2].toInt())
            set(Calendar.SECOND, 0)
            set(Calendar.MILLISECOND, 0)
        }
        if (cal.timeInMillis <= System.currentTimeMillis() + 1_000) cal.add(Calendar.DAY_OF_YEAR, 1)
        val extras = Bundle().apply { putString(EXTRA_TYPE, "recap") }
        programmer(ctx, am, CODE_RECAP, cal.timeInMillis, extras)
        codes.add(CODE_RECAP)
    }

    private fun bundleRdv(titre: String, texte: String, rdvId: Long, tel: String?) = Bundle().apply {
        putString(EXTRA_TYPE, "rdv")
        putString(EXTRA_TITRE, titre)
        putString(EXTRA_TEXTE, texte)
        putLong(EXTRA_RDV_ID, rdvId)
        if (!tel.isNullOrBlank()) putString(EXTRA_TEL, tel)
    }

    private fun libelleDelai(minutes: Int): String = when {
        minutes >= 60 && minutes % 60 == 0 -> "dans ${minutes / 60} h"
        minutes >= 60 -> "dans ${minutes / 60} h ${minutes % 60} min"
        else -> "dans $minutes min"
    }

    private fun veilleA18h(debutMs: Long): Long {
        val cal = Calendar.getInstance().apply {
            timeInMillis = debutMs
            add(Calendar.DAY_OF_YEAR, -1)
            set(Calendar.HOUR_OF_DAY, 18)
            set(Calendar.MINUTE, 0)
            set(Calendar.SECOND, 0)
            set(Calendar.MILLISECOND, 0)
        }
        return cal.timeInMillis
    }

    /** "yyyy-MM-dd HH:mm:ss[.ffffff]" (UTC, séparateur espace ou T) -> millisecondes. */
    private fun parserUtc(brut: String?): Long? {
        if (brut == null || brut.length < 19) return null
        return try {
            formatUtc().parse(brut.substring(0, 19).replace('T', ' '))?.time
        } catch (e: Exception) {
            null
        }
    }

    // ── AlarmManager ──────────────────────────────────────────────────────

    private fun intentPour(ctx: Context, code: Int) =
        Intent(ctx, RappelReceiver::class.java).setAction(ACTION).setData(Uri.parse("kis://rappel/$code"))

    private fun programmer(ctx: Context, am: AlarmManager, code: Int, quand: Long, extras: Bundle) {
        val intent = intentPour(ctx, code).apply { putExtras(extras) }
        val pi = PendingIntent.getBroadcast(
            ctx, code, intent, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )
        try {
            val exactAutorise = Build.VERSION.SDK_INT < Build.VERSION_CODES.S || am.canScheduleExactAlarms()
            if (exactAutorise) {
                am.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, quand, pi)
            } else {
                am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, quand, pi) // approximatif, mieux que rien
            }
        } catch (e: SecurityException) {
            am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, quand, pi)
        }
    }

    private fun annuler(ctx: Context, am: AlarmManager, code: Int) {
        val pi = PendingIntent.getBroadcast(
            ctx, code, intentPour(ctx, code), PendingIntent.FLAG_NO_CREATE or PendingIntent.FLAG_IMMUTABLE
        )
        if (pi != null) {
            am.cancel(pi)
            pi.cancel()
        }
    }

    private fun lireCodes(ctx: Context): Set<Int> =
        ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            .getStringSet(CLE_CODES, emptySet())!!.mapNotNull { it.toIntOrNull() }.toSet()

    private fun sauverCodes(ctx: Context, codes: Set<Int>) {
        ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit()
            .putStringSet(CLE_CODES, codes.map { it.toString() }.toSet()).apply()
    }

    // ── Contenus calculés au déclenchement ────────────────────────────────

    /** Le RDV est-il toujours à honorer ? (évite de notifier un RDV annulé entre-temps) */
    fun rdvToujoursActif(ctx: Context, rdvId: Long): Boolean {
        var db: SQLiteDatabase? = null
        return try {
            db = ouvrirBase(ctx) ?: return false
            db.rawQuery(
                "SELECT 1 FROM core_rendezvous WHERE id = ? AND statut IN ('planifie', 'en_cours', 'reporte')",
                arrayOf(rdvId.toString())
            ).use { it.moveToFirst() }
        } catch (e: Exception) {
            true // dans le doute, on notifie
        } finally {
            db?.close()
        }
    }

    /** Texte du récapitulatif du matin, ou null s'il n'y a rien à signaler. */
    fun contenuRecap(ctx: Context): Pair<String, String>? {
        var db: SQLiteDatabase? = null
        try {
            db = ouvrirBase(ctx) ?: return null
            val fmt = formatUtc()
            val debutJour = Calendar.getInstance().apply {
                set(Calendar.HOUR_OF_DAY, 0); set(Calendar.MINUTE, 0); set(Calendar.SECOND, 0); set(Calendar.MILLISECOND, 0)
            }.timeInMillis
            val heure = SimpleDateFormat("HH:mm", Locale.FRANCE)

            val lignes = ArrayList<String>()
            var total = 0
            db.rawQuery(
                "SELECT r.titre, r.date_debut, c.nom, c.prenom FROM core_rendezvous r " +
                    "JOIN core_client c ON c.id = r.client_id " +
                    "WHERE r.statut IN ('planifie', 'en_cours', 'reporte') " +
                    "AND r.date_debut >= ? AND r.date_debut < ? ORDER BY r.date_debut",
                arrayOf(fmt.format(Date(debutJour)), fmt.format(Date(debutJour + JOUR_MS)))
            ).use { c ->
                while (c.moveToNext()) {
                    total++
                    if (lignes.size < 3) {
                        val debut = parserUtc(c.getString(1))
                        val h = if (debut != null) heure.format(Date(debut)) else ""
                        lignes.add("$h ${c.getString(0)} (${"${c.getString(3) ?: ""} ${c.getString(2) ?: ""}".trim()})".trim())
                    }
                }
            }

            var enRetard = 0
            try {
                val aujourdHui = SimpleDateFormat("yyyy-MM-dd", Locale.US).format(Date())
                db.rawQuery(
                    "SELECT COUNT(*) FROM core_devisfacture WHERE type_document = 'facture' " +
                        "AND statut IN ('emise', 'partielle', 'en_retard') " +
                        "AND date_echeance IS NOT NULL AND date_echeance < ?",
                    arrayOf(aujourdHui)
                ).use { if (it.moveToFirst()) enRetard = it.getInt(0) }
            } catch (e: Exception) { /* colonne absente : on ignore */ }

            if (total == 0 && enRetard == 0) return null

            val morceaux = ArrayList<String>()
            if (total > 0) morceaux.add(lignes.joinToString("\n") + if (total > lignes.size) "\n+ ${total - lignes.size} autre(s)" else "")
            if (enRetard > 0) morceaux.add("$enRetard facture(s) en retard de paiement")
            val titre = if (total > 0) "Aujourd'hui : $total rendez-vous" else "Factures à relancer"
            return Pair(titre, morceaux.joinToString("\n"))
        } catch (e: Exception) {
            Log.e(TAG, "Récapitulatif impossible", e)
            return null
        } finally {
            db?.close()
        }
    }
}
