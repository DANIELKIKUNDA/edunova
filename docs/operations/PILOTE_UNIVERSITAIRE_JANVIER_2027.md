# EduNova — objectif pilote universitaire (janvier 2027)

## Périmètre

Une promotion, un établissement volontaire, quelques cours dont les droits de
diffusion et les versions sont confirmés. Les autres fonctions universitaires
restent disponibles mais ne conditionnent pas la première démonstration. Le
pilote n'est pas une autorisation de mise en production générale.

### Parcours à démontrer

Pour la configuration de l’établissement et le robot institutionnel avant
l’import des vrais supports, suivre la [recette pilote établissement](RECETTE_PILOTE_ETABLISSEMENT.md).

1. Le responsable sélectionne un cours depuis son ordinateur. Le ZIP de
   médecine reste hors Git et hors des artefacts de CI. L'inventaire local
   permet de distinguer les niveaux et doublons avant toute importation.
2. Le responsable associe un établissement, un niveau, une matière et la
   version du support. La préparation de ce support (PDF, texte extrait,
   résumé, exercices, QCM, cartes) ne doit pas être confondue avec sa publication.
3. Une génération est effectuée au plus une fois par version et profil de
   contenu, sauf reprise explicitement demandée. L'absence de clé ou le quota
   épuisé n'empêche pas le parcours de préparation manuelle. Les erreurs ne
   publient aucun résultat partiel.
4. Un enseignant relit les citations, réponses, explications, unités et
   formules, puis approuve expressément la publication. En médecine, seul
   un enseignant qualifié peut approuver les contenus ; aucun conseil clinique
   individuel ne doit être généré à partir des dossiers de patients.
5. L'étudiant ouvre le cours publié, télécharge le contenu, utilise les cartes,
   répond à un QCM, lance le résumé audio, puis recommence hors connexion.
   La reprise de réseau ne doit pas créer de réponse ou progression en double.
6. Un second compte ne voit pas les contenus privés du premier. Le retrait
   d'un contenu non autorisé est vérifié, y compris la copie locale lorsque
   la synchronisation redevient possible.

### Critères d'acceptation

| Contrôle | Preuve attendue |
|---|---|
| Import local | Archive synthétique, contrôle des noms/tailles, refus des chemins sortants et contenu réellement lisible |
| Qualité | Cas de référence avec réponses connues par discipline ; fausses citations et résultats incohérents signalés ; revue humaine obligatoire |
| Coût | Nombre d'appels, jetons si reçus du fournisseur, coût estimé distinct de la facturation, zéro appel lors de la relecture d'un pack publié |
| Sécurité | Tests d'accès avec deux comptes et deux établissements ; CI et audit dépendances sans dissimulation d'alerte |
| Hors ligne | Essais physiques Android en mode avion après téléchargement et après redémarrage, puis reprise réseau |
| Licence | Droits des cours confirmés par le responsable, source et version conservées ; aucune archive de cours ni clé API dans Git |
| Paiements | Le bac à sable sert uniquement aux essais. Aucun paiement réel tant que l'adaptateur marchand et le contrat ne sont pas validés. |

### Calendrier de décision

- Semaine 1 : environnement pilote reproductible, import local, chaîne de
  génération/validation, premières corrections et tests automatisés.
- Semaine 2 : préparer trois à cinq supports autorisés, les relire, valider
  leur consultation et tester les coûts des fournisseurs sur les mêmes exemples.
- Semaine 3 : installation sur de vrais téléphones Android, réception et suivi
  d'un petit groupe d'étudiants, corrections prioritaires.
- Semaine 4 : démonstration à l'établissement, bilan des retours,
  décision de poursuivre ou de réduire le périmètre. Préparer les paiements,
  sans les activer avant validation contractuelle.

## Blocage de sécurité déjà identifié

Au 27 décembre 2026, l'audit de dépendances signale Pillow 13.0.0
(CVE-2026-137940). Le dernier CI du commit de départ est distinct de la
certification de production. Le Dockerfile supprime déjà ImageMath et son
extension compilée, avec une assertion à la construction. Cette mitigation
réduit l'exposition à ce vecteur mais ne constitue pas une mise à jour de
dépendance. Les versions officielles publiées observées s'arrêtent à 13.0.0 ;
le correctif annoncé est 13.1.0. Ne pas masquer l'alerte ni assouplir les
contrôles pour obtenir un résultat vert. Dès disponibilité de la version
corrigée, vérifier l'avis, épingler cette version, retirer la mitigation
devenue inutile et relancer les tests OCR/PDF et les audits.

Source : https://github.com/advisories/GHSA-rr9w-vmjp-9cg9

Le [runbook de mise en service](PILOT_GO_LIVE.md) demeure la liste des
prérequis propriétaires (domaine, HTTPS, signature, essais physiques, opérateur
Mobile Money). Un résultat vert des tests automatiques n'est pas un GO public.
