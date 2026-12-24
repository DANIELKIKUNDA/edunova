"""Write side of assignments: each command is one transaction."""
from app.modules.assignments.application.policy import AssignmentPolicy
from app.shared.application.ports.unit_of_work import transactional
from dataclasses import replace
from uuid import uuid4
from app.modules.campus.application.contracts import MemberRole
from app.modules.assignments.application.ports import CampusAccess
from app.modules.teaching.application.contracts import CourseState
from app.modules.assignments.domain.model import *
from app.shared.campus_files import content_type_for_key,file_name_for_key,key_under,safe_file_name,sniff_content_type
ADMIN={MemberRole.OWNER,MemberRole.RECTOR,MemberRole.ADMIN,MemberRole.ACADEMIC_ADMIN,MemberRole.FACULTY_ADMIN}


class AssignmentCommands(AssignmentPolicy):
 def __init__(self, queries, unit_of_work, repo,campus:CampusAccess,teaching_repo,now,audit=None):self.queries=queries;self.unit_of_work=unit_of_work;self.repo=repo;self.campus=campus;self.teaching_repo=teaching_repo;self.now=now;self.audit=audit
 def _audit(self,a,action,t,id,meta=None):
  if self.audit:self.audit.write(actor_id=a,action=action,entity_type=t,entity_id=id,metadata=meta or {})
 @transactional
 def create(self,a,i,offering_id,*,title,instructions='',kind=AssignmentKind.INDIVIDUAL,opens_at=None,due_at,closes_at=None,max_attempts=1,max_score=20.0):
  self.queries.teacher(a,i,offering_id)
  x=Assignment.create(uuid4().hex,i,offering_id,title=title,instructions=instructions,kind=kind,opens_at=opens_at,due_at=due_at,closes_at=closes_at,max_attempts=max_attempts,max_score=max_score,created_by=a,now=self.now());self.repo.save_assignment(x);self._audit(a,'assignment.created','assignment',x.id);return x
 @transactional
 def add_criterion(self,a,i,assignment_id,*,label,description='',max_points):
  x=self.repo.assignment(i,assignment_id)
  if not x:raise ValueError('assignment_not_found')
  self.queries.teacher(a,i,x.offering_id)
  c=x.new_criterion(uuid4().hex,len(self.repo.criteria(assignment_id))+1,label=label,description=description,max_points=max_points,now=self.now());self.repo.save_criterion(c);return c
 @transactional
 def publish(self,a,i,assignment_id,expected_version):
  x=self.repo.assignment(i,assignment_id)
  if not x:raise ValueError('assignment_not_found')
  self.queries.teacher(a,i,x.offering_id)
  y=x.publish(expected_version,self.repo.criteria(x.id),self.now());self.repo.save_assignment(y,x.row_version);self._audit(a,'assignment.published','assignment',x.id,{'state':y.state.value});self._announce(y);return y
 @transactional
 def submit(self,a,i,assignment_id,*,text_content='',attachment_refs=(),group_key=None):
  x=self.repo.assignment(i,assignment_id)
  if not x:raise ValueError('assignment_not_found')
  self.queries.student_access(a,i,x.offering_id);now=self.now()
  grants=self.repo.reopens(assignment_id) if hasattr(self.repo,'reopens') else ()
  x.ensure_submission_window(a,group_key,grants,now)
  x.ensure_group_member(a,group_key,self.repo.group(assignment_id,group_key) if x.kind==AssignmentKind.GROUP and group_key else None)
  s=x.new_submission(uuid4().hex,a,previous_attempts=len(self.repo.submissions_for_student(assignment_id,a)),group_key=group_key,text_content=text_content,attachment_refs=attachment_refs,now=now)
  self.queries.check_own_refs(i,assignment_id,a,s.attachment_refs)
  self.repo.save_submission(s);self._audit(a,'assignment.submitted','submission',s.id,{'late':s.state==SubmissionState.LATE,'attempt':s.attempt_no});return s
 @transactional
 def propose_grade(self,a,i,submission_id,*,proposed_score,feedback='',criterion_scores=(),confidence=None,source='ai_assist'):
  s=self.repo.submission(i,submission_id)
  if not s:raise ValueError('submission_not_found')
  x=self.repo.assignment(i,s.assignment_id);self.queries.teacher(a,i,x.offering_id)
  if proposed_score is not None:x.ensure_score(proposed_score)
  g=GradingDecision(uuid4().hex,i,s.id,proposed_score,None,feedback.strip(),tuple(criterion_scores),confidence,source,None,self.now(),self.now());self.repo.save_grade(g);self._audit(a,'assignment.grade.proposed','grading_decision',g.id,{'source':source});return g
 @transactional
 def validate_grade(self,a,i,submission_id,*,final_score,feedback=None):
  s=self.repo.submission(i,submission_id)
  if not s:raise ValueError('submission_not_found')
  x=self.repo.assignment(i,s.assignment_id);self.queries.teacher(a,i,x.offering_id)
  x.ensure_score(final_score)
  n=self.now();g=GradingDecision.validated(uuid4().hex,self.repo.grade_for_submission(s.id),s,final_score,feedback,a,n);self.repo.save_grade(g);self.repo.save_submission(s.graded(n),s.row_version);self._audit(a,'assignment.grade.validated','grading_decision',g.id);return g
 @transactional
 def similarity_flags(self,a,i,assignment_id,threshold=.75):
  x=self.repo.assignment(i,assignment_id)
  if not x:raise ValueError('assignment_not_found')
  self.queries.teacher(a,i,x.offering_id);subs=self.repo.submissions(assignment_id);out=[]
  def tok(t):return {z for z in ''.join(ch.lower() if ch.isalnum() else ' ' for ch in t).split() if len(z)>2}
  for n,p in enumerate(subs):
   A=tok(p.text_content)
   if not A:continue
   for q in subs[n+1:]:
    B=tok(q.text_content)
    if not B:continue
    score=len(A&B)/len(A|B)
    if score>=threshold:
     f=SimilarityFlag(uuid4().hex,i,assignment_id,p.id,q.id,round(score,4),'needs_review',self.now());self.repo.save_similarity(f);out.append(f)
  return tuple(out)
 @transactional
 def transition(self,a,i,assignment_id,*,to_state,expected_version):
  x=self.repo.assignment(i,assignment_id)
  if not x:raise ValueError('assignment_not_found')
  self.queries.teacher(a,i,x.offering_id)
  y=x.transition(to_state,expected_version,self.now());self.repo.save_assignment(y,x.row_version);self._audit(a,'assignment.state.changed','assignment',x.id,{'from':x.state.value,'to':y.state.value});self._announce(y);return y
 @transactional
 def create_group(self,a,i,assignment_id,*,group_key,members):
  x=self.repo.assignment(i,assignment_id)
  if not x:raise ValueError('assignment_not_found')
  self.queries.teacher(a,i,x.offering_id)
  g=x.new_group(uuid4().hex,group_key,members,self.now())
  for stu in g.member_account_ids:self.queries.student_access(stu,i,x.offering_id)
  self.repo.save_group(g);self._audit(a,'assignment.group.created','assignment_group',g.id);return g
 @transactional
 def add_auto_item(self,a,i,assignment_id,*,kind,prompt,expected_answer,points,tolerance=None):
  x=self.repo.assignment(i,assignment_id)
  if not x:raise ValueError('assignment_not_found')
  self.queries.teacher(a,i,x.offering_id)
  q=x.new_auto_item(uuid4().hex,kind=kind,prompt=prompt,expected_answer=expected_answer,points=points,tolerance=tolerance,now=self.now());self.repo.save_auto_item(q);return q
 @transactional
 def deterministic_grade(self,a,i,submission_id,*,answers):
  import sympy as sp
  s=self.repo.submission(i,submission_id)
  if not s:raise ValueError('submission_not_found')
  x=self.repo.assignment(i,s.assignment_id);self.queries.teacher(a,i,x.offering_id)
  items=self.repo.auto_items(x.id);score=0.0;details=[]
  amap=dict(answers)
  def symbolically_equal(got,expected):
   try:return sp.simplify(sp.sympify(got)-sp.sympify(expected))==0
   except Exception:return False
  for q in items:
   ok=q.accepts(amap.get(q.id,''),symbolically_equal)
   if ok is None:continue
   if ok:score+=q.points
   details.append(f'{q.id}:{q.points if ok else 0}')
  return self.propose_grade(a,i,s.id,proposed_score=min(score,x.max_score),feedback='Correction déterministe',criterion_scores=details,confidence=1.0,source='deterministic_sympy')
 @transactional
 def grant_reopen(self,a,i,assignment_id,*,until,reason,student_account_id=None,group_key=None):
  x=self.repo.assignment(i,assignment_id)
  if not x:raise ValueError('assignment_not_found')
  self.queries.teacher(a,i,x.offering_id)
  g=x.new_reopening(uuid4().hex,until=until,reason=reason,student_account_id=student_account_id,group_key=group_key,granted_by=a,now=self.now());self.repo.save_reopen(g);self._audit(a,'assignment.reopened','assignment',x.id,{'reason':reason});return g
 @transactional
 def review_similarity(self,a,i,flag_id,*,decision):
  f=self.repo.similarity(flag_id)
  if not f or f.institution_id!=i:raise ValueError('similarity_not_found')
  x=self.repo.assignment(i,f.assignment_id);self.queries.teacher(a,i,x.offering_id)
  state=ReviewState(decision);y=replace(f,review_state=state.value);self.repo.save_similarity(y);self._audit(a,'assignment.similarity.reviewed','similarity_flag',f.id,{'decision':state.value});return y
 @transactional
 def publish_results(self,a,i,assignment_id,*,expected_version):
  x=self.repo.assignment(i,assignment_id)
  if not x:raise ValueError('assignment_not_found')
  self.queries.teacher(a,i,x.offering_id)
  subs=self.repo.submissions(x.id)
  x.ensure_results_publishable(expected_version,subs,[self.repo.grade_for_submission(s.id) for s in subs] if x.state==AssignmentState.GRADING else [])
  return self.transition(a,i,x.id,to_state=AssignmentState.RESULTS_PUBLISHED,expected_version=expected_version)
 @transactional
 def retract_results(self,a,i,assignment_id,*,expected_version,reason):
  x=self.repo.assignment(i,assignment_id)
  if not x:raise ValueError('assignment_not_found')
  self.queries.teacher(a,i,x.offering_id)
  x.ensure_results_retractable(expected_version,reason)
  y=self.transition(a,i,x.id,to_state=AssignmentState.GRADING,expected_version=expected_version)
  self._audit(a,'assignment.results.retracted','assignment',x.id,{'reason':reason.strip()})
  return y
 def _announce(self,x):
  """Tell every student of the course, at the same moment, about a TP or its results."""
  if not self.notifier:return 0
  off=self.teaching_repo.offering(x.institution_id,x.offering_id)
  course=off.label if off else 'Votre cours'
  link=f'/campus/tp/{x.institution_id}/{x.id}'
  if x.state in {AssignmentState.PUBLISHED,AssignmentState.SCHEDULED}:
   due=x.due_at.strftime('%d/%m/%Y à %H:%M UTC')
   return self.notifier.notify(self.queries.offering_students_of(x.institution_id,x.offering_id),title=f'Nouveau TP : {x.title}',body=f'{course} : à déposer avant le {due}.',dedupe_key=f'assignment:{x.id}:published',deep_link=link,fire_at=x.opens_at)
  if x.state==AssignmentState.RESULTS_PUBLISHED:
   submitters={s.student_account_id for s in self.repo.submissions(x.id)}
   return self.notifier.notify(sorted(submitters),title=f'Résultat disponible : {x.title}',body=f'{course} : votre note est publiée.',dedupe_key=f'assignment:{x.id}:results:{x.row_version}',deep_link=link)
  return 0
 @transactional
 def upload_attachment(self,a,i,assignment_id,*,filename,payload):
  """A student adds a file (PDF or photo of the work) before submitting the TP."""
  if self.storage is None:raise ValueError('assignment_file_storage_unavailable')
  x=self.repo.assignment(i,assignment_id)
  if not x:raise ValueError('assignment_not_found')
  self.queries.student_access(a,i,x.offering_id)
  if not self.queries.can_submit(x,a,len(self.repo.submissions_for_student(x.id,a))):raise ValueError('assignment_not_open')
  if not payload or len(payload)>self.FILE_MAX_BYTES:raise ValueError('assignment_file_size_invalid')
  content_type=sniff_content_type(payload)
  if not content_type:raise ValueError('assignment_file_type_not_allowed')
  safe=safe_file_name(filename,content_type)
  if self.scanner:self.scanner.scan(payload,filename=safe)
  key=f'assignments/{i}/{x.id}/{a}/{uuid4().hex}/{safe}'
  self.storage.put(key,payload,content_type=content_type)
  self._audit(a,'assignment.attachment.uploaded','assignment',x.id,{'size_bytes':len(payload),'content_type':content_type})
  return {'ref':key,'name':safe,'content_type':content_type,'size_bytes':len(payload)}
 @transactional
 def ai_propose_grade(self,a,i,submission_id):
  """Ask the AI for a proposed score. It stays a proposal: only the teacher validates."""
  s=self.repo.submission(i,submission_id)
  if not s:raise ValueError('submission_not_found')
  x=self.repo.assignment(i,s.assignment_id);self.queries.teacher(a,i,x.offering_id)
  if not self.ai_grader:raise ValueError('assignment_ai_unavailable')
  if not s.text_content.strip():raise ValueError('assignment_ai_needs_text_answer')
  criteria=self.repo.criteria(x.id)
  proposal=self.ai_grader.grade(title=x.title,instructions=x.instructions,criteria=[(c.label,c.description,c.max_points) for c in criteria],max_score=x.max_score,answer=s.text_content)
  score=max(0.0,min(float(proposal['score']),x.max_score))
  lines=tuple(f"{c['label']}:{c['points']}" for c in proposal.get('criteria',()))
  return self.propose_grade(a,i,s.id,proposed_score=round(score,2),feedback=proposal.get('feedback',''),criterion_scores=lines,confidence=proposal.get('confidence'),source='ai_assist')
