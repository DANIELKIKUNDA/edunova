# Pilote universitaire : relier une archive de cours privée

Le ZIP de médecine (Bac 1 à Master 2) reste **sur l'ordinateur autorisé**. Ne pas le
copier dans le dépôt, GitHub, les rapports CI ou une API IA. Le programme ne modifie
jamais l'archive ; il lit son inventaire et les empreintes SHA-256 des documents.

## Première utilisation (Windows / PowerShell)

1. Conserver le ZIP et l'inventaire dans un répertoire privé, hors de tous les
   dépôts Git (et hors de synchronisation cloud non autorisée). Exemples à
   adapter à vos noms de dossiers. Depuis la racine du clone EduNova :

   ```powershell
   $archive = "$env:USERPROFILE\Documents\CoursMedecine\cours-medecine.zip"
   $inventaire = "$env:USERPROFILE\Documents\CoursMedecine\inventaire.json"
   py -3.13 scripts/import_course_archive.py inventory $archive --output $inventaire
   ```

   Si une autre version CPython (3.11+) est installée, remplacer `py -3.13` par
   `python`. Aucun paquet ni clé IA requis. Le programme affiche l'avancement
   tous les 25 fichiers et compte les documents prêts, doublons et refusés.
   Ne pas effacer l'ancien inventaire pour masquer un écart : conserver une nouvelle
   version en donnant un autre chemin.

2. Rechercher une promotion, puis choisir seulement les documents dont vous
   avez vérifié le contenu et le droit d'importer/diffuser :

   ```powershell
   py -3.13 scripts/import_course_archive.py show $inventaire --contains "BAC1"
   ```

   Le filtre recherche le nom tel qu'il figure dans le ZIP (par exemple
   `Bac 1` si le dossier porte ce nom). Le numéro à gauche est l'identifiant
   de l'entrée du ZIP dans cet inventaire ; choisir les numéros propres
   à la promotion et au cours. Aucun classement académique n'est deviné.

3. **Chemin recommandé sans jeton ni commandes réseau** : créer un dossier
   de préparation privé pour ces seules sources. Exemple avec les ID 10 et 17
   (remplacer par les vrais ID retenus) :

   ```powershell
   $lot = "$env:USERPROFILE\Documents\CoursMedecine\Pilote-BAC1"
   py -3.13 scripts/import_course_archive.py stage $archive --manifest $inventaire --select 10 17 --output-dir $lot --confirm-rights-and-no-patient-data
   ```

   N'utiliser cette confirmation que lorsque les autorisations ont été
   vérifiées et que les documents ne contiennent pas de données patient,
   dossiers cliniques réels ni données personnelles non autorisées. L'absence
   de données personnelles **ne peut pas être certifiée par ce script**.
   Une nouvelle empreinte différente entraîne un refus avant toute préparation.
   Le dossier de sortie doit être nouveau. Sur Windows, vérifier en plus les
   permissions du dossier parent et l'absence de synchronisation automatique.

4. Ouvrir EduNova Studio. Dans **Ingestion**, créer un lot brouillon pour
   ce niveau, avec type « cours », risque « médical », programme/faculté,
   semestre et statut de droits documenté. Importer les fichiers locaux du
   dossier préparé. Vérifier le rapport avant de lancer le lot. Le moteur
   documentaire existant effectue les vrais contrôles (PDF, antivirus,
   taille/pages, OCR, empreintes et doublons) et produit les sources éditoriales.
   L'antivirus réel exige ClamAV : l'adaptateur de développement ne certifie
   pas les fichiers. Tester et activer le scanner avant d'accepter le corpus.
   Une ingestion réussie n'est pas une publication : validation pédagogique
   et scientifique séparée, contrôle des références et droits, puis publication
   par des rôles autorisés. La médecine requiert des personnes compétentes pour
   la revue, et pas une simple validation de forme par un modèle.

## Alternative pour un agent : import direct dans un lot Studio local

Avec une API EduNova déjà démarrée sur le PC :

```powershell
py -3.13 scripts/import_course_archive.py upload $archive --manifest $inventaire --select 10 17 --batch-id "IDENTIFIANT-UUID-DU-LOT" --level BAC1 --confirm-rights-and-no-patient-data
```

Le jeton temporaire d'un compte Studio autorisé (éditeur/owner) est demandé
sans affichage. Ne pas coller un secret dans une commande, un fichier, un
message ou un rapport. La CLI ne contacte que l'adresse locale
`http://127.0.0.1:8000` (modifiable par `--api-url` uniquement vers localhost).
Ne pas pointer vers un proxy ou une instance non autorisée. Elle vérifie côté
API le lot en état brouillon, le risque médical, le niveau, le type, les
droits (autorisé/domaine public/usage interne) et une note de droits non vide.
Si l'ingestion locale est configurée pour stocker sur un bucket distant,
vérifier l'autorisation de ce stockage avant de choisir l'option upload.

Ce chemin réutilise strictement `GET /v1/ingestion/batches/{id}` et
`POST /v1/ingestion/batches/{id}/files`, sans nouvel endpoint, sans démarrage
du worker ni publication. Il ne contacte aucun fournisseur de modèle IA.
Les empreintes de fichiers servent de clés d'idempotence : après une
interruption on peut relancer la même sélection et le même lot. Un document
refusé par le serveur stoppe la série ; certains documents antérieurs peuvent
déjà être enregistrés dans le lot (vérifier Studio). Une erreur de session
exige un nouveau jeton, pas une modification des protections.

## Limites volontaires

- ZIP normal et ZIP64 monovolume, maximum 8 Gio compressés, 20 000 entrées,
  annuaire central de 32 Mio, données à lire au maximum 12 Gio. En cas de
  dépassement, scinder le corpus localement.
- Décrochage des fichiers trop gros (>80 Mio, plafond par défaut de
  l'ingestion), entrées vides, chiffrées, chemins ambigus/illicites, liens,
  format de compression non pris en charge et rapports d'expansion suspects.
- PDF, JPEG, PNG, WebP, comme le moteur d'ingestion actuel. Word, PowerPoint,
  Excel, ZIP imbriqués et autres formats sont signalés, **jamais faussement
  importés**. Les convertir localement en PDF vérifié si nécessaire.
- L'inventaire contrôle signature, taille, intégrité ZIP et SHA-256, pas le
  contenu académique d'un PDF. L'antivirus et l'ouverture réelle sont du
  ressort du préflight Studio. Le statut « prêt » ne veut pas dire approuvé.
- Un maximum de 100 entrées sélectionnées explicitement par import. Aucun envoi
  du ZIP entier et aucun décompactage aveugle. L'inventaire est calculé en
  flux de 1 Mio ; l'import revalide tous les fichiers retenus puis n'utilise
  qu'un fichier temporaire borné à la fois (le dossier stage conservera
  évidemment les fichiers sélectionnés).
- Garder le ZIP initial tant que les droits, la qualité et le résultat de
  l'import n'ont pas été vérifiés. Les titres, empreintes et chemins relatifs
  de l'inventaire sont aussi privés. Ne pas les publier.

## Robot local

Depuis la racine du dépôt :

```powershell
python -m unittest discover -s scripts/tests -p "test_import_course_archive.py" -v
```

Les tests fabriquent des sources fictives, vérifient l'entrée CLI et les
cas hostiles. Aucun cours réel, secret ou crédit IA n'est utilisé.
