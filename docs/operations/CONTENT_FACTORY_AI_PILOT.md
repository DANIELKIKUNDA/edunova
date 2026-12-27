# EduNova — choix facultatif d'un fournisseur IA pour le pilote universitaire

Le pilote peut fonctionner **sans fournisseur IA** : BDD, lecteur, révision, import de supports
préparés et publiés par le Studio. Les supports générés restent des brouillons avec des preuves
de page ; aucune publication automatique. Le professeur doit vérifier la justesse pédagogique.

## Configurer un seul fournisseur à la fois

Modifier uniquement les variables d'environnement du serveur, dans un fichier privé hors Git.
Ne jamais mettre une clé dans Flutter, les sources ou une commande destinée à un élève.
L'adaptateur utilise une requête non-streaming `POST /chat/completions`, avec les messages
`system` et `user`, un Bearer token, et un modèle explicitement choisi.

| Préréglage | URL HTTPS prédéfinie |
|---|---|
| `gemini` | `https://generativelanguage.googleapis.com/v1beta/openai` |
| `deepseek` | `https://api.deepseek.com` |
| `openai` | `https://api.openai.com/v1` |
| `compatible` | une URL HTTPS de confiance fournie par l'exploitant |

Les trois préréglages bloquent un changement d'hôte ou de chemin, afin de ne pas envoyer
la clé à un autre service. Le mode compatible refuse HTTP, identifiants et secrets dans
l'URL, fragments et requêtes, ainsi que les redirections de transport.

Documentation officielle : [Gemini](https://ai.google.dev/gemini-api/docs/openai),
[DeepSeek](https://api-docs.deepseek.com/), [OpenAI](https://platform.openai.com/docs/api-reference/chat/create).
Choisir dans la documentation du fournisseur un modèle texte compatible Chat Completions et
vérifier ses conditions, sa disponibilité, ses quotas et ses tarifs. Aucun modèle n'est réservé,
aucune clé n'est fournie, aucun coût réel n'a été testé ou autorisé.

Exemple de configuration **incomplète exprès** : garder la clé et le budget à zéro jusqu'à
l'accord du responsable concernant le coût et le transfert de données.
```dotenv
CONTENT_FACTORY_AI_ENABLED=true
CONTENT_FACTORY_AI_PRESET=gemini
CONTENT_FACTORY_AI_MODEL=
CONTENT_FACTORY_AI_API_KEY_ENV=EDUNOVA_GEMINI_KEY
EDUNOVA_GEMINI_KEY=
CONTENT_FACTORY_AI_DAILY_CALL_LIMIT=0
AI_DAILY_CREDIT_BUDGET=0
```
Avec des champs obligatoires incomplets, le démarrage refuse la configuration plutôt
que de choisir un autre fournisseur. Pour garder le mode local, mettre
`CONTENT_FACTORY_AI_ENABLED=false`. Les anciennes variables BASE_URL/MODEL/API_KEY
restent comprises si ENABLED est absent, mais le budget journalier par défaut de zéro
empêche tout appel distant.

Le catalogue étudiant `AI_PROVIDERS_JSON` accepte aussi `"preset":"gemini"`,
`"preset":"deepseek"`, ou `"preset":"openai"` en remplacement de `base_url`.
Il conserve `api_key_env` et la liste de modèles/capacités. Le préréglage du catalogue
et celui du Studio restent indépendants : définir l'un ne déclenche pas d'appels de l'autre.
L'environnement development/test du compagnon étudiant utilise encore son fournisseur simulé.

## Contrôler la dépense

| Variable | Par défaut | Effet |
|---|---:|---|
| CONTENT_FACTORY_AI_DAILY_CALL_LIMIT | 0 | plafond des appels tentés par jour UTC (écriture et relectures) |
| AI_DAILY_CREDIT_BUDGET | 0 en préproduction/production | garde globale existante des crédits, après inclusion des appels du Studio |
| CONTENT_FACTORY_AI_CREDITS_PER_CALL | 1 | unité interne réservée par appel du Studio |
| CONTENT_FACTORY_AI_MAX_CALLS_PER_RUN | 18 | borne par tentative de transformation |
| CONTENT_FACTORY_AI_MAX_INPUT_BYTES | 24000 | taille UTF-8 du couple system/user |
| CONTENT_FACTORY_AI_MAX_OUTPUT_TOKENS | 2000 | borne demandée au fournisseur |
| CONTENT_FACTORY_AI_TIMEOUT_SECONDS | 60 | délai de transport HTTP |
| CONTENT_FACTORY_LEASE_SECONDS | 3600 | durée du bail ; doit couvrir la borne d'appels et délai |
| CONTENT_FACTORY_AI_TOKEN_PARAMETER | max_tokens | utiliser max_completion_tokens si le modèle le requiert |
| CONTENT_FACTORY_AI_OMIT_TEMPERATURE | false | true pour un modèle qui refuse temperature |

Le Studio applique les deux plafonds journaliers avant le transport.
Dans un environnement de préproduction/production, Redis partage la garde journalière
entre l'API et les workers ; il faut le conserver et l'exploiter de manière fiable.
Le mode de développement utilise une garde en mémoire, remise à zéro au redémarrage :
ne pas l'utiliser pour une exploitation payante multi-processus.
Un appel qui a pu être facturé, même en erreur ou réponse illisible, reste comptabilisé.
Une panne du budget ne déclenche aucun appel. L'adaptateur n'essaye pas automatiquement
un autre modèle ou fournisseur : la récupération relève d'un opérateur. Ces plafonds ne
sont **pas des plafonds monétaires** : le tarif exact reste celui du fournisseur.
Une demande trop volumineuse est rejetée avant tout appel ; scinder alors le cours en chapitres
sans perdre ni réutiliser de preuve provenant d'un autre cours.

## Confidentialité et réutilisation

Le texte extrait du cours et des questions de vérification est envoyé, jamais le fichier
PDF complet. Par défaut, seuls les cours de risque standard dont les droits d'usage
sont autorisés ou publics, contrôlés dans les métadonnées d'ingestion et le Studio courant,
peuvent être envoyés par l'adaptateur distant. Le pilote n'autorise jamais les documents
personnels de l'étudiant, les dossiers patients ou les contenus classés `high_stakes`.
La médecine académique seule reste bloquée par défaut ;
voir l'exception volontaire ci-dessous.
L'exploitant doit vérifier séparément qu'il a le droit de transférer ces extraits
au fournisseur, ainsi que les règles de confidentialité et de conservation de ce service.

Le Studio réutilise une transformation existante du même document et des mêmes familles
de contenus, y compris lors d'une nouvelle demande identique. Un run terminé n'appelle
pas une seconde fois le fournisseur. Au sein d'une tentative seulement, un message
strictement identique est mémorisé en mémoire. Aucun cache de contenu n'est partagé entre
les documents. Le mode choisi lors de la création du run n'est jamais remplacé silencieusement
par le réglage courant : les anciens runs déterministes restent locaux, un run IA exige
toujours son adaptateur. L'empreinte du document est vérifiée au traitement IA.

Les appels distants ont lieu après la validation et la persistance du bail, hors transaction
de base de données. Une demande concurrente ne peut pas faire le même travail en parallèle.
Un traitement IA qui échoue ou dont le bail expire ne redémarre pas automatiquement :
le responsable doit consulter la cause et relancer volontairement, sachant qu'un appel
précédent a pu être facturé. Les runs locaux gardent leur récupération automatique.

## Essais de recette

1. Créer un cours original non personnel (mathématiques, par exemple), et l'importer dans le Studio.
2. En mode sans IA, préparer/relire les supports avant publication.
3. Une fois le fournisseur et le budget autorisés, tester un petit chapitre, puis vérifier la
   provenance de chaque résultat, la concordance scientifique et le nombre d'appels.
4. Refaire une demande identique : elle retrouve le même run sans nouvelle génération.
5. Vérifier qu'un budget à zéro bloque réellement l'envoi. Ne jamais remplacer les clés de
   production par celles des tests, ni autoriser en avance des dépenses ou du contenu réel.

Les tests automatiques de livraison utilisent uniquement une fausse réponse HTTP locale ;
ils prouvent les contrats, la concurrence, les refus et les budgets, **pas** l'accessibilité
actuelle des comptes, la qualité réelle d'un fournisseur, ni ses tarifs.

## Exception facultative : médecine académique, brouillons uniquement

Ce mode est désactivé par défaut : `CONTENT_FACTORY_AI_ALLOW_ACADEMIC_MEDICINE=false`.
Il ne doit être activé qu'après une décision du responsable sur les conditions du fournisseur,
les autorisations de transfert, la protection des données et la qualification effective
des humains chargés de relire les supports. Il ne rend jamais admissibles des dossiers
patients, des données personnelles, des avis cliniques individualisés ou des contenus
`high_stakes`, même si l'opérateur active la variable. Il ne détecte pas automatiquement
toutes les données personnelles : le filtrage local de marqueurs évidents est une
seconde barrière conservatrice, non une preuve d'anonymisation. En cas de doute,
ne pas envoyer le texte et utiliser la préparation locale.

Pour chaque source de cours classée `medical`, dont les droits sont autorisés ou publics :

1. Un membre distinct de l'auteur, désigné `reviewer` et actif, vérifie le document source
   exact et sa révision dans le Studio, notamment l'absence de données personnelles,
   sa justesse et les autres points de la checklist médicale existante. L'exploitant
   doit vérifier sa qualification réelle : le logiciel n'authentifie pas un diplôme.
2. Le demandeur confirme explicitement les cinq déclarations du consentement
   `remote_medical_consent` (finalité académique générale, absence de dossiers patients/données
   personnelles, absence d'avis individuel, droits de transfert, relecture qualifiée confirmée).
   L'absence ou une valeur fausse ne donne aucune permission.
3. Le serveur vérifie le document d'ingestion, l'empreinte, la révision éditoriale approuvée
   ou publiée, la checklist médicale et le relecteur distinct. Il enregistre les attestations,
   identifiants de révision/relecture, auteur du consentement, horodatage, empreinte du
   fournisseur choisi et empreinte de la source, sans contenu confidentiel ni clé.
   Le budget et le consentement sont revérifiés avant toute demande distante ; un changement
   de source, de relecteur, de révision, de fournisseur ou de configuration bloque le traitement.
4. Une transformation IA médicale reste un **brouillon non publiable directement**. Il faut
   faire une relecture médicale compétente de chaque élément et de sa preuve, corriger
   les erreurs, puis préparer manuellement une ressource validée via la chaîne éditoriale
   habituelle et l'import de supports préparés. Respecter les règles existantes de relecture
   et publication distinctes, ainsi que les droits du cours. Ne pas utiliser un import
   préparé pour contourner la relecture. Aucun nouveau mécanisme de certification de
   qualification professionnelle n'est revendiqué.

Le code et les tests simulent cette procédure sur un texte académique neutre, sans contenu
médical réel, dossier de patient, clé ou appel fournisseur. Le contrôle local des marqueurs
évidents est aussi appliqué aux réponses et aux extraits des relectures distantes ; il ne
remplace en aucun cas la vérification humaine d'absence de données personnelles.
