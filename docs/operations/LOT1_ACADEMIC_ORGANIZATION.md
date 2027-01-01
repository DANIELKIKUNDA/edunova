# Lot 1 — Organisation académique : périmètre de la configuration

Le périmètre ci-dessous décrit les opérations proposées par la configuration
Campus, pas la certification de tous les métiers universitaires.

## Parcours connectés
* Identité de l’établissement (nom officiel, raison sociale et ville seulement
  dans l’interface), avec version de référence.
* Création des campus, facultés, départements et programmes dans la hiérarchie
  autorisée. Correction du nom des unités, périodes et promotions par commande
  versionnée. Les identifiants, parents, codes, dates officielles, programme et
  année de rattachement sont préservés.
* Création de l’année, du semestre, du trimestre avec contrôles des dates et des
  parents ; création des promotions associées à une période.
* Programme de cours : brouillon, matières, prérequis (anti-cycle, refus
  des doublons, révision atomique), validation, publication, association
  à une promotion compatible, clonage en nouvelle version, correction et retrait
  versionnés d’une matière/prérequis de brouillon, archivage. Un retrait référencé
  est refusé avant suppression de la relation ; une version publiée ne change pas.
* Annuaire et invitations des membres. Le propriétaire, recteur et
  administrateurs autorisés peuvent modifier un rôle ou suspendre, réactiver,
  révoquer un accès admissible selon la hiérarchie de délégation existante.
  Un administrateur de faculté voit et invite dans son sous-arbre ;
  pas de nouvelle permission de modification du rôle/état de membre.
  La lecture des programmes d’une autre faculté (liste, détail, validation) est également refusée.
  Un étudiant ou enseignant sans rôle de gestion ne peut pas ouvrir la
  configuration. Les requêtes de l'API restent la source d’autorité.

## Modèle, frontières et preuves
La correction d’un libellé est une règle du domaine. Les commandes appliquent
la politique du rôle, le périmètre et la version ; les requêtes filtrent le
périmètre facultaire. L’adaptateur SQL exécute une mise à jour conditionnée par
l’identifiant du tenant et la version. Le front utilise une projection pure
(contrôles affichés seulement), sans habilitation locale. Les tests API
utilisent des comptes fictifs authentifiés, pas de remplacement de la
dépendance d’authentification.

## Hors connexion
Les opérations institutionnelles, la liste des membres et les décisions
d’habilitation ne sont pas enregistrées dans SQLite ni mises en file d’attente.
Une réponse ambiguë (coupure, refus, conflit) ne déclenche pas de deuxième
écriture. Le formulaire reste disponible tant que cette fenêtre et cette
session active restent visibles ; sa saisie n'est pas un brouillon persistant.
Il faut fermer et actualiser pour vérifier le résultat du premier envoi avant
une éventuelle nouvelle opération. La mise en arrière-plan et le changement
de périmètre invalident le contexte. Ce choix ne modifie pas les révisions et
les données personnelles étudiantes hors ligne déjà disponibles.

## Limites non certifiées
Pas de suppression d’unité, de promotion ou de période, ni de changement de
parent/code/date/niveau rétroactif : il faut analyser leurs relations avec
inscriptions, programmes publiés, résultats et finances afin de préserver
l’historique. Pas de modification directe du périmètre d’un membre déjà
actif (révocation puis nouvelle invitation selon politiques).
L’import réel des supports de cours est hors périmètre ; la commande historique
d'import medicine ne partage pas encore le verrou de révision des ajouts
manuels. Aucune certification d'un téléphone réel, stockage institutionnel
offline persistant, recette exhaustive des autres modules ou mise en
production ne découle des tests de ce lot.
