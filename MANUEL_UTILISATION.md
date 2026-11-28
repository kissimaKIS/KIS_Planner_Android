# KIS Planner — Manuel d'utilisation Complet (version 1.1.1)

Bienvenue dans votre guide d'utilisation de **KIS Planner Android**. Cette application est conçue pour gérer vos interventions techniques, vos clients et votre facturation directement depuis votre téléphone.

---

## 1. Activation du Logiciel
Au premier lancement, l'application est verrouillée. Vous devez l'activer.

1.  **Enregistrement** : Saisissez votre Nom et votre Téléphone. Cliquez sur **"Lancer l'activation"**.
2.  **Règlement** : Suivez les instructions Mobile Money affichées à l'écran.
3.  **Validation** : Une fois le paiement envoyé, attendez que le gérant valide votre accès, puis cliquez sur **"Vérifier mon paiement"**.
4.  **Mode Sans Internet** : Si vous n'avez pas de réseau, cliquez sur **"Activer manuellement"**. Copiez l'ID affiché, envoyez-le par WhatsApp au gérant, et saisissez la clé v4 qu'il vous renverra (émise par le portail KIS).
5.  **Renouvellement** : après avoir réglé votre renouvellement auprès de KIS, ouvrez **À propos** et touchez **Renouveler ma licence** (internet nécessaire une seule fois). La page À propos indique « Commerciale » ou « Permanente », l'échéance et les jours restants.

## 2. Notifications et rappels (à régler en premier)
Les rappels vous évitent de manquer un rendez-vous, même application fermée et téléphone en veille.

**Réglages** : Paramètres → *Rappels de rendez-vous*.
-   **La veille à 18 h** : un rappel du lendemain (activé par défaut).
-   **1er rappel / 2e rappel** : nombre de minutes avant le RDV (60 et 15 par défaut ; 0 = pas de rappel).
-   **Récapitulatif du matin** : à l'heure choisie (07:30 par défaut), la liste de vos RDV du jour et de vos factures en retard. Laissez vide pour le désactiver.
-   Les rappels se recalculent tout seuls quand un RDV est créé, déplacé ou annulé, et après un redémarrage du téléphone. Toucher une notification ouvre directement la fiche du RDV.

**Si les rappels n'arrivent pas** : le bandeau de diagnostic en bas de la section vous dit pourquoi et propose un bouton pour corriger.
-   *Notifications désactivées* → « Ouvrir les réglages ».
-   *Alarmes exactes non autorisées* → « Autoriser les alarmes exactes » (sinon un rappel peut arriver en retard).
-   *Économie d'énergie* → « Désactiver l'optimisation de la batterie » (important sur Samsung, Xiaomi, Tecno, Infinix).
Quand tout est bon, le message « ✅ Rappels prêts » s'affiche.

**Rappeler votre client** : sur la fiche d'un RDV, le bouton **💬 Rappeler le RDV sur WhatsApp** ouvre la conversation avec un message prêt (date, heure, lieu). Vous pouvez le réécrire dans Paramètres → *Message de rappel envoyé au client* avec les variables {client} {titre} {date} {heure} {adresse} {technicien} {entreprise}.

## 3. Le Tableau de Bord (Accueil)
C'est votre centre de pilotage.
-   **À encaisser** : total restant dû sur vos factures (avec le nombre en retard) et **devis en attente** de réponse.
-   **Cartes de navigation** : Cliquez sur les chiffres en haut (Terminés, En attente...) pour ouvrir instantanément la liste correspondante.
-   **Graphiques** : Cliquez sur le bouton bleu **"Graphiques"** pour voir l'évolution visuelle de vos revenus (nets des avoirs).
-   **RDV du Jour** : La liste en bas vous montre les interventions immédiates classées par technicien.

## 4. Gestion des Rendez-vous
-   **Création** : Allez dans le menu RDV -> Nouveau.
-   **Conflits d'horaire** : si le technicien a déjà un RDV sur le créneau, un avertissement s'affiche ; cochez « Créer quand même » (ou « Enregistrer quand même » à la modification) pour confirmer. Le contrôle se fait aussi quand on déplace un RDV ou change de technicien.
-   **Mémoire intelligente** : Si le client n'existe pas, cliquez sur le **"+"**. Vos données déjà saisies seront conservées pendant que vous créez le client.
-   **Clôture** : Une fois l'intervention finie, le technicien clique sur **"Terminer"** et saisit ses notes de fin.

## 4 bis. Clients
-   **Contacts du téléphone** : à la création d'un client ou d'un technicien, le bouton de répertoire remplit le numéro depuis vos contacts (aucune autorisation permanente demandée).
-   **Fiche client** : touchez un nom pour voir ses coordonnées, ses rendez-vous, ses devis/factures et ce qu'il vous doit encore.
-   **Doublons** : créer un client avec un numéro déjà enregistré affiche un avertissement avec un lien vers la fiche existante.

## 5. Facturation et Devis
-   **Lignes de prestation** : un document contient autant de lignes que nécessaire (désignation, quantité, prix unitaire). Le total se calcule en direct.
-   **Remise et TVA** : remise en pourcentage ; TVA par document, 18 % par défaut, à mettre à **0** si vous n'en facturez pas. Les montants s'affichent sans centimes en FCFA (réglage « Décimales » dans les paramètres).
-   **Devis → facture** : quand le client accepte (« Accepté par le client »), le bouton **Transformer en facture** crée la facture en brouillon, à relire avant de l'émettre. Un devis ne se convertit qu'une fois.
-   **Acomptes** : sur une facture émise, enregistrez un paiement partiel (montant, date, moyen). Le statut passe à « Partiellement payée » puis « Payée » quand le solde est atteint ; le reste à payer s'affiche partout.
-   **Statuts automatiques** : un devis envoyé dont la validité est dépassée devient « Expiré » ; une facture dont l'échéance est dépassée devient « En retard ». Le filtre **À encaisser** de la liste regroupe émises, partielles et en retard.
-   **Corriger une erreur** : un document émis ne se modifie plus (son numéro est définitif). Annulez-le si aucun paiement n'est enregistré, puis **Dupliquez** en brouillon, corrigez et émettez.
-   **Avoirs (notes de crédit)** : sur une facture émise ou payée, **↩️ Créer un avoir** copie ses lignes en brouillon (numéro AV-AAAA-NNNN). Retirez ou ajustez les lignes pour un avoir partiel, puis **Émettre l'avoir**. Il réduit le reste à payer, ne peut pas dépasser le montant restant à créditer, apparaît sur le PDF de la facture et se déduit du revenu des statistiques. Un avoir sur une facture déjà payée ne rembourse rien : le remboursement se fait à part.
-   **Envoi WhatsApp** : un seul bouton **Envoyer le PDF sur WhatsApp** ouvre la conversation du client avec le PDF joint et le message prêt (montant, reste à payer). Sans numéro WhatsApp, le PDF se partage normalement.
-   **PDF** : lignes, remise, TVA, paiements reçus, avoirs et reste à payer.
-   **Statistiques** : le revenu est compté au mois du **paiement**, pas de l'émission, moins les avoirs émis.

## 6. Livraisons
-   **Automatisation** : Dès qu'une facture est marquée comme **"Payée"**, une livraison est automatiquement créée (désactivable dans les paramètres).
-   **Suivi** : Gérez les statuts "À préparer", "En cours" ou "Livré" depuis l'onglet dédié.

## 7. Collaboration avec les Techniciens
Vous pouvez envoyer le planning directement à vos collaborateurs :
1.  Allez dans le menu **Techniciens**.
2.  Cliquez sur **📅 Jour** ou **🗓 Semaine**.
3.  Le téléphone ouvrira WhatsApp avec la liste complète des interventions (heure, titre, lieu, client) prête à être envoyée.

## 8. Sécurité : code PIN
Paramètres → **Code PIN** : choisissez 4 à 8 chiffres. Le code est demandé à l'ouverture et après 5 minutes d'inactivité ; après 5 erreurs, une pause de 30 secondes s'applique. Pour le changer ou le retirer, il faut saisir l'ancien. **Un code oublié ne peut pas être récupéré** : notez-le.

## 9. Sauvegarde et restauration (Vital)
**Vos données sont précieuses. Voici comment ne jamais les perdre :**

### Sauvegarde Locale
L'application crée une sauvegarde automatique chaque jour lors de l'accès au tableau de bord. Le logo de l'entreprise est inclus dans la sauvegarde.

> ⚠️ **Les sauvegardes stockées dans l'application sont effacées si vous désinstallez l'application.** Exportez-en toujours une copie avant de réinstaller.

### Sauvegarde Cloud (Prévention de panne)
1.  Allez dans **Paramètres** -> **Sauvegardes**.
2.  Sur une ligne de sauvegarde, cliquez sur **📤 PARTAGER (CLOUD)**.
3.  Envoyez le fichier sur votre **Google Drive** ou par **Email**. Évitez WhatsApp et Bluetooth, qui peuvent renommer le fichier.

### Récupération sur un nouveau téléphone ou après réinstallation
1.  Réinstallez KIS Planner.
2.  Allez dans Sauvegardes -> **📂 Choisir la sauvegarde**, et sélectionnez le fichier mis à l'abri. Le nom et l'extension n'ont pas d'importance : le contenu est vérifié.
3.  L'application restaure tout votre historique (clients, RDV, factures, réglages, logo).
4.  Ne restaurez pas depuis la liste de l'application juste après la réinstallation : elle ne contient que des copies récentes, vides.

### Copies de sécurité
Avant chaque import ou restauration, l'application garde l'état précédent. Ces copies sont listées en bas de la page Sauvegardes (section **Copies de sécurité**) et se restaurent comme les autres : utile si une restauration n'a pas donné le résultat attendu.

---
*© 2026 KIS SOLUTION - Logiciel de gestion professionnelle.*
