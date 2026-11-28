# Journal des versions

## 1.1.1 (build 3)
- Facturation : avoirs (notes de crédit) sur une facture émise ou payée, totaux ou partiels, numérotation AV-AAAA-NNNN. Ils réduisent le reste à payer, sont déduits du revenu des statistiques et apparaissent sur le PDF de la facture.
- Sécurité : code PIN optionnel (Paramètres > Code PIN), demandé à l'ouverture et après 5 min d'inactivité, 5 essais puis pause de 30 s.
- RDV : la modification d'un rendez-vous vérifie aussi les conflits d'horaire (case « Enregistrer quand même »).
- RDV : bouton « Rappeler le RDV sur WhatsApp » vers le client, message modifiable dans Paramètres.
- À propos : le type de licence affiche « Commerciale » (ou « Permanente ») sans la durée de la clé, qui contredisait les jours restants.
- Sauvegardes : le logo de l'entreprise est désormais inclus dans la sauvegarde (copie dans la base) et recréé à la restauration, y compris après une réinstallation.
- Sauvegardes : les copies de sécurité (état juste avant chaque import/restauration) sont désormais visibles et restaurables.
- Restauration : correction de l'erreur « Bad Request (400) » affichée alors que les données étaient bien restaurées (la session était supprimée avec le reste de la base).
- Restauration : bouton « Choisir la sauvegarde » (l'application lit elle-même le fichier, fini l'erreur 400 du téléversement WebView) ; le contrôle porte sur le contenu, plus sur l'extension (.bin accepté).
- Paramètres : le champ TVA est retiré (la TVA se règle par document, 18 % par défaut). La page ne redemande plus la TVA à chaque enregistrement : « 18,00 » ne s'affichait pas dans un champ numérique.
- Facture : un seul bouton « Envoyer le PDF sur WhatsApp » ouvre WhatsApp avec le PDF déjà joint (plus de second message texte).
- Clients et techniciens : bouton « Choisir dans le répertoire » (nom et numéro repris du contact, sans permission Contacts).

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
