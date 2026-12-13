from dataclasses import replace
from uuid import uuid4
from app.modules.campus.domain.model import CampusRole,MembershipState
from app.modules.teaching.domain.model import CourseState
from app.modules.assignments.domain.model import *
from app.shared.campus_files import content_type_for_key,file_name_for_key,key_under,safe_file_name,sniff_content_type
ADMIN={CampusRole.OWNER,CampusRole.RECTOR,CampusRole.ADMIN,CampusRole.ACADEMIC_ADMIN,CampusRole.FACULTY_ADMIN}
class AssignmentService:
 def __init__(self,repo,campus_repo,teaching_repo,now,audit=None):self.repo=repo;self.campus_repo=campus_repo;self.teaching_repo=teaching_repo;self.now=now;self.audit=audit
 def _audit(self,a,action,t,id,meta=None):
  if self.audit:self.audit.write(actor_id=a,action=action,entity_type=t,entity_id=id,metadata=meta or {})
 def _member(self,a,i):
  m=self.campus_repo.membership(i,a)
  if not m or m.state!=MembershipState.ACTIVE:raise PermissionError('assignment_membership_required')
  return m
 def _teacher(self,a,i,o):
  m=self._member(a,i);off=self.teaching_repo.offering(i,o)
  if not off:raise ValueError('assignment_offering_not_found')
  if m.role in ADMIN:return m
  ass=self.teaching_repo.assignment(o,a)
  if m.role==CampusRole.TEACHER and ass and ass.active:return m
  raise PermissionError('assignment_teacher_required')
 def _student_access(self,a,i,o):
  m=self._member(a,i)
  if m.role!=CampusRole.STUDENT:raise PermissionError('assignment_student_required')
  off=self.teaching_repo.offering(i,o)
  if not off or off.state!=CourseState.PUBLISHED:raise PermissionError('assignment_offering_unavailable')
  if off.cohort_id not in {e.cohort_id for e in self.campus_repo.enrollments_for_student(i,a) if e.active}:raise PermissionError('assignment_not_enrolled')
  return off
 def create(self,a,i,offering_id,*,title,instructions='',kind=AssignmentKind.INDIVIDUAL,opens_at=None,due_at,closes_at=None,max_attempts=1,max_score=20.0):
  self._teacher(a,i,offering_id)
  if not title.strip() or max_attempts<1 or max_score<=0:raise ValueError('assignment_invalid')
  if opens_at and opens_at>=due_at:raise ValueError('assignment_invalid_dates')
  if closes_at and closes_at<due_at:raise ValueError('assignment_invalid_dates')
  n=self.now();x=Assignment(uuid4().hex,i,offering_id,title.strip(),instructions.strip(),AssignmentKind(kind),opens_at,due_at,closes_at,max_attempts,float(max_score),AssignmentState.DRAFT,1,a,n,n);self.repo.save_assignment(x);self._audit(a,'assignment.created','assignment',x.id);return x
 def add_criterion(self,a,i,assignment_id,*,label,description='',max_points):
  x=self.repo.assignment(i,assignment_id)
  if not x:raise ValueError('assignment_not_found')
  self._teacher(a,i,x.offering_id)
  if x.state!=AssignmentState.DRAFT:raise ValueError('assignment_rubric_locked')
  if not label.strip() or max_points<=0:raise ValueError('assignment_invalid_criterion')
  cs=self.repo.criteria(assignment_id);c=RubricCriterion(uuid4().hex,i,assignment_id,len(cs)+1,label.strip(),description.strip(),float(max_points),self.now());self.repo.save_criterion(c);return c
 def publish(self,a,i,assignment_id,expected_version):
  x=self.repo.assignment(i,assignment_id)
  if not x:raise ValueError('assignment_not_found')
  self._teacher(a,i,x.offering_id)
  if x.row_version!=expected_version:raise ValueError('assignment_concurrent_modification')
  total=sum(c.max_points for c in self.repo.criteria(x.id))
  if total and abs(total-x.max_score)>1e-6:raise ValueError('assignment_rubric_total_mismatch')
  state=AssignmentState.SCHEDULED if x.opens_at and x.opens_at>self.now() else AssignmentState.PUBLISHED
  y=replace(x,state=state,row_version=x.row_version+1,updated_at=self.now());self.repo.save_assignment(y,x.row_version);self._audit(a,'assignment.published','assignment',x.id,{'state':state.value});self._announce(y);return y
 def submit(self,a,i,assignment_id,*,text_content='',attachment_refs=(),group_key=None):
  x=self.repo.assignment(i,assignment_id)
  if not x:raise ValueError('assignment_not_found')
  self._student_access(a,i,x.offering_id);now=self.now()
  if x.state not in {AssignmentState.PUBLISHED,AssignmentState.SCHEDULED}:raise ValueError('assignment_not_open')
  if x.opens_at and now<x.opens_at:raise ValueError('assignment_not_open')
  if x.closes_at and now>x.closes_at:
   grants=self.repo.reopens(assignment_id) if hasattr(self.repo,'reopens') else ()
   allowed=any(g.until>=now and ((g.student_account_id==a) or (g.group_key and g.group_key==group_key) or (not g.student_account_id and not g.group_key)) for g in grants)
   if not allowed:raise ValueError('assignment_closed')
  if x.kind==AssignmentKind.GROUP:
   if not group_key:raise ValueError('assignment_group_required')
   g=self.repo.group(assignment_id,group_key)
   if not g or a not in g.member_account_ids:raise PermissionError('assignment_group_membership_required')
  prev=self.repo.submissions_for_student(assignment_id,a)
  if len(prev)>=x.max_attempts:raise ValueError('assignment_attempt_limit')
  if not text_content.strip() and not tuple(attachment_refs):raise ValueError('assignment_empty_submission')
  self._check_own_refs(i,assignment_id,a,attachment_refs)
  late=now>x.due_at;st=SubmissionState.LATE if late else SubmissionState.SUBMITTED;n=now
  s=Submission(uuid4().hex,i,assignment_id,a,group_key,len(prev)+1,text_content.strip(),tuple(attachment_refs),st,n,1,n,n);self.repo.save_submission(s);self._audit(a,'assignment.submitted','submission',s.id,{'late':late,'attempt':s.attempt_no});return s
 def propose_grade(self,a,i,submission_id,*,proposed_score,feedback='',criterion_scores=(),confidence=None,source='ai_assist'):
  s=self.repo.submission(i,submission_id)
  if not s:raise ValueError('submission_not_found')
  x=self.repo.assignment(i,s.assignment_id);self._teacher(a,i,x.offering_id)
  if proposed_score is not None and not 0<=proposed_score<=x.max_score:raise ValueError('assignment_invalid_score')
  g=GradingDecision(uuid4().hex,i,s.id,proposed_score,None,feedback.strip(),tuple(criterion_scores),confidence,source,None,self.now(),self.now());self.repo.save_grade(g);self._audit(a,'assignment.grade.proposed','grading_decision',g.id,{'source':source});return g
 def validate_grade(self,a,i,submission_id,*,final_score,feedback=None):
  s=self.repo.submission(i,submission_id)
  if not s:raise ValueError('submission_not_found')
  x=self.repo.assignment(i,s.assignment_id);self._teacher(a,i,x.offering_id)
  if not 0<=final_score<=x.max_score:raise ValueError('assignment_invalid_score')
  old=self.repo.grade_for_submission(s.id);n=self.now();g=GradingDecision(old.id if old else uuid4().hex,i,s.id,old.proposed_score if old else None,float(final_score),feedback if feedback is not None else (old.feedback if old else ''),old.criterion_scores if old else (),old.confidence if old else None,old.proposal_source if old else 'human',a,old.created_at if old else n,n);self.repo.save_grade(g);self.repo.save_submission(replace(s,state=SubmissionState.GRADED,row_version=s.row_version+1,updated_at=n),s.row_version);self._audit(a,'assignment.grade.validated','grading_decision',g.id);return g
 def similarity_flags(self,a,i,assignment_id,threshold=.75):
  x=self.repo.assignment(i,assignment_id)
  if not x:raise ValueError('assignment_not_found')
  self._teacher(a,i,x.offering_id);subs=self.repo.submissions(assignment_id);out=[]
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
 def student_assignments(self,a,i,offering_id):
  self._student_access(a,i,offering_id);return tuple(x for x in self.repo.assignments_for_offering(offering_id) if x.state in {AssignmentState.PUBLISHED,AssignmentState.SCHEDULED})

 # LOT24 v0.25.1 hardening extensions
 def transition(self,a,i,assignment_id,*,to_state,expected_version):
  x=self.repo.assignment(i,assignment_id)
  if not x:raise ValueError('assignment_not_found')
  self._teacher(a,i,x.offering_id)
  if x.row_version!=expected_version:raise ValueError('assignment_concurrent_modification')
  target=AssignmentState(to_state);allowed={
   AssignmentState.DRAFT:{AssignmentState.SCHEDULED,AssignmentState.PUBLISHED,AssignmentState.ARCHIVED},
   AssignmentState.SCHEDULED:{AssignmentState.PUBLISHED,AssignmentState.CLOSED,AssignmentState.ARCHIVED},
   AssignmentState.PUBLISHED:{AssignmentState.CLOSED,AssignmentState.GRADING},
   AssignmentState.CLOSED:{AssignmentState.GRADING,AssignmentState.PUBLISHED},
   AssignmentState.GRADING:{AssignmentState.RESULTS_PUBLISHED,AssignmentState.CLOSED},
   AssignmentState.RESULTS_PUBLISHED:{AssignmentState.GRADING,AssignmentState.ARCHIVED},
   AssignmentState.ARCHIVED:set()}
  if target not in allowed[x.state]:raise ValueError('assignment_invalid_transition')
  y=replace(x,state=target,row_version=x.row_version+1,updated_at=self.now());self.repo.save_assignment(y,x.row_version);self._audit(a,'assignment.state.changed','assignment',x.id,{'from':x.state.value,'to':target.value});self._announce(y);return y
 def create_group(self,a,i,assignment_id,*,group_key,members):
  x=self.repo.assignment(i,assignment_id)
  if not x:raise ValueError('assignment_not_found')
  self._teacher(a,i,x.offering_id)
  if x.kind!=AssignmentKind.GROUP:raise ValueError('assignment_not_group')
  ids=tuple(dict.fromkeys(z.strip() for z in members if z.strip()))
  if not group_key.strip() or len(ids)<2:raise ValueError('assignment_invalid_group')
  for stu in ids:self._student_access(stu,i,x.offering_id)
  g=AssignmentGroup(uuid4().hex,i,x.id,group_key.strip(),ids,False,self.now());self.repo.save_group(g);self._audit(a,'assignment.group.created','assignment_group',g.id);return g
 def add_auto_item(self,a,i,assignment_id,*,kind,prompt,expected_answer,points,tolerance=None):
  x=self.repo.assignment(i,assignment_id)
  if not x:raise ValueError('assignment_not_found')
  self._teacher(a,i,x.offering_id)
  if x.state!=AssignmentState.DRAFT:raise ValueError('assignment_autograde_locked')
  k=QuestionKind(kind)
  if not prompt.strip() or not expected_answer.strip() or points<=0:raise ValueError('assignment_invalid_auto_item')
  q=AutoGradeItem(uuid4().hex,i,x.id,k,prompt.strip(),expected_answer.strip(),float(points),tolerance,self.now());self.repo.save_auto_item(q);return q
 def deterministic_grade(self,a,i,submission_id,*,answers):
  import math
  import sympy as sp
  s=self.repo.submission(i,submission_id)
  if not s:raise ValueError('submission_not_found')
  x=self.repo.assignment(i,s.assignment_id);self._teacher(a,i,x.offering_id)
  items=self.repo.auto_items(x.id);score=0.0;details=[]
  amap=dict(answers)
  for q in items:
   got=str(amap.get(q.id,'')).strip();ok=False
   if q.kind in {QuestionKind.MCQ,QuestionKind.TRUE_FALSE}:ok=got.casefold()==q.expected_answer.strip().casefold()
   elif q.kind==QuestionKind.NUMERIC:
    try:ok=math.isclose(float(got),float(q.expected_answer),abs_tol=q.tolerance or 1e-9,rel_tol=0)
    except ValueError:ok=False
   elif q.kind==QuestionKind.SYMBOLIC:
    try:ok=sp.simplify(sp.sympify(got)-sp.sympify(q.expected_answer))==0
    except Exception:ok=False
   else:continue
   if ok:score+=q.points
   details.append(f'{q.id}:{q.points if ok else 0}')
  return self.propose_grade(a,i,s.id,proposed_score=min(score,x.max_score),feedback='Correction déterministe',criterion_scores=details,confidence=1.0,source='deterministic_sympy')
 def grant_reopen(self,a,i,assignment_id,*,until,reason,student_account_id=None,group_key=None):
  x=self.repo.assignment(i,assignment_id)
  if not x:raise ValueError('assignment_not_found')
  self._teacher(a,i,x.offering_id)
  if until<=self.now() or not reason.strip() or (student_account_id and group_key):raise ValueError('assignment_invalid_reopen')
  g=ReopenGrant(uuid4().hex,i,x.id,student_account_id,group_key,until,reason.strip(),a,self.now());self.repo.save_reopen(g);self._audit(a,'assignment.reopened','assignment',x.id,{'reason':reason});return g
 def review_similarity(self,a,i,flag_id,*,decision):
  f=self.repo.similarity(flag_id)
  if not f or f.institution_id!=i:raise ValueError('similarity_not_found')
  x=self.repo.assignment(i,f.assignment_id);self._teacher(a,i,x.offering_id)
  state=ReviewState(decision);y=replace(f,review_state=state.value);self.repo.save_similarity(y);self._audit(a,'assignment.similarity.reviewed','similarity_flag',f.id,{'decision':state.value});return y
 # LOT24 v0.25.2 industrial closure
 def student_result(self,a,i,assignment_id):
  x=self.repo.assignment(i,assignment_id)
  if not x:raise ValueError('assignment_not_found')
  self._student_access(a,i,x.offering_id)
  if x.state!=AssignmentState.RESULTS_PUBLISHED:raise PermissionError('assignment_results_not_published')
  subs=self.repo.submissions_for_student(assignment_id,a)
  graded=[]
  for sub in subs:
   g=self.repo.grade_for_submission(sub.id)
   if g and g.final_score is not None:graded.append((sub,g))
  if not graded:raise ValueError('assignment_result_not_found')
  sub,g=max(graded,key=lambda z:z[0].attempt_no)
  return StudentResult(x.id,sub.id,float(g.final_score),x.max_score,g.feedback,True)
 def publish_results(self,a,i,assignment_id,*,expected_version):
  x=self.repo.assignment(i,assignment_id)
  if not x:raise ValueError('assignment_not_found')
  self._teacher(a,i,x.offering_id)
  if x.row_version!=expected_version:raise ValueError('assignment_concurrent_modification')
  if x.state!=AssignmentState.GRADING:raise ValueError('assignment_results_require_grading')
  subs=self.repo.submissions(x.id)
  if not subs:raise ValueError('assignment_results_no_submissions')
  if any((self.repo.grade_for_submission(s.id) is None or self.repo.grade_for_submission(s.id).final_score is None) for s in subs):raise ValueError('assignment_results_incomplete_grading')
  return self.transition(a,i,x.id,to_state=AssignmentState.RESULTS_PUBLISHED,expected_version=expected_version)
 def retract_results(self,a,i,assignment_id,*,expected_version,reason):
  x=self.repo.assignment(i,assignment_id)
  if not x:raise ValueError('assignment_not_found')
  self._teacher(a,i,x.offering_id)
  if x.row_version!=expected_version:raise ValueError('assignment_concurrent_modification')
  if x.state!=AssignmentState.RESULTS_PUBLISHED or not reason.strip():raise ValueError('assignment_invalid_result_retraction')
  y=self.transition(a,i,x.id,to_state=AssignmentState.GRADING,expected_version=expected_version)
  self._audit(a,'assignment.results.retracted','assignment',x.id,{'reason':reason.strip()})
  return y


 # ------------------------------------------------------------------
 # TP end to end: roster, teacher dashboard, student view, files,
 # notifications and AI-assisted grading. The runtime sets these hooks.
 # ------------------------------------------------------------------
 storage=None
 scanner=None
 notifier=None
 ai_grader=None
 people=None
 FILE_MAX_BYTES=20*1024*1024
 STUDENT_VISIBLE={AssignmentState.SCHEDULED,AssignmentState.PUBLISHED,AssignmentState.CLOSED,AssignmentState.GRADING,AssignmentState.RESULTS_PUBLISHED}

 def _person(self,i,account_id):
  info=dict(self.people(i,account_id) or {}) if self.people else {}
  return {'account_id':account_id,'display_name':info.get('display_name') or account_id,'matricule':info.get('matricule')}
 def _offering_students(self,i,offering_id):
  off=self.teaching_repo.offering(i,offering_id)
  if not off:return ()
  return tuple(dict.fromkeys(e.student_account_id for e in self.campus_repo.enrollments_for_cohort(off.cohort_id) if e.active))
 def _announce(self,x):
  """Tell every student of the course, at the same moment, about a TP or its results."""
  if not self.notifier:return 0
  off=self.teaching_repo.offering(x.institution_id,x.offering_id)
  course=off.label if off else 'Votre cours'
  link=f'/campus/tp/{x.institution_id}/{x.id}'
  if x.state in {AssignmentState.PUBLISHED,AssignmentState.SCHEDULED}:
   due=x.due_at.strftime('%d/%m/%Y à %H:%M UTC')
   return self.notifier.notify(self._offering_students(x.institution_id,x.offering_id),title=f'Nouveau TP : {x.title}',body=f'{course} : à déposer avant le {due}.',dedupe_key=f'assignment:{x.id}:published',deep_link=link,fire_at=x.opens_at)
  if x.state==AssignmentState.RESULTS_PUBLISHED:
   submitters={s.student_account_id for s in self.repo.submissions(x.id)}
   return self.notifier.notify(sorted(submitters),title=f'Résultat disponible : {x.title}',body=f'{course} : votre note est publiée.',dedupe_key=f'assignment:{x.id}:results:{x.row_version}',deep_link=link)
  return 0

 def offering_students(self,a,i,offering_id):
  """The list of students a teacher sees for a course (its cohort)."""
  self._teacher(a,i,offering_id)
  rows=[self._person(i,stu) for stu in self._offering_students(i,offering_id)]
  return tuple(sorted(rows,key=lambda r:(str(r['display_name']).casefold(),r['account_id'])))

 def _status_rows(self,x):
  """One row per enrolled student with where their TP stands."""
  subs=self.repo.submissions(x.id)
  by_student={}
  for sub in subs:by_student.setdefault(sub.student_account_id,[]).append(sub)
  group_latest={}
  if x.kind==AssignmentKind.GROUP:
   for sub in subs:
    if sub.group_key:
     g=self.repo.group(x.id,sub.group_key)
     for member in (g.member_account_ids if g else ()):
      prev=group_latest.get(member)
      if prev is None or sub.created_at>prev.created_at:group_latest[member]=sub
  students=list(self._offering_students(x.institution_id,x.offering_id))
  for extra in by_student:
   if extra not in students:students.append(extra)
  rows=[]
  for stu in students:
   own=sorted(by_student.get(stu,()),key=lambda z:z.attempt_no)
   last=own[-1] if own else group_latest.get(stu)
   grade=self.repo.grade_for_submission(last.id) if last else None
   if not last:status='not_submitted'
   elif grade and grade.final_score is not None:status='graded'
   elif last.state==SubmissionState.LATE:status='late'
   else:status='submitted'
   row=self._person(x.institution_id,stu)
   row.update({'status':status,'attempts':len(own),'submission_id':last.id if last else None,'submitted_at':last.submitted_at if last else None,'proposed_score':grade.proposed_score if grade else None,'final_score':grade.final_score if grade else None,'proposal_source':grade.proposal_source if grade else None})
   rows.append(row)
  order={'submitted':0,'late':1,'graded':2,'not_submitted':3}
  return sorted(rows,key=lambda r:(order[r['status']],str(r['display_name']).casefold()))
 @staticmethod
 def _counts(rows):
  c={'students':len(rows),'submitted':0,'late':0,'graded':0,'not_submitted':0,'to_validate':0}
  for r in rows:
   c[r['status']]+=1
   if r['status'] in {'submitted','late'} and r['proposed_score'] is not None:c['to_validate']+=1
  c['handed_in']=c['submitted']+c['late']+c['graded']
  return c

 def teacher_assignments(self,a,i,offering_id):
  """Every TP of a course for its teacher, drafts included, with hand-in counts."""
  self._teacher(a,i,offering_id)
  out=[]
  for x in sorted(self.repo.assignments_for_offering(offering_id),key=lambda z:z.due_at,reverse=True):
   if x.institution_id!=i:continue
   out.append({'assignment':x,'counts':self._counts(self._status_rows(x)),'criteria':self.repo.criteria(x.id)})
  return tuple(out)

 def submission_board(self,a,i,assignment_id):
  """The teacher's dashboard for one TP: who handed in, who is late, who is missing."""
  x=self.repo.assignment(i,assignment_id)
  if not x:raise ValueError('assignment_not_found')
  self._teacher(a,i,x.offering_id)
  rows=self._status_rows(x)
  return {'assignment':x,'criteria':self.repo.criteria(x.id),'auto_items':self.repo.auto_items(x.id) if hasattr(self.repo,'auto_items') else (),'counts':self._counts(rows),'students':tuple(rows)}

 def _attachments(self,s):
  out=[]
  for n,ref in enumerate(s.attachment_refs):
   key=key_under(ref,f'assignments/{s.institution_id}/{s.assignment_id}/{s.student_account_id}/')
   out.append({'index':n,'name':file_name_for_key(key) if key else ref,'downloadable':bool(key),'content_type':content_type_for_key(key) if key else None})
  return out

 def submission_detail(self,a,i,submission_id):
  s=self.repo.submission(i,submission_id)
  if not s:raise ValueError('submission_not_found')
  x=self.repo.assignment(i,s.assignment_id);self._teacher(a,i,x.offering_id)
  return {'assignment':x,'submission':s,'grade':self.repo.grade_for_submission(s.id),'student':self._person(i,s.student_account_id),'attachments':self._attachments(s),'criteria':self.repo.criteria(x.id)}

 def student_overview(self,a,i,offering_id):
  """The TPs a student sees for a course, with where their own work stands."""
  self._student_access(a,i,offering_id)
  out=[]
  for x in sorted(self.repo.assignments_for_offering(offering_id),key=lambda z:z.due_at):
   if x.institution_id!=i or x.state not in self.STUDENT_VISIBLE:continue
   own=self.repo.submissions_for_student(x.id,a)
   last=own[-1] if own else None
   result=None
   if x.state==AssignmentState.RESULTS_PUBLISHED and last:
    g=self.repo.grade_for_submission(last.id)
    if g and g.final_score is not None:result={'final_score':g.final_score,'max_score':x.max_score,'feedback':g.feedback}
   out.append({'assignment':x,'criteria':self.repo.criteria(x.id),'my_attempts':len(own),'my_last_submission':last,'my_attachments':self._attachments(last) if last else [],'can_submit':self._can_submit(x,a,len(own)),'result':result})
  return tuple(out)
 def _can_submit(self,x,a,attempts):
  now=self.now()
  if x.state not in {AssignmentState.PUBLISHED,AssignmentState.SCHEDULED}:return False
  if x.opens_at and now<x.opens_at:return False
  if attempts>=x.max_attempts:return False
  if x.closes_at and now>x.closes_at:
   grants=self.repo.reopens(x.id) if hasattr(self.repo,'reopens') else ()
   return any(g.until>=now and (g.student_account_id==a or (not g.student_account_id and not g.group_key)) for g in grants)
  return True

 def _check_own_refs(self,i,assignment_id,a,refs):
  """A stored file reference must point to this student's own upload folder."""
  own=f'assignments/{i}/{assignment_id}/{a}/'
  for ref in refs:
   if (ref.startswith('assignments/') or ref.startswith('campus-file://')) and not key_under(ref,own):raise PermissionError('assignment_attachment_forbidden')

 def upload_attachment(self,a,i,assignment_id,*,filename,payload):
  """A student adds a file (PDF or photo of the work) before submitting the TP."""
  if self.storage is None:raise ValueError('assignment_file_storage_unavailable')
  x=self.repo.assignment(i,assignment_id)
  if not x:raise ValueError('assignment_not_found')
  self._student_access(a,i,x.offering_id)
  if not self._can_submit(x,a,len(self.repo.submissions_for_student(x.id,a))):raise ValueError('assignment_not_open')
  if not payload or len(payload)>self.FILE_MAX_BYTES:raise ValueError('assignment_file_size_invalid')
  content_type=sniff_content_type(payload)
  if not content_type:raise ValueError('assignment_file_type_not_allowed')
  safe=safe_file_name(filename,content_type)
  if self.scanner:self.scanner.scan(payload,filename=safe)
  key=f'assignments/{i}/{x.id}/{a}/{uuid4().hex}/{safe}'
  self.storage.put(key,payload,content_type=content_type)
  self._audit(a,'assignment.attachment.uploaded','assignment',x.id,{'size_bytes':len(payload),'content_type':content_type})
  return {'ref':key,'name':safe,'content_type':content_type,'size_bytes':len(payload)}

 def attachment(self,a,i,submission_id,index):
  """Return (file name, content type, bytes) to the student who sent it or the course's teacher."""
  s=self.repo.submission(i,submission_id)
  if not s:raise ValueError('submission_not_found')
  x=self.repo.assignment(i,s.assignment_id)
  if a!=s.student_account_id:self._teacher(a,i,x.offering_id)
  if not 0<=index<len(s.attachment_refs):raise ValueError('assignment_attachment_not_found')
  key=key_under(s.attachment_refs[index],f'assignments/{i}/{s.assignment_id}/{s.student_account_id}/')
  if not key or self.storage is None:raise ValueError('assignment_attachment_not_a_file')
  return file_name_for_key(key),content_type_for_key(key),self.storage.read(key)

 def ai_propose_grade(self,a,i,submission_id):
  """Ask the AI for a proposed score. It stays a proposal: only the teacher validates."""
  s=self.repo.submission(i,submission_id)
  if not s:raise ValueError('submission_not_found')
  x=self.repo.assignment(i,s.assignment_id);self._teacher(a,i,x.offering_id)
  if not self.ai_grader:raise ValueError('assignment_ai_unavailable')
  if not s.text_content.strip():raise ValueError('assignment_ai_needs_text_answer')
  criteria=self.repo.criteria(x.id)
  proposal=self.ai_grader.grade(title=x.title,instructions=x.instructions,criteria=[(c.label,c.description,c.max_points) for c in criteria],max_score=x.max_score,answer=s.text_content)
  score=max(0.0,min(float(proposal['score']),x.max_score))
  lines=tuple(f"{c['label']}:{c['points']}" for c in proposal.get('criteria',()))
  return self.propose_grade(a,i,s.id,proposed_score=round(score,2),feedback=proposal.get('feedback',''),criterion_scores=lines,confidence=proposal.get('confidence'),source='ai_assist')
