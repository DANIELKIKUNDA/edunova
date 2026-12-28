# Lot 3 — Pédagogie universitaire
Statut : en cours. Base isolée : lot 2, SHA 880c5f10e817525211beb32b9ba14a57ac36cc8e. Aucun staging, aucune donnée réelle, aucun paiement IA. Les tâches institutionnelles ne doivent pas dupliquer l'espace personnel de révision.

## Références de conception
- [PeopleSoft Faculty Center](https://docs.oracle.com/en/applications/peoplesoft/campus-solutions/9.2.039/campus-self-service/pages-used-fluid-faculty-center.html) : espaces distincts, horaire, liste d'étudiants, présence, saisie et publication des notes.
- [PeopleSoft Class Attendance](https://docs.oracle.com/en/applications/peoplesoft/campus-solutions/9.2.038/student-records/understanding-attendance-tracking.html) : registre rattaché à une séance, liste des inscrits.
- [PeopleSoft Grading](https://docs.oracle.com/en/applications/peoplesoft/campus-solutions/9.2.039/student-records/understanding-grading.html) : barème et roster, saisie distincte de la publication.
- [Frappe Education Assessment](https://docs.frappe.io/education/assessment-introduction) et [Attendance Tool](https://docs.frappe.io/education/student-attendance-tool) : groupe/cours, calendrier de contrôle et saisie en masse.
- Choix local : les résultats canoniques d'ECUE validés servent aux délibérations ; les règles du jury (seuil, quorum, appréciation, exceptions) doivent être confirmées avec l'institut. Aucune décision humaine ne doit être inventée par IA.

## Recette visée (aucune case déclarée terminée par simple présence d'une route)

| Périmètre | Situation initiale | Travail et preuve attendue |
|---|---|---|
| Cours officiels | Backend teaching, academic_delivery, maquettes lot 1, promotions et inscriptions lot 2 ; UI campus_tp partielle | Création et affectations, lien ECUE/maquette et promotion, publication ; choix nommés, droits par faculté, enseignant et étudiant ; affichage et contrôle de progression du syllabus |
| Séances et horaires | Séances et calendrier API, outils planning déjà présents | Horaire filtré, séance/date, réalisation et annulation, conflit d'horaire ou incohérence refusés ; rôle enseignant limité à ses cours |
| Présences | Backend QR/jetons, fermeture, justification, registre | Ouvrir, saisir/scan avec preuves réelles, fermer et revoir, absence motivée ; aucune falsification hors ligne, compte tiers refusé |
| TP | UI et backend existants partiellement câblés | Vérifier création, barème, publication, soumission réelle, correction humaine, publication et reprise ; ne pas déclencher AI payante |
| Notes et examens | Gradebook/ExamSession API, pas de poste de travail exhaustif vérifié | Barèmes et poids, notes validées, examens planifiés, versions, verrouillage et publication, résultat individuel et persistance ECUE |
| Jury | API règles et quorum, pas de poste de travail vérifié | Session, évaluations proposées sur résultats canoniques, membres/votes, contrôle de preuve, procès-verbal et publication ; droits et confidentialité |
| Offline et sécurité | Architecture et shell PWA existants | Test perte réseau, isolation d'identités, pas de cache des dossiers confidentiels ni écriture officielle hors ligne, retour fiable, tests mobiles et PC |

Les lectures pédagogiques doivent conserver les droits réels serveur. Les écrans
du lot 1 et 2 ne sont pas supprimés. Chaque sous-parcours comprend un test
positif et au moins un refus pertinent ; les tests de régression ne sont pas
affaiblis. Robot Chromium dans une base PostgreSQL dédiée et jeu d'institut
fictif dérivé du lot 2. Les tests physiques restent explicitement distincts.

## Première tranche, 28 décembre : quatre défauts reproduits
- Liaison d'une offre officielle au cours de la maquette par un administrateur d'une autre faculté.
- Approbation externe à la faculté d'un syllabus.
- Motif d'absence divulgué à un enseignant sans affectation ; auditeur non autorisé à lire cette donnée.
- Événement institutionnel créé par un enseignant sans cours ; événement de cours non lié à sa promotion.

Tests d'abord rouges sur la base Lot 2 puis verts après les correctifs :
40 tests ciblés (nouveaux tests, teaching, academic_delivery, campus_operations).
Pas un verdict global. Les réponses privées des API pédagogiques nécessitent
également une protection HTTP no-store.

La suite de la première tranche a reproduit un cinquième défaut métier :
l'étudiant qui réussissait son cours ne pouvait plus consulter sa note après
publication, car la règle d'éligibilité à une nouvelle évaluation refusait un
cours déjà validé. La lecture du résultat publié utilise maintenant sa preuve
canonique dans le dossier étudiant, sans rouvrir la saisie des notes.
Les nouveaux endpoints de lecture du catalogue, des enseignants affectables,
des syllabus, de la liaison officielle et des résultats permettent aux futurs
écrans d'utiliser les identifiants réellement persistés. Le rôle étudiant ne
reçoit pas les brouillons ni les notes des autres étudiants ; l'administration
facultaire n'attribue pas un enseignant extérieur à son périmètre.
Test de ce défaut rouge puis vert sur données d'inscription fictives :
30 tests (gradebook, jury, academic_delivery, sécurité), puis 41 tests ciblés
sur les mêmes domaines et teaching. Les 13 nouveaux cas de sécurité
et lecture sont verts. Le robot UI et les tests PostgreSQL restent à réaliser.
