"""Explainable teaching-support rules over aggregated signals."""
from app.modules.pedagogical_intelligence.domain.model import LearningSignal, TeachingInsight, PedagogicalReport


class PedagogicalIntelligenceService:
    """Explainable teaching-support rules. Never diagnoses learners or automates grading."""
    def analyze(self, signals:list[LearningSignal]) -> PedagogicalReport:
        insights=[]
        for s in signals:
            s.ensure_consistent()
            coverage=s.assessed_count/s.learner_count
            evidence=[f'learners={s.learner_count}',f'assessed={s.assessed_count}',f'coverage={coverage:.2f}']
            if s.assessed_count>=3 and s.mean_score is not None:evidence.append(f'mean_score={s.mean_score:.2f}')
            if s.assessed_count>=3:evidence.append(f'failure_rate={s.failure_count/s.assessed_count:.2f}')
            if s.assessed_count>=3 and s.attendance_rate is not None:evidence.append(f'attendance_rate={s.attendance_rate:.2f}')
            confidence='high' if s.assessed_count>=10 and coverage>=.8 else 'medium' if s.assessed_count>=5 and coverage>=.6 else 'low'
            if s.assessed_count < 3:
                insights.append(TeachingInsight(s.objective_id,'watch','collect_more_evidence','Moins de trois apprenants évalués : données agrégées insuffisantes pour qualifier le groupe.',tuple(evidence),'low'));continue
            if coverage < .5:
                insights.append(TeachingInsight(s.objective_id,'watch','collect_more_evidence','Moins de la moitié du groupe dispose de preuves évaluées; ne pas conclure sur la maîtrise.',tuple(evidence),confidence));continue
            failure_rate=s.failure_count/s.assessed_count if s.assessed_count else 0
            weak=(s.mean_score is not None and s.mean_score<60) or failure_rate>=.4
            if weak:
                insights.append(TeachingInsight(s.objective_id,'high','reteach_and_check','Les preuves agrégées indiquent une difficulté collective; reprendre l’objectif puis effectuer une vérification formative.',tuple(evidence),confidence))
            elif s.attendance_rate is not None and s.attendance_rate<70:
                insights.append(TeachingInsight(s.objective_id,'watch','address_participation','Les acquis disponibles ne suffisent pas à ignorer une faible participation; vérifier l’accès et l’assiduité avant d’adapter le contenu.',tuple(evidence),confidence))
            else:
                insights.append(TeachingInsight(s.objective_id,'normal','continue_and_monitor','Aucun signal collectif fort ne justifie une remédiation générale; poursuivre et surveiller les prochaines preuves.',tuple(evidence),confidence))
        return PedagogicalReport('deterministic_pedagogical_rules_v1',False,len(signals),tuple(insights))


def ensure_objective_named(objective_id, title):
    if not objective_id.strip() or not title.strip():
        raise ValueError('pedintel_objective_required')
