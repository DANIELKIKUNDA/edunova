# Construction Web / PWA vérifiée

Le cache de démarrage est indépendant des contenus utilisateur, de la base
locale et des droits du Campus. Il **ne rend pas le métier institutionnel
accessible hors ligne**. Sous Android natif, ce service worker n'est pas utilisé.

## Construire et servir

À partir de `apps/mobile` :

```sh
flutter pub get
flutter build web --release --no-web-resources-cdn --no-wasm-dry-run
python3 tool/finalize_offline_shell.py
```

Ajoutez le `--dart-define=EDUNOVA_API_BASE_URL=...` et le `--base-href` réels
du déploiement. Servir le **répertoire finalisé complet** avec les types MIME
HTML/JavaScript/WebAssembly corrects, HTTPS (localhost est accepté pour
développement). Ne pas déposer de fichiers utilisateur dans ce répertoire.
Le worker `sw.js` doit être servi sans redirection et sans cache HTTP
longue durée, idéalement avec `Cache-Control: no-cache`. Une construction
Flutter brute, sans finalisation, ne peut pas installer le cache EduNova.

## Ce que protège le mécanisme

- Le générateur valide la configuration JS de Flutter (CanvasKit local, variante
  officielle full) puis décode les deux manifestes d'assets Flutter et vérifie
  leur concordance. Il inclut les assets publics déclarés autorisés, les polices,
  shaders et icônes nécessaires, le code et le moteur d'exécution. Chaque réponse
  téléchargée est comparée au SHA-256 et à la taille du fichier réalisé.
  Les fichiers ajoutés au répertoire après construction ne deviennent pas
  implicitement cacheables.
- Aucune requête API, réponse authentifiée, requête portant un en-tête
  Authorization ou Range, donnée personnelle, paiement, cours privé ou
  redirection n'est ajoutée au cache. Les chemins exacts autorisés, sans
  paramètres, sont les seuls servis par le worker. Les routes Flutter utilisent
  le fragment d'URL ; les autres navigations ne sont pas réécrites.
- Une version candidate n'est activée qu'après téléchargement et validation de
  tous ses fichiers. Un échec, HTTP ou d'intégrité laisse l'ancien worker et son
  cache en place. Pas de skipWaiting : fermer toutes les anciennes fenêtres
  avant d'utiliser la nouvelle version. Les données d'une autre application de
  même origine ne sont pas supprimées.
- Une nouvelle version réutilise les fichiers publics identiques de l'ancien
  cache après validation contre le nouveau SHA-256. Pas de nouveau téléchargement
  du moteur si ses octets n'ont pas changé.
- Le worker ne contrôle pas les jetons ni les autorisations Campus. Les
  règles d'isolation et la persistance des données personnelles restent celles
  de l'application. Le cache ne contourne pas une connexion requise.

## Volume et limites

Mesure locale Flutter 3.47.9, compilation dart2js avec police Roboto embarquée :
**19 547 485 octets (18,64 Mio), 32 fichiers**. Il s'agit des octets bruts
du cache complet, pas d'une mesure des données mobiles réelles. Premier
chargement en ligne et préparation du cache peuvent télécharger certains
fichiers deux fois ; une connexion stable est nécessaire jusqu'à activation
complète. Les mises à jour ne retransmettent que les fichiers modifiés (et
le script du worker), sous réserve que le cache initial subsiste.

Le choix du moteur CanvasKit full unique évite le téléchargement d'une deuxième
variante Chromium. PDFium Web, WebParagraph, SkWasm, Wimp, symboles de
débogage et supports de cours ne font pas partie de ce cache de démarrage.
L'ouverture web hors connexion de PDF personnels n'est pas certifiée.

Un navigateur peut évincer ses caches, les effacer en mode privé ou refuser le
stockage. L’installation du shell ne démontre pas une session autorisée ou
la disponibilité de tous les modules, pages, documents et données métier.
Pas de certification Safari/iOS, Samsung A06 physique, coupure réseau pendant
paiement ou installation à faible bande passante dans ce test.

## Tests

`cd tool && python3 -m unittest -v test_finalize_offline_shell.py`
(4 tests du générateur).

Le robot `tests/e2e/pwa-shell.spec.js`, obligatoire dans la recette Lot 1,
utilise un navigateur Chromium avec profil synthétique jetable et le **vrai
build Flutter**. Il contrôle le manifeste complet, la fermeture du processus
puis sa réouverture hors ligne (blocage réseau navigateur et serveur), la
non-mise-en-cache d'une route API et requête Authorization, le rejet d'un
fichier modifié après finalisation, la conservation de la version précédente,
l'activation de la version correcte, la réutilisation des gros assets
inchangés, et la réouverture hors ligne de la version mise à jour.
Les empreintes, captures et données de test sont publiées avec les preuves
CI, sans comptes ni contenus réels.
