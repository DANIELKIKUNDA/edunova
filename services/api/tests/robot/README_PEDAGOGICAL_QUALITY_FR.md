# Robot de qualité pédagogique – pilote universitaire EduNova

## Exécution sans clé API et sans coût

Depuis la racine du dépôt, dans un environnement Python 3.12 contenant les
dépendances de `services/api/requirements.txt` :

```bash
cd services/api
python -m pytest -v tests/robot/test_pedagogical_quality_robot.py
```

Les tests utilisent la base SQLite temporaire de la suite et des comptes
fictifs. Ils fabriquent cinq PDF originaux de quelques lignes : Java (types
primitifs et références, dont les variables locales non initialisées), maths
(aire), physique (distance à vitesse constante), biologie cellulaire non
clinique. Aucun cours réel, aucun secret, aucune requête réseau vers un modèle.
Le client de test appelle les vrais endpoints d'ingestion, de préparation,
de génération et de consultation des supports ; les réponses du modèle sont
simulées par des réponses JSON prédéterminées. Le prérequis de publication
éditoriale est installé explicitement dans la base de test, car le processus
éditorial complet est déjà couvert par les tests dédiés.

## Les contrôles

| Vérification | Attendu |
|---|---|
| PDF → préparation → attente de relecture → publication explicite → consultation | Les éléments et leurs réponses contrôlées arrivent à l'étudiant. |
| Citation absente, citation JSON de mauvais type, nombre absent du cours, cinq propositions identiques, lettre invalide, barème invalide | L'import préparé retourne 422, intégralement, sans enregistrer un travail partiellement accepté. |
| Génération simulée avec de fausses affirmations, références mal formées, réponses ambiguës, mauvaises lettres, mauvaises réponses écrites | Les éléments refusés disparaissent ; les éléments corrects restent disponibles pour la relecture. |
| Relance d'un travail achevé | Aucune nouvelle génération. |
| Autorisation et publication | Aucun support étudiant avant la publication explicite ; un étudiant ne peut pas publier. |
| Citation réelle mais affirmation sémantiquement fausse, ou nombre réel placé dans une réponse fausse | Les cas sont signalés par la clé de référence du robot, **pas nécessairement par le validateur actuel** ; ils restent en attente de relecture. |

## Limites

Ce robot mesure la robustesse du parcours et de l'acceptation de contenu sur des
exemples déterministes. Il ne mesure ni la qualité réelle de Gemini, DeepSeek
ou OpenAI ni le taux d'erreur sur les cours universitaires. Une note de 100 au
validateur indique que ses contrôles techniques ont passé, pas que le cours est
scientifiquement exact. Une citation valide ne prouve pas que l'affirmation
en découle ; un nombre présent dans la source ne prouve pas le calcul.
La vérification humaine du fond reste obligatoire, particulièrement en médecine.

Pour évaluer un modèle réel, utiliser des supports synthétiques ou autorisés,
une clé configurée hors du dépôt, un budget explicite, les mêmes questions et
une grille de correction revue par un enseignant compétent. Mesurer séparément
les erreurs factuelles, omissions, citations, qualité des distracteurs,
explications, durée et coût. Aucun verdict simulé ne constitue un essai d'un
fournisseur réel.
