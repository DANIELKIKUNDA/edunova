"""Write side of pedagogical_intelligence: each command is one transaction."""
from app.modules.access_control.application.contracts import Permission as P
from app.shared.application.ports.unit_of_work import transactional
from app.modules.pedagogical_intelligence.domain.model import LearningSignal,TeachingInsight,PedagogicalReport
from app.modules.campus.application.contracts import MemberRole
from app.modules.pedagogical_intelligence.application.ports import CampusAccess
from app.modules.pedagogical_intelligence.domain.policies import PedagogicalIntelligenceService, ensure_objective_named


class PedagogicalIntelligenceCommands:
    def __init__(self, queries, unit_of_work, repo, campus: CampusAccess, teaching):self.queries=queries;self.unit_of_work=unit_of_work;self.repo=repo;self.campus=campus;self.teaching=teaching;self.rules=PedagogicalIntelligenceService()
    @transactional
    def register_objective(self, actor,institution_id,offering_id,objective_id,title):
        self.queries.staff(actor,institution_id,offering_id,P.QUALITY_OBJECTIVES);x=self.repo.offering_signal(institution_id,offering_id)
        ensure_objective_named(objective_id,title)
        self.repo.upsert_objective(institution_id,x['curriculum_course_id'],objective_id.strip(),title.strip())
        return {'objective_id':objective_id.strip(),'title':title.strip(),'curriculum_course_id':x['curriculum_course_id']}
    @transactional
    def map_question(self,actor,institution_id,offering_id,objective_id,question_id):
        self.queries.staff(actor,institution_id,offering_id,P.QUALITY_OBJECTIVES);x=self.repo.offering_signal(institution_id,offering_id)
        self.repo.map_question(institution_id,x['curriculum_course_id'],objective_id,question_id);return {'mapped':True,'question_id':question_id,'objective_id':objective_id}
    @transactional
    def bind_blueprint(self,actor,institution_id,offering_id,blueprint_id):
        self.queries.staff(actor,institution_id,offering_id,P.QUALITY_OBJECTIVES);x=self.repo.offering_signal(institution_id,offering_id)
        self.repo.bind_blueprint(institution_id,offering_id,x['curriculum_course_id'],blueprint_id);return {'bound':True,'blueprint_id':blueprint_id,'offering_id':offering_id}
