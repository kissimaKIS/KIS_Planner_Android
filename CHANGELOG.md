# Journal des versions

## 1.1.0 (build 2)

### Sécurité et données
- Serveur local protégé (port aléatoire, jeton, cookie), DEBUG coupé, clé secrète par installation.
- Sauvegardes fiables : API SQLite, contrôle d'intégrité, rétention, restauration sans traversée de chemin.
- Licence : vérification mise en cache.

### Rappels
- Alarmes exactes, récapitulatif matinal, reprise après redémarrage/mise à jour.
- Les RDV reportés sont désormais rappelés ; ouverture directe de la fiche depuis la notification.

### Devis et factures
- Lignes multiples, remise, TVA optionnelle (18 % par défaut), montants sans centimes (FCFA).
- Acomptes et paiements partiels, reste à payer, statuts automatiques (expiré / en retard).
- Conversion devis accepté → facture, duplication, documents émis non modifiables.
- Numérotation sans trou ni doublon ; revenus comptés à la date de paiement.
- PDF mis à jour.

### Clients et agenda
- Alerte de conflit d'horaire (confirmation requise), alerte de doublon client, fiche client avec solde dû.
- Tableau de bord : total à encaisser, factures en retard, devis en attente.

### Licence
- **Seules les clés v4 signées Ed25519 sont acceptées** ; les clés v1 à v3 (secret partagé) sont refusées. Générateur v1 obsolète.

### Technique
- Suite de tests `pytest` (hors APK) ; migrations 0003 (rappels) et 0004 (documents).
- Android Gradle Plugin 9.3.2.

## 1.0.0 (build 1)
- Version initiale.
