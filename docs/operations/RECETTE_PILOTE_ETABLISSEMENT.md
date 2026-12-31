# EduNova — recette universitaire sans cours privés

Le premier institut pilote reste un établissement volontaire ; cette recette
utilise uniquement une université fictive et une base de test isolée.
Aucun fichier réel de Daniel, aucune clé IA, aucune transaction financière
réelle ne sont nécessaires. Ne jamais pointer les robots vers un serveur de
production.

## Parcours de préparation

Dans le client Flutter, se connecter avec un compte responsable de test,
ouvrir **Mon université**, créer l'établissement fictif, puis configurer
l'organisation académique. Choisir une faculté, une filière, une année
académique et une promotion. Renseigner le curriculum et les matières sans
importer d'archive. La publication d'un curriculum est une action séparée de
la simple création de ses matières.

Inviter un enseignant et un étudiant avec leurs identifiants de comptes de
test. Chacun accepte l'invitation dans son propre compte. Le rôle et
l'établissement sont toujours vérifiés par le serveur : changer un écran,
un identifiant d'URL ou un cache n'accorde aucun droit supplémentaire.

Pour la démonstration institutionnelle complète (admission, matricule,
offre de cours, inscription, ressource, frais de scolarité), utiliser le
scénario automatisé ci-dessous. Ne pas confondre inscription directe dans
une promotion et admission administrative : cette dernière valide et
matricule le candidat selon les règles du dossier.

## Robot reproductible

Depuis la racine du dépôt, installer les dépendances du backend dans un
environnement virtuel, puis :

```sh
cd services/api
python -m pytest -q tests/test_university_pilot_journey.py
```

Le test utilise les requêtes HTTP réelles de l'application, des comptes
fictifs indépendants, la base de test configurée par `conftest.py` et un
fournisseur de paiement sandbox. Il vérifie :

- création de la structure et des matières, publication du programme ;
- candidature, consentements, décision et matricule, sans doublon ;
- enseignant désigné et publication contrôlée d'une ressource fictive ;
- refus d'accès aux dossiers et ressources d'un autre compte ;
- paiement simulé en attente, signature incorrecte refusée, callback valide
  et replay sans double encaissement ;
- soumission d'une opération en file de synchronisation et replay sans
  duplication.

La CI Phase 21 rejoue ce scénario avec PostgreSQL 16, en complément des tests
Flutter, des parcours web, des contrôles multi-comptes et du robot étudiant.
La soumission/retransmission d'une opération API **n'est pas** la preuve
d'une utilisation réelle en mode avion sur un téléphone.

## Fiche de recette physique (à renseigner, jamais précochée)

| Mesure | Téléphone 1 | Téléphone 2 |
| --- | --- | --- |
| Modèle, Android, RAM libre | À renseigner | À renseigner |
| SHA-256 de l'APK testé | À renseigner | À renseigner |
| Délai premier lancement à froid (3 essais) | Non testé | Non testé |
| Délai ouverture d'un écran Campus (3 essais) | Non testé | Non testé |
| Connexion lente, chargement et reprise | Non testé | Non testé |
| Téléchargement d'un pack synthétique, lecture PDF et cartes | Non testé | Non testé |
| Mode avion, redémarrage, lecture audio locale (voix française installée) | Non testé | Non testé |
| Reconnexion, progression unique, retrait d'accès respecté | Non testé | Non testé |
| Second compte : pas de données privées du premier | Non testé | Non testé |
| Délai d'ouverture des supports et taille du téléchargement | Non testé | Non testé |

Chronométrer depuis l'action utilisateur jusqu'au contenu réellement
utilisable ; noter le réseau, l'appareil, la taille du support et le résultat
des trois essais. Les mesures CI et SQLite ne sont pas des mesures Samsung
A06. Corriger toute fuite, perte ou blocage avant l'ouverture du pilote.

## Décision de lancement

- Les tests techniques doivent réussir sur le SHA précis à évaluer.
- Les véritables cours restent hors Git et hors CI, jusqu'à validation des
  droits et de la qualité pédagogique.
- Un contrat marchand et une intégration opérateur testée sont nécessaires
  avant les abonnements réels. Les frais de scolarité ne doivent pas être
  encaissés sur le compte personnel du développeur. L'abonnement EduNova est
  distinct de ces frais.
- L'audit des dépendances, les sauvegardes, l'HTTPS, la recette physique et
  la signature doivent être évalués selon le
  [runbook du pilote contrôlé](PHASE22_PILOT_RUNBOOK.md).
- Le contrôle Pillow 13.0.0 reste bloquant tant qu'il n'est pas corrigé.
  Aucun paiement réel, compte réel ni déploiement public ne résulte de cette recette.
