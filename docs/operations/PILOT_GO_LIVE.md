# EduNova — Mise en service du pilote : ce qui reste à faire par le propriétaire

Ce document complète le [runbook du pilote contrôlé](PHASE22_PILOT_RUNBOOK.md).
Le dépôt contient tout ce qui peut être préparé sans vos comptes ni vos secrets.
Les étapes ci-dessous demandent votre identité, vos contrats ou votre argent :
elles restent les vôtres.

## Déjà prêt dans le dépôt

- Identifiant Android : `tech.volcano.edunova` (application élève) et
  `tech.volcano.edunova.admin` (administration). Vous pouvez le changer dans
  `apps/*/android/app/build.gradle.kts` **avant** le premier envoi sur le
  Play Store ; après, il ne peut plus changer.
- Signature de publication lue depuis `android/key.properties` (jamais
  versionné) ou depuis les secrets GitHub. Sans clé, la version de test reste
  signée avec la clé de débogage et le dit dans le journal de construction.
- Workflow `EduNova Android Play Store bundle` (onglet Actions) : construit le
  fichier `.aab` signé, refuse une adresse d'API qui n'est pas en HTTPS et
  vérifie que la clé de débogage n'a pas été utilisée. Il ne publie rien.
- Permission Internet déclarée pour les versions de publication.
- Un seul numéro de version (0.58.0) pour l'API, l'application et
  l'administration, vérifié par `services/api/tests/test_release_versions_aligned.py`.

## 1. Créer la clé d'envoi Android (une seule fois)

Sur votre ordinateur, avec Java installé :

```bash
keytool -genkeypair -v -keystore edunova-upload.jks -alias edunova \
  -keyalg RSA -keysize 4096 -validity 10000
```

- Gardez `edunova-upload.jks` et ses mots de passe dans deux endroits sûrs
  (par exemple un gestionnaire de mots de passe et une clé USB rangée).
  Sans eux, vous ne pourrez plus publier de mise à jour.
- Ne l'ajoutez jamais au dépôt : `.gitignore` refuse déjà `*.jks`,
  `*.keystore` et `key.properties`.

Pour construire sur votre propre ordinateur, créez `apps/mobile/android/key.properties` :

```properties
storeFile=/chemin/absolu/vers/edunova-upload.jks
storePassword=...
keyAlias=edunova
keyPassword=...
```

## 2. Donner la clé à GitHub Actions

Dans GitHub : *Settings → Secrets and variables → Actions → New repository secret*.

| Secret | Valeur |
| --- | --- |
| `EDUNOVA_ANDROID_KEYSTORE_BASE64` | résultat de `base64 -w0 edunova-upload.jks` (macOS : `base64 -i edunova-upload.jks`) |
| `EDUNOVA_ANDROID_KEYSTORE_PASSWORD` | mot de passe du fichier |
| `EDUNOVA_ANDROID_KEY_ALIAS` | `edunova` |
| `EDUNOVA_ANDROID_KEY_PASSWORD` | mot de passe de la clé |

## 3. Domaine et HTTPS

1. Acheter un domaine (par exemple `edunova.cd`) et créer un enregistrement
   DNS `api.<domaine>` vers l'adresse IP du serveur.
2. Sur le serveur, l'API écoute seulement sur `127.0.0.1:8000`
   (`docker-compose.production.yml`). Placer devant un reverse proxy HTTPS
   (Caddy ou Nginx avec Let's Encrypt) qui transmet vers ce port.
3. Dans `.env.production` : `CORS_ORIGINS=https://app.<domaine>` si une
   version web est servie, et les secrets du runbook (section 2).
4. Vérifier depuis un téléphone en 4G : `https://api.<domaine>/health`.
5. Lancer le workflow *EduNova Android Play Store bundle* avec
   `api_base_url = https://api.<domaine>`.

## 4. Mobile Money réel

Aujourd'hui, seul le fournisseur **sandbox** existe : aucun argent réel ne
circule, et l'environnement `production` refuse ce fournisseur. Pour encaisser
de vrais paiements :

1. Ouvrir un compte marchand auprès d'Orange Money RDC et/ou d'Airtel Money RDC
   (contrat, pièces de l'entreprise, compte de règlement).
2. Obtenir l'accès à leur API de paiement marchand : identifiants, clé de
   signature des notifications, documentation, et l'environnement de test de
   l'opérateur.
3. Leur déclarer l'adresse de notification :
   `https://api.<domaine>/v1/commerce/webhooks/<fournisseur>`.
4. Partager la documentation de l'API (jamais les clés) pour écrire
   l'adaptateur du fournisseur. Les clés iront seulement dans `.env.production`.
5. Faire un paiement réel de petit montant, puis un remboursement, avant
   d'ouvrir le paiement au groupe pilote.

## 5. Essais sur de vrais téléphones

Le robot de test (`tests/e2e/student-robot.spec.js`) parcourt l'application
web comme un élève à chaque demande de fusion. Il ne remplace pas un vrai
téléphone. Tester au minimum :

- un Android d'entrée de gamme (2 Go de RAM, Android 9 ou 10) ;
- un Android récent (Android 14 ou 15) ;
- réseau 3G lent, puis mode avion, puis retour du réseau.

Suivre la liste de la section 6 du runbook et noter modèle, version Android,
SHA-256 du fichier installé et résultat.

## 6. Publication sur le Play Store

1. Créer un compte développeur Google Play (frais unique de 25 USD,
   vérification d'identité).
2. Créer l'application `EduNova`, remplir la fiche (description en français,
   captures d'écran, icône), la politique de confidentialité (adresse web
   publique) et le formulaire *Sécurité des données*.
3. Activer la signature d'application par Google Play et envoyer le `.aab`
   produit par le workflow dans le canal **Test interne**.
4. Inviter le groupe pilote par e-mail, puis passer au **Test fermé**.
5. Passer en production seulement après le bilan du pilote.
