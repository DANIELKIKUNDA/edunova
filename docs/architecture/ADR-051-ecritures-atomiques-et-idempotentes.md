# ADR-051 — Écritures atomiques et idempotentes

## Décision

Chaque requête d'écriture (POST, PUT, PATCH, DELETE) traitée par une route
synchrone est une seule transaction : réponse < 400, tout est validé ; sinon
rien n'est enregistré (`app/shared/infrastructure/write_requests.py`).

Avec l'en-tête `Idempotency-Key` (128 caractères maximum, un UUID par action de
l'utilisateur, réutilisé à chaque nouvel essai) :

- la même requête renvoyée reçoit la première réponse (`Idempotent-Replayed: true`) ;
- la même clé avec un autre contenu est refusée (409) ;
- un essai refusé n'occupe pas la clé.

La clé est propre à chaque compte et s'écrit dans la même transaction que les
données (table `request_idempotency`, migration 0100).

## Hors du périmètre

- `/v1/identity` : les tentatives échouées doivent rester enregistrées.
- `/v1/ingestion` : traitements longs qui gèrent leur propre état.
- `/v1/payments` et les routes qui déclarent déjà `Idempotency-Key` : règle propre.
- Routes `async` (envois de fichiers, webhooks) : ne pas tenir de verrous sur la
  boucle d'événements.
- Les effets hors base (fichiers, appels à un fournisseur) ne sont pas annulés.

## Reste à faire

- Les applications Flutter doivent envoyer l'en-tête.
- Purger les anciennes lignes de `request_idempotency`.
