package com.kisplanner.app

import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.database.sqlite.SQLiteDatabase
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.work.Worker
import androidx.work.WorkerParameters
import java.io.File
import java.text.SimpleDateFormat
import java.util.*

class NotificationWorker(context: Context, workerParams: WorkerParameters) :
    Worker(context, workerParams) {

    override fun doWork(): androidx.work.ListenableWorker.Result {
        val dbFile = File(applicationContext.filesDir, "kis_planner.sqlite3")
        if (!dbFile.exists()) return androidx.work.ListenableWorker.Result.success()

        try {
            val db = SQLiteDatabase.openDatabase(dbFile.absolutePath, null, SQLiteDatabase.OPEN_READONLY)
            
            // On cherche les RDV du jour au statut 'planifie' ou 'en_cours'
            val sdf = SimpleDateFormat("yyyy-MM-dd", Locale.getDefault())
            val today = sdf.format(Date())
            
            val query = """
                SELECT r.titre, c.nom, c.prenom, r.date_debut 
                FROM core_rendezvous r
                JOIN core_client c ON r.client_id = c.id
                WHERE r.date_debut LIKE '$today%' 
                AND r.statut IN ('planifie', 'en_cours')
            """.trimIndent()

            val cursor = db.rawQuery(query, null)
            
            if (cursor.moveToFirst()) {
                do {
                    val titre = cursor.getString(0)
                    val client = "${cursor.getString(2)} ${cursor.getString(1)}".trim()
                    val dateStr = cursor.getString(3)
                    val heure = if (dateStr.contains("T")) dateStr.substringAfter("T").substring(0, 5) else ""
                    
                    showNotification(
                        "Rendez-vous aujourd'hui",
                        "$heure : $titre avec $client"
                    )
                } while (cursor.moveToNext())
            }
            cursor.close()

            // On cherche les livraisons prévues pour aujourd'hui
            val queryLiv = """
                SELECT l.id, c.nom, c.prenom, l.statut
                FROM core_livraison l
                JOIN core_client c ON l.client_id = c.id
                WHERE l.date_prevue = '$today'
                AND l.statut != 'livre'
            """.trimIndent()

            val cursorLiv = db.rawQuery(queryLiv, null)
            if (cursorLiv.moveToFirst()) {
                do {
                    val client = "${cursorLiv.getString(2)} ${cursorLiv.getString(1)}".trim()
                    showNotification(
                        "Livraison prévue",
                        "Livraison pour $client aujourd'hui"
                    )
                } while (cursorLiv.moveToNext())
            }
            cursorLiv.close()

            db.close()
            
        } catch (e: Exception) {
            e.printStackTrace()
        }

        return Result.success()
    }

    private fun showNotification(title: String, message: String) {
        val channelId = "kis_planner_notifications"
        val notificationManager = applicationContext.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val channel = NotificationChannel(
                channelId,
                "Notifications KIS Planner",
                NotificationManager.IMPORTANCE_DEFAULT
            )
            notificationManager.createNotificationChannel(channel)
        }

        val intent = Intent(applicationContext, MainActivity::class.java).apply {
            flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TASK
        }
        val pendingIntent = PendingIntent.getActivity(
            applicationContext, 0, intent,
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) PendingIntent.FLAG_IMMUTABLE else 0
        )

        val notification = NotificationCompat.Builder(applicationContext, channelId)
            .setSmallIcon(R.mipmap.ic_launcher)
            .setContentTitle(title)
            .setContentText(message)
            .setPriority(NotificationCompat.PRIORITY_DEFAULT)
            .setContentIntent(pendingIntent)
            .setAutoCancel(true)
            .build()

        try {
            // On utilise le hash du message comme ID pour éviter de spammer la même notification
            notificationManager.notify(message.hashCode(), notification)
        } catch (e: SecurityException) {
            // Géré par la permission demandée dans MainActivity
            e.printStackTrace()
        }
    }
}
