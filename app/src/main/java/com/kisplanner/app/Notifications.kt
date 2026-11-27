package com.kisplanner.app

import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat

/** Création des canaux et affichage des notifications de KIS Planner. */
object Notifications {
    /** Rappels de rendez-vous : importance haute (son + bannière). */
    const val CANAL_RDV = "kis_rappels_rdv"

    /** Canal historique, conservé tel quel pour les installations existantes. */
    const val CANAL_INFO = "kis_planner_notifications"

    fun creerCanaux(ctx: Context) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) return
        val nm = ctx.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        nm.createNotificationChannel(
            NotificationChannel(CANAL_RDV, "Rappels de rendez-vous", NotificationManager.IMPORTANCE_HIGH).apply {
                description = "Rappel la veille, avant chaque rendez-vous et récapitulatif du matin"
            }
        )
        nm.createNotificationChannel(
            NotificationChannel(CANAL_INFO, "Notifications KIS Planner", NotificationManager.IMPORTANCE_DEFAULT).apply {
                description = "Informations générales"
            }
        )
    }

    /**
     * @param chemin chemin local à ouvrir au clic (ex. "/rdv/12/") ; null = accueil
     * @param telephone si renseigné, ajoute le bouton « Appeler » (ouvre le numéroteur)
     */
    fun afficher(
        ctx: Context,
        id: Int,
        titre: String,
        texte: String,
        chemin: String?,
        telephone: String? = null,
        canal: String = CANAL_RDV,
    ) {
        val manager = NotificationManagerCompat.from(ctx)
        if (!manager.areNotificationsEnabled()) return
        creerCanaux(ctx)

        val intent = Intent(ctx, MainActivity::class.java).apply {
            // Pas de CLEAR_TASK : l'activité existante reçoit onNewIntent et ouvre directement la page demandée.
            flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP
            if (chemin != null) putExtra(MainActivity.EXTRA_OUVRIR, chemin)
        }
        val ouvrir = PendingIntent.getActivity(
            ctx, id, intent, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )

        val builder = NotificationCompat.Builder(ctx, canal)
            .setSmallIcon(R.mipmap.ic_launcher)
            .setContentTitle(titre)
            .setContentText(texte)
            .setStyle(NotificationCompat.BigTextStyle().bigText(texte))
            .setPriority(if (canal == CANAL_RDV) NotificationCompat.PRIORITY_HIGH else NotificationCompat.PRIORITY_DEFAULT)
            .setCategory(NotificationCompat.CATEGORY_REMINDER)
            .setContentIntent(ouvrir)
            .setAutoCancel(true)

        if (!telephone.isNullOrBlank()) {
            val appel = Intent(Intent.ACTION_DIAL, Uri.parse("tel:" + Uri.encode(telephone))).apply {
                flags = Intent.FLAG_ACTIVITY_NEW_TASK
            }
            val piAppel = PendingIntent.getActivity(
                ctx, id + 100_000_000, appel, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
            )
            builder.addAction(0, "Appeler", piAppel)
        }

        try {
            manager.notify(id, builder.build())
        } catch (e: SecurityException) {
            // Permission de notification retirée entre-temps : rien à faire.
        }
    }
}
