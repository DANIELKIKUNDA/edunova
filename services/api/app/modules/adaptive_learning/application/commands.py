"""Write side of adaptive_learning: each command is one transaction."""
from app.shared.application.ports.unit_of_work import transactional
from app.modules.adaptive_learning.domain import policies


class AdaptiveLearningCommands:
 def __init__(self, queries, unit_of_work, learning,repo,now):self.queries=queries;self.unit_of_work=unit_of_work;self.learning=learning;self.repo=repo;self.now=now
 @transactional
 def profile(self,a):
  now=self.now(); ps=self.learning.all_progress(a); es=self.learning.unresolved_errors(a,policies.UNRESOLVED_ERROR_WINDOW); cs=self.learning.all_review_cards(a,policies.REVIEW_CARD_WINDOW)
  sessions=self.learning.recent_sessions(a,policies.RECENT_SESSION_WINDOW); active=self.learning.active_session(a)
  try: plans=self.learning.exam_plans(a)
  except AttributeError: plans=()
  out=policies.build_profile(ps,es,cs,sessions,active,plans,now)
  self.repo.save(a,out,now); return out
