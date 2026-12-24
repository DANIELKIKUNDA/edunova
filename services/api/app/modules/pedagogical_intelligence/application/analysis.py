"""Stateless pedagogical analysis."""
from math import isfinite
from app.modules.pedagogical_intelligence.domain.model import LearningSignal,TeachingInsight,PedagogicalReport
from app.modules.campus.application.contracts import MemberRole
from app.modules.pedagogical_intelligence.application.ports import CampusAccess



class PedagogicalIntelligenceService:
    """Explainable teaching-support rules. Never diagnoses learners or automates grading."""
    def analyze(self, signals:list[LearningSignal]) -> PedagogicalReport:
        insights=[]
        for s in signals:
            if s.learner_count < 1 or s.assessed_count < 0 or s.assessed_count > s.learner_count or s.failure_count < 0 or s.failure_count > s.assessed_count:
                raise ValueError('pedintel_invalid_counts')
            if s.mean_score is not None and not (isfinite(s.mean_score) and 0 <= s.mean_score <= 100): raise ValueError('pedintel_invalid_score')
            if s.attendance_rate is not None and not (isfinite(s.attendance_rate) and 0 <= s.attendance_rate <= 100): raise ValueError('pedintel_invalid_attendance')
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
