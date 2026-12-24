"""Read side of assignments: never writes."""
from dataclasses import replace
from uuid import uuid4
from app.modules.campus.application.contracts import MemberRole
from app.modules.assignments.application.ports import CampusAccess
from app.modules.teaching.application.contracts import CourseState
from app.modules.assignments.domain.model import *
from app.shared.campus_files import content_type_for_key,file_name_for_key,key_under,safe_file_name,sniff_content_type
ADMIN={MemberRole.OWNER,MemberRole.RECTOR,MemberRole.ADMIN,MemberRole.ACADEMIC_ADMIN,MemberRole.FACULTY_ADMIN}


class AssignmentQueries:
 storage=None
 scanner=None
 notifier=None
 ai_grader=None
 people=None
 FILE_MAX_BYTES=20*1024*1024
 STUDENT_VISIBLE={AssignmentState.SCHEDULED,AssignmentState.PUBLISHED,AssignmentState.CLOSED,AssignmentState.GRADING,AssignmentState.RESULTS_PUBLISHED}
 def __init__(self,repo,campus:CampusAccess,teaching_repo,now,audit=None):self.repo=repo;self.campus=campus;self.teaching_repo=teaching_repo;self.now=now;self.audit=audit
 def _member(self,a,i):
  m=self.campus.active_member(i,a)
  if not m:raise PermissionError('assignment_membership_required')
  return m
 def teacher(self,a,i,o):
  m=self._member(a,i);off=self.teaching_repo.offering(i,o)
  if not off:raise ValueError('assignment_offering_not_found')
  if m.role in ADMIN:return m
  ass=self.teaching_repo.assignment(o,a)
  if m.role==MemberRole.TEACHER and ass and ass.active:return m
  raise PermissionError('assignment_teacher_required')
 def student_access(self,a,i,o):
  m=self._member(a,i)
  if m.role!=MemberRole.STUDENT:raise PermissionError('assignment_student_required')
  off=self.teaching_repo.offering(i,o)
  if not off or off.state!=CourseState.PUBLISHED:raise PermissionError('assignment_offering_unavailable')
  if off.cohort_id not in self.campus.enrolled_cohort_ids(i,a):raise PermissionError('assignment_not_enrolled')
  return off
 def student_assignments(self,a,i,offering_id):
  self.student_access(a,i,offering_id);return tuple(x for x in self.repo.assignments_for_offering(offering_id) if x.state in {AssignmentState.PUBLISHED,AssignmentState.SCHEDULED})
 def student_result(self,a,i,assignment_id):
  x=self.repo.assignment(i,assignment_id)
  if not x:raise ValueError('assignment_not_found')
  self.student_access(a,i,x.offering_id)
  if x.state!=AssignmentState.RESULTS_PUBLISHED:raise PermissionError('assignment_results_not_published')
  subs=self.repo.submissions_for_student(assignment_id,a)
  graded=[]
  for sub in subs:
   g=self.repo.grade_for_submission(sub.id)
   if g and g.final_score is not None:graded.append((sub,g))
  if not graded:raise ValueError('assignment_result_not_found')
  sub,g=max(graded,key=lambda z:z[0].attempt_no)
  return StudentResult(x.id,sub.id,float(g.final_score),x.max_score,g.feedback,True)
 def _person(self,i,account_id):
  info=dict(self.people(i,account_id) or {}) if self.people else {}
  return {'account_id':account_id,'display_name':info.get('display_name') or account_id,'matricule':info.get('matricule')}
 def offering_students_of(self,i,offering_id):
  off=self.teaching_repo.offering(i,offering_id)
  if not off:return ()
  return tuple(dict.fromkeys(self.campus.cohort_student_ids(off.cohort_id)))
 def offering_students(self,a,i,offering_id):
  """The list of students a teacher sees for a course (its cohort)."""
  self.teacher(a,i,offering_id)
  rows=[self._person(i,stu) for stu in self.offering_students_of(i,offering_id)]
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
  students=list(self.offering_students_of(x.institution_id,x.offering_id))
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
   row|={'status':status,'attempts':len(own),'submission_id':last.id if last else None,'submitted_at':last.submitted_at if last else None,'proposed_score':grade.proposed_score if grade else None,'final_score':grade.final_score if grade else None,'proposal_source':grade.proposal_source if grade else None}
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
  self.teacher(a,i,offering_id)
  out=[]
  for x in sorted(self.repo.assignments_for_offering(offering_id),key=lambda z:z.due_at,reverse=True):
   if x.institution_id!=i:continue
   out.append({'assignment':x,'counts':self._counts(self._status_rows(x)),'criteria':self.repo.criteria(x.id)})
  return tuple(out)
 def submission_board(self,a,i,assignment_id):
  """The teacher's dashboard for one TP: who handed in, who is late, who is missing."""
  x=self.repo.assignment(i,assignment_id)
  if not x:raise ValueError('assignment_not_found')
  self.teacher(a,i,x.offering_id)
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
  x=self.repo.assignment(i,s.assignment_id);self.teacher(a,i,x.offering_id)
  return {'assignment':x,'submission':s,'grade':self.repo.grade_for_submission(s.id),'student':self._person(i,s.student_account_id),'attachments':self._attachments(s),'criteria':self.repo.criteria(x.id)}
 def student_overview(self,a,i,offering_id):
  """The TPs a student sees for a course, with where their own work stands."""
  self.student_access(a,i,offering_id)
  out=[]
  for x in sorted(self.repo.assignments_for_offering(offering_id),key=lambda z:z.due_at):
   if x.institution_id!=i or x.state not in self.STUDENT_VISIBLE:continue
   own=self.repo.submissions_for_student(x.id,a)
   last=own[-1] if own else None
   result=None
   if x.state==AssignmentState.RESULTS_PUBLISHED and last:
    g=self.repo.grade_for_submission(last.id)
    if g and g.final_score is not None:result={'final_score':g.final_score,'max_score':x.max_score,'feedback':g.feedback}
   out.append({'assignment':x,'criteria':self.repo.criteria(x.id),'my_attempts':len(own),'my_last_submission':last,'my_attachments':self._attachments(last) if last else [],'can_submit':self.can_submit(x,a,len(own)),'result':result})
  return tuple(out)
 def can_submit(self,x,a,attempts):
  now=self.now()
  if x.state not in {AssignmentState.PUBLISHED,AssignmentState.SCHEDULED}:return False
  if x.opens_at and now<x.opens_at:return False
  if attempts>=x.max_attempts:return False
  if x.closes_at and now>x.closes_at:
   grants=self.repo.reopens(x.id) if hasattr(self.repo,'reopens') else ()
   return any(g.until>=now and (g.student_account_id==a or (not g.student_account_id and not g.group_key)) for g in grants)
  return True
 def check_own_refs(self,i,assignment_id,a,refs):
  """A stored file reference must point to this student's own upload folder."""
  own=f'assignments/{i}/{assignment_id}/{a}/'
  for ref in refs:
   if (ref.startswith('assignments/') or ref.startswith('campus-file://')) and not key_under(ref,own):raise PermissionError('assignment_attachment_forbidden')
 def attachment(self,a,i,submission_id,index):
  """Return (file name, content type, bytes) to the student who sent it or the course's teacher."""
  s=self.repo.submission(i,submission_id)
  if not s:raise ValueError('submission_not_found')
  x=self.repo.assignment(i,s.assignment_id)
  if a!=s.student_account_id:self.teacher(a,i,x.offering_id)
  if not 0<=index<len(s.attachment_refs):raise ValueError('assignment_attachment_not_found')
  key=key_under(s.attachment_refs[index],f'assignments/{i}/{s.assignment_id}/{s.student_account_id}/')
  if not key or self.storage is None:raise ValueError('assignment_attachment_not_a_file')
  return file_name_for_key(key),content_type_for_key(key),self.storage.read(key)
