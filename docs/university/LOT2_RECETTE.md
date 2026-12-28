# Lot 2 — Admissions, dossier étudiant et inscriptions

Statut : en construction, non certifié. Aucun staging ni déploiement.

## Références de conception (pas de copie d'interface)

- [Oracle PeopleSoft — répondre à une proposition d'admission](https://docs.oracle.com/en/applications/peoplesoft/campus-solutions/9.2.038/campus-self-service/accepting-or-declining-admission.html) : distinguer admission et inscription.
- [Frappe Education — Program Enrollment](https://docs.frappe.io/education/program-enrollment) : rattachement à un programme et à une année.
- [UNILU — résultats d'admission 2026-2027](https://www.unilu.ac.cd/resultats-du-test-dadmission-pour-lannee-academique-2026-2027/) : distinguer choix initial et orientation éventuelle. L'institut pilote de Daniel n'est pas identifié comme l'UNILU ; la réorientation ne doit pas être inventée ni effacer le choix initial.
- [UNILU — orientation et processus](https://www.unilu.ac.cd/orientation-a-lunilu-services-dinfo-etudes/) : préinscription, inscription et réinscription distinctes.

## Politique minimale du pilote

Le candidat gère uniquement son propre dossier. Les responsables d'admissions
(owner, rector, admin, academic_admin) gèrent l'établissement ; les gestionnaires
de faculté opèrent uniquement dans leur sous-arbre. Le dossier étudiant complet
(contenant données d'identité, historiques administratifs) est réservé aux
responsables de scolarité (owner/rector/admin/academic_admin) et à l'étudiant
concerné. Aucun accès général du professeur, de l'auditeur ou du gestionnaire
de faculté aux dossiers complets. Une projection pédagogique distincte peut
ensuite répondre à leurs besoins sans exposer les pièces d'identité.
La décision et la matriculation ne sont pas la même opération. Un matricule est
attribué par le serveur au moment de la première inscription ; la réinscription
utilise le même matricule. Les règles exactes du futur institut seront revues
avec les formulaires vierges et personnes autorisées avant toute mise en service.

## Portée de recette à réaliser

| Parcours | Preuves attendues |
|---|---|
| Campagnes | programme/année/maquette publiée, brouillon, modification, pièces requises, validation, publication, fermeture, archivage |
| Candidature | recherche campagne, formulaire, consentements, pièces, dépôt, reprise après perte réseau, remplacement/suppression, soumission, retrait, suivi |
| Instruction | file tenant/faculté, prise en charge, attribution, lecture privée des pièces, vérification, demande de correction, resoumission, décision, commission/vote/quorum, historique |
| Scolarité | dossier inscrit seulement après admission et promotion compatible, identifiant unique, correction d'identité justifiée, suspension/réactivation, inscription annuelle et clôture/réinscription, cours associés |
| Étudiant | propre dossier uniquement, états et historique, aucune donnée d'un tiers |
| Offline | aucune décision officielle simulée hors connexion, aucune pièce privée persistée automatiquement, reprise via lecture serveur et contrôle d'autorisation |
| Sécurité | JWT réel, profils et établissements différents, refus de droits/scope, session révoquée, absence de stockage privé PWA, convergence avec PostgreSQL réel. |

## Première tranche backend

Les tests de régression du lot 2 ont reproduit un accès inter-facultés, l'accès
au dossier complet par certains rôles non habilités, la réouverture d'un dossier
admis, l'échec de resoumission causé par l'unicité d'une seule empreinte et la
contradiction du retrait après admission. Tests rouges puis verts sur base de
test locale SQLite et HTTP avec JWT réel. Migration 0104 additive préserve
les empreintes par version. Les nouvelles lectures professionnelles sont
restreintes par serveur, les pièces sont vérifiées par digest et sans cache.
Il faut encore valider le déploiement de migration sur PostgreSQL, les courses
concurrentes, tous les écrans et le robot réel. Aucun résultat global annoncé.

## Vérifications de développement (28 décembre)

- PostgreSQL 17.12 isolé : les 104 migrations SQL ont été exécutées dans une base
  neuve, y compris une simulation d'une empreinte historique avant 0104 et
  l'insertion d'une deuxième empreinte après migration. Les deux lignes étaient
  présentes (aucune suppression).
- Tests PostgreSQL réels : 15 réussis sur le premier passage du périmètre
  sécurité/HTTP et concurrence décision/retrait et capacité.
- La première recette Flutter Web a réellement créé et publié une campagne,
  soumis une candidature avec consentements et dépôt de document, et découvert
  un défaut de sélection accessible côté robot. Le contrôle ne compte pas comme
  recette globale réussie. Une nouvelle recette a ensuite franchi l'instruction,
  la correction, la commission et la matriculation. Elle doit se terminer et
  être rejouée sur la version finale.
- La grille de permissions Flutter confirme que le dossier étudiant personnel
  ne donne pas d'accès à la navigation administrative. Les tests de révocation
  refusent la lecture administrative avant toute requête, ou effacent la liste
  affichée quand les droits changent avant une commande.

Les votes de commission sont des recommandations et le quorum est affiché ;
l'autorité de décision demeure la scolarité. La validation métier et juridique
de l'institut pilote reste nécessaire avant usage réel (consentements, quotas,
réorientation, périodes de correction, rôle des commissions et modalités des
frais). Aucun débit ni paiement réel dans ce lot. L'état du dossier académique
n'est pas une révocation automatique de la session ou de tous les accès Campus,
qui restent sous la gouvernance distincte du Lot 1.

### Première recette complète

La version GitHub `1316c78` a réussi le parcours Flutter Web réel le 28 décembre
(2 min 24 s, PostgreSQL 17.12, navigateur Chromium, 390 × 844 et 1440 × 1000).
Le journal consigne 31 mutations vérifiées, 3 fichiers déposés depuis
l'interface, 3 refus d'accès, ainsi que deux inscriptions persistées avec le
même matricule. Aucun incident JavaScript non géré. Le PDF fictif a effectivement
été rendu ; la coupure réseau a effacé le dossier privé et une nouvelle lecture
autorisée a réussi après reconnexion. Le robot de la PR #47 a également réussi
sur GitHub Actions (PostgreSQL 16). La suite locale complète de cette version
a donné 1 732 tests backend réussis, 41 ignorés, 188 Flutter réussis, 16 tests
PostgreSQL réels réussis (y compris trois scénarios concurrents).

L'inspection des captures a montré un défaut de lisibilité : deux inscriptions
faites le même jour ne montraient pas leurs années différentes. Le test de
projection a échoué sur le champ absent, puis réussi après l'ajout des libellés
de l'année et de la promotion via le port de lecture Campus. Le formulaire
utilise désormais des libellés français pour la modalité. La recette finale
inclut la vérification de ces libellés et le retrait d'une candidature distincte.
Seul le parcours d'admission est validé jusqu'ici, pas l'ensemble du logiciel.
L'audit de dépendances Pillow reste indépendant et bloquant pour la publication.
Les demandes de police Web de secours observées constituent encore un point
de vérification hors ligne sur le téléphone physique ; aucune dépendance
CanvasKit CDN n'était nécessaire au parcours.
