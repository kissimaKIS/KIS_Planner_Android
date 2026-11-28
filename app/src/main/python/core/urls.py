"""
TechPlanner - URLs de l'application core
"""

from django.urls import path
from . import views

urlpatterns = [
    # ── Auth ──────────────────────────────────
    path('', views.vue_dashboard, name='dashboard'),
    path('connexion/', views.vue_connexion, name='connexion'),
    path('deconnexion/', views.vue_deconnexion, name='deconnexion'),
    path('activation/', views.vue_activation, name='activation'),
    path('htmx/verifier-activation/', views.htmx_verifier_activation, name='htmx_verifier_activation'),
    path('licence/renouveler/', views.renouveler_licence, name='renouveler_licence'),

    # ── Dashboard ─────────────────────────────
    path('dashboard/', views.vue_dashboard, name='dashboard'),

    # ── Rendez-vous ───────────────────────────
    path('rdv/', views.vue_liste_rdv, name='liste_rdv'),
    path('rdv/creer/', views.vue_creer_rdv, name='creer_rdv'),
    path('rdv/<int:rdv_id>/', views.vue_detail_rdv, name='detail_rdv'),
    path('rdv/<int:rdv_id>/cloturer/', views.htmx_cloturer_rdv, name='htmx_cloturer_rdv'),
    path('rdv/<int:pk>/annuler/', views.annuler_rdv, name='annuler_rdv'),
    path('rdv/<int:rdv_id>/modifier/', views.vue_modifier_rdv, name='modifier_rdv'),
    # ── Clients ───────────────────────────────
    path('clients/', views.vue_liste_clients, name='liste_clients'),
    path('clients/creer/', views.vue_creer_client, name='creer_client'),
    path('clients/<int:client_id>/', views.vue_detail_client, name='detail_client'),
    path('clients/<int:client_id>/modifier/', views.vue_modifier_client, name='modifier_client'),

    # ── Facturation ───────────────────────────
    path('factures/', views.vue_liste_factures, name='liste_factures'),
    path('factures/creer/', views.vue_creer_facture, name='creer_facture'),
    path('factures/creer/rdv/<int:rdv_id>/', views.vue_creer_facture, name='creer_facture_rdv'),
    path('factures/<int:facture_id>/', views.vue_detail_facture, name='detail_facture'),
    path('factures/<int:facture_id>/pdf/', views.vue_telecharger_pdf, name='telecharger_pdf'),
    path('factures/<int:facture_id>/modifier/', views.vue_modifier_document, name='modifier_facture'),
    path('factures/<int:facture_id>/paiement/', views.vue_enregistrer_paiement, name='paiement_facture'),
    path('factures/<int:facture_id>/convertir/', views.vue_convertir_devis, name='convertir_devis_facture'),
    path('factures/<int:facture_id>/dupliquer/', views.vue_dupliquer_document, name='dupliquer_facture'),
    path('factures/<int:facture_id>/avoir/', views.vue_creer_avoir, name='creer_avoir'),
    path('factures/<int:facture_id>/statut/', views.htmx_changer_statut_facture, name='htmx_statut_facture'),

    # ── Livraisons ────────────────────────────
    path('livraisons/', views.vue_liste_livraisons, name='liste_livraisons'),
    path('livraisons/<int:livraison_id>/statut/', views.htmx_changer_statut_livraison, name='htmx_statut_livraison'),

    # ── Paramètres ────────────────────────────
    path('parametres/', views.vue_parametres, name='parametres'),
    path('parametres/code-pin/', views.vue_code_pin, name='code_pin'),
    path('verrou/', views.vue_verrou, name='verrou'),

    # ── Utilisateurs ──────────────────────────
    path('utilisateurs/', views.vue_liste_utilisateurs, name='liste_utilisateurs'),
    path('utilisateurs/creer/', views.vue_creer_technicien, name='creer_technicien'),
    path('utilisateurs/<int:tech_id>/partager/', views.vue_partager_planning, name='partager_planning'),

    # ── HTMX Utilitaires ──────────────────────
    path('htmx/ttc/', views.htmx_calculer_ttc, name='htmx_calculer_ttc'),
    path('htmx/sauvegarder-rdv-temp/', views.htmx_sauvegarder_rdv_temp, name='sauvegarder_rdv_temp'),

    # ── Sauvegardes ──────────────────────
    path('parametres/sauvegardes/', views.vue_sauvegardes, name='sauvegardes'),
    path('parametres/a-propos/', views.a_propos, name='a_propos'),
    path('parametres/statistiques/', views.vue_statistiques, name='statistiques'),
    path('parametres/graphiques/', views.vue_graphiques, name='graphiques'),

    # ── Restauration ──────────────────────
    path('parametres/sauvegardes/restaurer/', views.vue_restaurer_sauvegarde, name='restaurer_sauvegarde'),
    path('parametres/sauvegardes/telecharger/', views.vue_telecharger_sauvegarde, name='telecharger_sauvegarde'),
    path('parametres/sauvegardes/importer/', views.vue_importer_sauvegarde_fichier, name='importer_sauvegarde'),
    path('parametres/sauvegardes/importer-local/', views.vue_importer_sauvegarde_locale, name='importer_sauvegarde_locale'),
    path('parametres/sauvegardes/supprimer/', views.htmx_supprimer_sauvegarde, name='htmx_supprimer_sauvegarde'),
]
