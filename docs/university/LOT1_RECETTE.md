# EduNova Campus – lot 1 : fondations et organisation académique

**Étape de développement, non autorisée pour le staging ou la production.**
Le périmètre de ce lot est le socle institutionnel. Les espaces personnels
étudiants existants restent utilisables. Les dossiers d'admission, notes,
jury, finances, recherche et autres services ne sont pas déclarés prêts
sur la seule foi de la présence d'une API.

## Références internationales et exigences adaptées

Les références suivantes sont des documentations officielles, pas des
interfaces à reproduire ni des certifications d'EduNova.

| Référence | Choix retenu pour EduNova |
| --- | --- |
| [PeopleSoft Campus Solutions – espaces Fluid](https://docs.oracle.com/en/applications/peoplesoft/campus-solutions/9.2.039/campus-solutions-application-fundamentals/understanding-peoplesoft-fluid-user-interface-homepages.html) | Chaque rôle dispose d'un espace de travail ; une carte mène à une transaction réelle, pas à un écran factice. |
| [PeopleSoft – structure académique](https://docs.oracle.com/en/applications/peoplesoft/campus-solutions/9.2.039/campus-solutions-application-fundamentals/understanding-academic-structure.html) et [droits sur la structure](https://docs.oracle.com/cd/_E84528_01/cs92pbr5/eng/cs/lsfn/task_SecuringAcademicStructure-ab5790.html) | L'établissement et le périmètre sont visibles ; campus, faculté, département et programme sont distincts ; le serveur impose le périmètre de modification. |
| [Frappe Education – année](https://docs.frappe.io/education/academic-year), [période](https://docs.frappe.io/education/academic-term), [groupes](https://docs.frappe.io/education/student-group) | Périodes académiques et promotions sont choisies dans une structure, pas saisies comme du texte libre incohérent. |
| [Moodle – attribution contextuelle des rôles](https://docs.moodle.org/502/en/Assign_roles) et [tableau de bord](https://docs.moodle.org/502/en/Dashboard) | Le même compte peut avoir des rôles différents selon son affiliation ; les actions visibles ne sont pas déduites d'un « rôle global » du téléphone. |
| [Moodle – limites du mode hors connexion](https://docs.moodle.org/405/en/Moodle_app_offline_features) | Chaque opération indique si elle est réalisable localement, synchronisée ou réservée au serveur. Une déconnexion ne constitue pas une autorisation. |
| [Flutter – accessibilité](https://docs.flutter.dev/ui/accessibility) et [tests d'accessibilité](https://docs.flutter.dev/ui/accessibility/accessibility-testing) | Menu adaptatif, cartes avec pictogrammes Material et texte, focus clavier, cibles tactiles adaptées, contrôle de lisibilité et des petits écrans. |

## Rôles institutionnels existants (matrice de recette)

Ce tableau est un oracle d'acceptation de la configuration du campus,
pas une déclaration d'accès universel à tous les modules. Les rôles de
la plateforme Volcano Tech ne sont pas des rôles d'établissement.

| Rôle | Structure : création/écriture | Périodes et référentiels | Annuaire | Autres actions de base |
| --- | --- | --- | --- | --- |
| Propriétaire | établissement | oui | établissement | inviter et gérer les membres selon la hiérarchie |
| Recteur | établissement | oui | établissement | gérer les rôles inférieurs |
| Administrateur | établissement | oui | établissement | gérer les rôles autorisés |
| Administration académique | établissement | oui | établissement | gérer les rôles autorisés |
| Administration facultaire | propre unité et descendants (lecture et écriture) | lecture, pas de création de période ni de cursus | membres du périmètre approprié | invitations enseignant/étudiant dans son périmètre |
| Enseignant | lecture des métadonnées | lecture autorisée | propre membre | cours/TP attribués, sans administration |
| Étudiant | lecture des métadonnées | lecture autorisée | propre membre | espace étudiant et cours autorisés |
| Auditeur | lecture | lecture | établissement | aucune écriture de configuration |
| Extérieur ou invité non accepté | refus | refus | refus | invitation seulement pour le compte concerné |

Attention : filtrer les boutons ne remplace pas une vérification API.
Une modification de rôle ou révocation doit invalider le droit même
si un jeton d'authentification précédemment émis est encore valide.
Les informations déclarées publiques ou les métadonnées structurelles
ne sont pas équivalentes aux dossiers individuels d'étudiants.

## Règles hors connexion pour ce lot

* Authentification et vérification du rôle et de l'établissement : serveur.
  Pas de droit obtenu depuis un ancien menu, un rôle mémorisé ou une URL.
* Gouvernance (invitation, changement/suspension de rôle), structure,
  calendrier, cursus et publication : exclusivement validés par le serveur.
  Pas d'écriture réussie annoncée si la requête n'a pas reçu de confirmation.
  En cas de perte de réponse, relire la donnée autoritative avant de retenter.
* Données personnelles déjà téléchargées et autorisées : conservent leur
  fonctionnement local existant selon les règles de compte de l'application.
* Un formulaire institutionnel interrompu peut conserver ses saisies
  provisoirement en mémoire dans la session visible. Il ne réessaie pas
  automatiquement et nécessite une relecture du serveur. Un changement de
  compte, de tenant ou une mise en arrière-plan invalide ce contexte.
* Données institutionnelles sensibles : aucune nouvelle persistance hors
  connexion implicite dans cette étape. Le futur cache/draft institutionnel
  nécessitera isolation par compte et tenant, durée/expiration, chiffrement,
  invalidation en cas de réponse de refus, file outbox idempotente et
  réconciliation des versions. Ne pas confondre un écran ouvert hors ligne
  et la capacité à finaliser une décision institutionnelle.
* Robot : couper effectivement le réseau, vérifier que l'action en ligne
  ne se présente pas comme réussie, rétablir puis relire le serveur.
  Tester le redémarrage et le changement de compte autant que possible.

## Critères de clôture vérifiables (aucune auto-certification)

| Fonction métier | Preuve nécessaire |
| --- | --- |
| Connexion et sélection de l'université | Interface Flutter réelle, requête authentifiée, contexte de tenant visible, refus de l'autre établissement. |
| espaces par rôle | Les huit rôles sont contrôlés à l'API ; parcours GUI de chaque rôle, menu adapté, contrôle des accès directs et révocations. |
| Paramètres de l'établissement | Création, édition versionnée, relecture réelle ; refus rôle/périmètre, valeurs invalides et version obsolète. |
| Campus/faculté/département/programme | Construction d'une hiérarchie valide, contrôle des doublons, édition sans rupture des liens, contrôle périmètre facultaire. |
| Années et semestres/périodes | Création, validation des dates et de l'inclusion dans un parent ; modification sûre des éléments existants. |
| Promotions | Création et rattachement à un programme/période, vérification de persistance et des limites d'édition. |
| Cursus | Préparation, matière et prérequis modifiables seulement en brouillon, validation métier, publication versionnée, rattachement, clonage et archivage. |
| Membres | Invitation par identifiant de compte et acceptation par le bon compte ; annuaire (auditeur en lecture seule), changement/suspension de rôle, test de privilège négatif. |
| UX | Inspection des captures desktop et mobile et tests clavier/touch ; pas de faux tableau de bord ni action sans effet. |
| Hors connexion | Perte réseau, indication explicite, non-contournement des droits, reconnexion/actualisation. |
| Architecture | Tests de dépendances et CQRS, aucune nouvelle exception/baseline modifiée ; commands transactionnelles, queries sans mutation. |
| Reproductibilité | Rapport par scénario avec commit exact, date, sorties, traces, captures, tests échoués et non exécutés. |

La réussite d'une suite de tests ne remplace pas les preuves GUI de chaque
parcours. Toute opération non implémentée, non testée ou non disponible
en mode hors connexion est consignée. Les validations sur Samsung A06 réel,
en réseau lent et après interruption, demeurent distinctes des tests web
sur largeur mobile. Aucun corpus privé, paiement réel ou clé IA n'est utilisé.

## Séquence de livraison universitaire

1. Fondations et espaces par rôle, organisation académique.
2. Admission, dossiers, inscription/réinscription et matricule.
3. Pédagogie, calendrier, présences, TP, évaluations, notes et jury.
4. Finance, caisse, frais, reçus, recouvrement et rapprochement.
5. Services, stages, travaux de fin d'études, soutenances, bibliothèque,
   documents officiels et suivi.
6. Recette intégrale, sécurité, restauration, performance et validation
   terrain avec scénarios documentés.

UX et hors connexion sont évalués dans chaque lot. Aucune intégration
en staging ni livraison de la version universitaire n'est déduite du lot 1.
