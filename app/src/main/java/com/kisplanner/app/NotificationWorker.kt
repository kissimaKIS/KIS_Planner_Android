package com.kisplanner.app

import android.content.Context
import androidx.work.Worker
import androidx.work.WorkerParameters

/**
 * Filet de sécurité périodique : recalcule les alarmes de rappel.
 * Les rappels eux-mêmes sont déclenchés à l'heure exacte par AlarmManager (RappelScheduler) ;
 * ce travail ne notifie plus rien, ce qui met fin aux notifications répétées toutes les 2 heures.
 */
class NotificationWorker(context: Context, workerParams: WorkerParameters) :
    Worker(context, workerParams) {

    override fun doWork(): Result {
        RappelScheduler.planifier(applicationContext)
        return Result.success()
    }
}
