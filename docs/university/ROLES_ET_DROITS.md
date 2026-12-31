# Fonctions, permissions et règles : chaque établissement s'organise

EduNova fournit les capacités. L'établissement décide qui les reçoit, sous quel nom, et pour quelle partie.

## Quatre notions

- **Permission** : une case à cocher, décrite dans `access_control/domain/catalog.py`. Une case n'existe que si le serveur la respecte vraiment.
- **Fonction** : un nom et des cases cochées. EduNova propose un point de départ (Recteur, Apparitorat, Caissier...). L'établissement renomme, coche, décoche ou crée une fonction.
- **Portée** : une fonction ajoutée à une personne vaut pour tout l'établissement, ou pour une section, une faculté ou une filière.
- **Règle de blocage** (`student_holds`) : pour chaque situation (paiement en retard, livre non rendu), ce qu'elle empêche. Rien n'est bloqué au départ.
- **Blocage posé à la main** : un motif, des démarches, une date de fin facultative. On le lève avec un motif ; il n'est jamais effacé.
- **Dérogation** : un étudiant passe malgré un blocage, pour des démarches précises et jusqu'à une date.

## Garde-fous

- Personne ne donne, ne modifie ni ne retire un pouvoir qu'il ne possède pas lui-même.
- Les droits du responsable de l'établissement et de l'étudiant sont fixes : impossible de s'enfermer dehors.
- Une fonction limitée à une unité ne donne que des droits qui savent respecter cette limite.
- Chaque changement est tracé (qui, quand, cases ajoutées et retirées). Deux personnes ne peuvent pas s'écraser.
- Un étudiant ne reçoit pas de fonction du personnel ; il lit tout son propre dossier.

- Certains couples de droits (encaisser et rembourser, saisir et déverrouiller les cotes...) affichent un avertissement, sans interdire : un petit institut n'a parfois qu'une seule personne.

## Tous les modules obéissent aux cases

186 permissions, rangées par module puis par groupe. Aucun module universitaire ne décide à partir d'une liste de rôles : un test le vérifie, un autre vérifie que chaque case est utilisée par le serveur.
L'écran cache les boutons que la personne ne peut pas utiliser, mais c'est toujours le serveur qui refuse.

## Ajouter une permission

1. La décrire dans `catalog.py` : libellé, module, groupe, fonctions de départ, portée, dépendances.
2. La faire respecter par le serveur (`rights.allows(...)` ou `may(...)`).
3. Ajouter `needs:` au bouton concerné dans l'application.

## Ce qu'un blocage arrête

Réinscription, consultation de ses propres résultats, attestation, relevé de cotes, diplôme, nouvel emprunt à la bibliothèque. Un étudiant voit toujours la raison du blocage.
