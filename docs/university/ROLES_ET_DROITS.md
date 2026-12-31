# Dossier étudiant : qui voit quoi

La table fait foi dans `student_overview/domain/access.py`. Le serveur n'envoie jamais une rubrique interdite.

| Rôle | Identité | Contacts | Cours et cotes publiées | Présences | Frais | Demandes, documents, historique |
|---|---|---|---|---|---|---|
| Responsable, Recteur, Administrateur, Administrateur académique | oui | oui | oui | oui | montants | oui |
| **Apparitorat** (`registrar`) | oui | oui | oui | oui | en ordre ou en retard, sans montant | oui |
| Responsable financier | oui | oui | non | non | montants | non |
| Caissier | oui | non | non | non | montants | non |
| Étudiant | son dossier uniquement | oui | oui | oui | montants | oui |
| Enseignant, Auditeur, Administrateur de faculté | non | non | non | non | non | non |

Tous ces lecteurs voient l'identité et les inscriptions annuelles.

## L'Apparitorat prépare, l'autorité décide

- Peut : instruire les candidatures, matriculer, réinscrire, corriger une identité, traiter les demandes, délivrer un document.
- Ne peut pas : décider une admission, voter en commission, publier un modèle de document, annuler un document délivré, lire les montants.

## À faire confirmer par l'établissement pilote

1. L'Apparitorat peut-il voir les cotes publiées ? (aujourd'hui : oui)
2. Peut-il voir les montants des frais ? (aujourd'hui : non)
3. Une dette bloque-t-elle un document ou un examen ? (aujourd'hui : jamais, elle est seulement rappelée)

## Architecture

`student_overview` est un contexte de **lecture seule** : aucun `commands.py`, aucune table, uniquement des routes GET.
Chaque contexte propriétaire publie ses modèles de lecture (`application/read_models.py`) ; `runtime.py` les assemble.
Un test vérifie que la lecture n'émet que des `SELECT` et que leur nombre reste borné.
