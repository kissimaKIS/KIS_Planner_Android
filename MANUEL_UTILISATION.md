# KIS Planner — Manuel d'utilisation Complet

Bienvenue dans votre guide d'utilisation de **KIS Planner Android**. Cette application est conçue pour gérer vos interventions techniques, vos clients et votre facturation directement depuis votre téléphone.

---

## 1. Activation du Logiciel
Au premier lancement, l'application est verrouillée. Vous devez l'activer.

1.  **Enregistrement** : Saisissez votre Nom et votre Téléphone. Cliquez sur **"Lancer l'activation"**.
2.  **Règlement** : Suivez les instructions Mobile Money affichées à l'écran.
3.  **Validation** : Une fois le paiement envoyé, attendez que le gérant valide votre accès, puis cliquez sur **"Vérifier mon paiement"**.
4.  **Mode Sans Internet** : Si vous n'avez pas de réseau, cliquez sur **"Activer manuellement"**. Copiez l'ID affiché, envoyez-le par WhatsApp au gérant, et saisissez la clé v4 qu'il vous renverra (émise par le portail KIS).

## 2. Le Tableau de Bord (Accueil)
C'est votre centre de pilotage.
-   **À encaisser** : total restant dû sur vos factures (avec le nombre en retard) et **devis en attente** de réponse.
-   **Cartes de navigation** : Cliquez sur les chiffres en haut (Terminés, En attente...) pour ouvrir instantanément la liste correspondante.
-   **Graphiques** : Cliquez sur le bouton bleu **"Graphiques"** pour voir l'évolution visuelle de vos revenus.
-   **RDV du Jour** : La liste en bas vous montre les interventions immédiates classées par technicien.

## 3. Gestion des Rendez-vous
-   **Conflits d'horaire** : si le technicien a déjà un RDV sur le créneau, un avertissement s'affiche ; cochez « Créer quand même » pour confirmer.
-   **Création** : Allez dans le menu RDV -> Nouveau.
-   **Mémoire intelligente** : Si le client n'existe pas, cliquez sur le **"+"**. Vos données déjà saisies seront conservées pendant que vous créez le client.
-   **Clôture** : Une fois l'intervention finie, le technicien clique sur **"Terminer"** et saisit ses notes de fin.

## 3 bis. Clients
-   **Fiche client** : touchez un nom pour voir ses coordonnées, ses rendez-vous, ses devis/factures et ce qu'il vous doit encore.
-   **Doublons** : créer un client avec un numéro déjà enregistré affiche un avertissement avec un lien vers la fiche existante.

## 4. Facturation et Devis
-   **Lignes de prestation** : un document contient autant de lignes que nécessaire (désignation, quantité, prix unitaire). Le total se calcule en direct.
-   **Remise et TVA** : remise en pourcentage ; TVA par défaut 18 %, à mettre à **0** si vous n'en facturez pas. Les montants s'affichent sans centimes en FCFA (réglage « Décimales » dans les paramètres).
-   **Devis → facture** : quand le client accepte (« Accepté par le client »), le bouton **Transformer en facture** crée la facture en brouillon, à relire avant de l'émettre. Un devis ne se convertit qu'une fois.
-   **Acomptes** : sur une facture émise, enregistrez un paiement partiel (montant, date, moyen). Le statut passe à « Partiellement payée » puis « Payée » quand le solde est atteint ; le reste à payer s'affiche partout.
-   **Statuts automatiques** : un devis envoyé dont la validité est dépassée devient « Expiré » ; une facture dont l'échéance est dépassée devient « En retard ». Le filtre **À encaisser** de la liste regroupe émises, partielles et en retard.
-   **Corriger une erreur** : un document émis ne se modifie plus (son numéro est définitif). Annulez-le si aucun paiement n'est enregistré, puis **Dupliquez** en brouillon, corrigez et émettez.
-   **Envoi WhatsApp** : le message annonce le montant ; le PDF se télécharge puis se joint à la conversation (WhatsApp ne permet pas de joindre un fichier depuis un lien).
-   **PDF** : lignes, remise, TVA, paiements reçus et reste à payer.
-   **Statistiques** : le revenu est compté au mois du **paiement**, pas de l'émission.

## 5. Livraisons
-   **Automatisation** : Dès qu'une facture est marquée comme **"Payée"**, une livraison est automatiquement créée.
-   **Suivi** : Gérez les statuts "À préparer", "En cours" ou "Livré" depuis l'onglet dédié.

## 6. Collaboration avec les Techniciens
Vous pouvez envoyer le planning directement à vos collaborateurs :
1.  Allez dans le menu **Techniciens**.
2.  Cliquez sur **📅 Jour** ou **🗓 Semaine**.
3.  Le téléphone ouvrira WhatsApp avec la liste complète des interventions (heure, titre, lieu, client) prête à être envoyée.

## 7. Sécurité et Sauvegarde (Vital)
**Vos données sont précieuses. Voici comment ne jamais les perdre :**

### Sauvegarde Locale
L'application crée une sauvegarde automatique chaque jour lors de l'accès au tableau de bord.

### Sauvegarde Cloud (Prévention de panne)
Si votre téléphone tombe en panne ou est perdu, les données à l'intérieur sont perdues. **Vous devez exporter vos sauvegardes** :
1.  Allez dans **Paramètres** -> **Sauvegardes**.
2.  Sur une ligne de sauvegarde, cliquez sur **📤 PARTAGER (CLOUD)**.
3.  Envoyez le fichier sur votre **Google Drive** ou par **Email**.

### Récupération sur un nouveau téléphone
1.  Réinstallez KIS Planner.
2.  Allez dans Sauvegardes -> **Récupérer mes données**.
3.  Sélectionnez le fichier que vous aviez mis à l'abri sur votre Google Drive.
4.  L'application restaure instantanément tout votre historique.

---
*© 2026 KIS SOLUTION - Logiciel de gestion professionnelle.*
