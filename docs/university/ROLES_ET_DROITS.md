# Fonctions, permissions et règles : chaque établissement s'organise

EduNova fournit les capacités. L'établissement décide qui les reçoit, sous quel nom, et pour quelle partie.

## Quatre notions

- **Permission** : une case à cocher, décrite dans `access_control/domain/catalog.py`. Une case n'existe que si le serveur la respecte vraiment.
- **Fonction** : un nom et des cases cochées. EduNova propose un point de départ (Recteur, Apparitorat, Caissier...). L'établissement renomme, coche, décoche ou crée une fonction.
- **Portée** : une fonction ajoutée à une personne vaut pour tout l'établissement, ou pour une section, une faculté ou une filière.
- **Règle de blocage** (`student_holds`) : ce qu'un paiement en retard empêche. Rien n'est bloqué au départ.

## Garde-fous

- Personne ne donne, ne modifie ni ne retire un pouvoir qu'il ne possède pas lui-même.
- Les droits du responsable de l'établissement et de l'étudiant sont fixes : impossible de s'enfermer dehors.
- Une fonction limitée à une unité ne donne que des droits qui savent respecter cette limite.
- Chaque changement est tracé (qui, quand, cases ajoutées et retirées). Deux personnes ne peuvent pas s'écraser.
- Un étudiant ne reçoit pas de fonction du personnel ; il lit tout son propre dossier.

## Modules qui obéissent aux cases aujourd'hui

Dossier étudiant, inscriptions, demandes, documents officiels, finances, réglages.

## Modules encore réglés par le rôle

Admissions, cours et présences, cotes, jury, bibliothèque, événements, analyses, structure de l'établissement.
Ils suivront le même chemin : ajouter la permission au catalogue, puis remplacer la liste de rôles par `rights.allows(...)`.
