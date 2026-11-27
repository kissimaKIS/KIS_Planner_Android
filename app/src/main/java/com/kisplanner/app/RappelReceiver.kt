package com.kisplanner.app

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent

/**
 * Reçoit deux familles d'évènements :
 *  - l'heure d'un rappel (alarme programmée par RappelScheduler) -> affiche la notification ;
 *  - le redémarrage du téléphone, une mise à jour de l'app ou un changement d'heure -> les
 *    alarmes sont perdues ou décalées, on les reprogramme.
 * Le récepteur n'est pas exporté : seules les alarmes de l'app elle-même peuvent le déclencher.
 */
class RappelReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        when (intent.action) {
            RappelScheduler.ACTION -> afficher(context, intent)
            Intent.ACTION_BOOT_COMPLETED,
            Intent.ACTION_MY_PACKAGE_REPLACED,
            Intent.ACTION_TIME_CHANGED,
            Intent.ACTION_TIMEZONE_CHANGED -> RappelScheduler.planifier(context)
        }
    }

    private fun afficher(ctx: Context, intent: Intent) {
        if (intent.getStringExtra(RappelScheduler.EXTRA_TYPE) == "recap") {
            RappelScheduler.contenuRecap(ctx)?.let { (titre, texte) ->
                Notifications.afficher(ctx, 900_000_001, titre, texte, "/dashboard/")
            }
            RappelScheduler.planifier(ctx) // programme le récapitulatif du lendemain
            return
        }

        val rdvId = intent.getLongExtra(RappelScheduler.EXTRA_RDV_ID, -1L)
        if (rdvId < 0 || !RappelScheduler.rdvToujoursActif(ctx, rdvId)) return

        val titre = intent.getStringExtra(RappelScheduler.EXTRA_TITRE) ?: "Rendez-vous"
        val texte = intent.getStringExtra(RappelScheduler.EXTRA_TEXTE) ?: ""
        val id = (rdvId % 100_000_000L).toInt() * 10 + (intent.data?.lastPathSegment?.toIntOrNull()?.rem(10) ?: 0)
        Notifications.afficher(ctx, id, titre, texte, "/rdv/$rdvId/", intent.getStringExtra(RappelScheduler.EXTRA_TEL))
    }
}
