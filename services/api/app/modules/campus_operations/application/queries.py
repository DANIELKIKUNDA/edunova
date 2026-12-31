"""Read side of campus_operations: never writes."""
from __future__ import annotations
import base64,hashlib,hmac,json,math,os,time,uuid
from dataclasses import replace
from app.modules.access_control.application.contracts import Permission as P, may, may_somewhere
from app.modules.engagement.application.contracts import NotificationIntent, EngagementCategory, DeliveryChannel
from app.modules.campus_operations.application.ports import CampusAccess
from app.modules.campus_operations.domain.model import *
from app.modules.campus_operations.domain.policies import CAMPUS_NOTICE_LIFETIME,CAMPUS_NOTICE_PRIORITY,institution_audience_includes,is_student,is_teacher,teaches_course


class CampusOperationsQueries:
 def __init__(self,repo,campus:CampusAccess,teaching,now,audit=None,secret=None,proximity_secret=None,engagement=None,delivery=None):self.repo=repo;self.campus=campus;self.teaching=teaching;self.now=now;self.audit=audit;self.engagement=engagement;self.delivery=delivery;self.secret=(secret or os.getenv('ATTENDANCE_QR_SECRET') or 'development-attendance-secret-change-me').encode();self.proximity_secret=(proximity_secret or os.getenv('ATTENDANCE_PROXIMITY_SECRET') or 'development-proximity-secret-change-me').encode()
 def notify(self,account,title,body,key,link='/campus'):
  if not self.engagement:return False
  now=self.now();return self.engagement.schedule(NotificationIntent(id=f'cn_{uuid.uuid4().hex}',account_id=account,dedupe_key=key,category=EngagementCategory.SYSTEM,channel=DeliveryChannel.PUSH,title=title,body=body,deep_link=link,fire_at=now,expires_at=now+CAMPUS_NOTICE_LIFETIME,priority=CAMPUS_NOTICE_PRIORITY))
 def announcement_targets(self,i,x):
  if x.offering_id:
   off=self.teaching.offering(i,x.offering_id)
   if not off:return ()
   students=list(self.campus.cohort_student_ids(off.cohort_id))
   teachers=[t.teacher_account_id for t in self.teaching.list_assignments(x.offering_id) if t.active]
   return tuple(students if x.audience in {'students','offering'} else teachers if x.audience=='teachers' else students+teachers)
  members=self.campus.active_members(i);return tuple(m.account_id for m in members if institution_audience_includes(x.audience,m.role))
 def member(self,a,i):
  m=self.campus.active_member(i,a)
  if not m:raise PermissionError('campus_active_membership_required')
  return m
 def _unit_of(self,i,off):
  def find():
   cohort=self.campus.cohort(i,off.cohort_id);return cohort.program_unit_id if cohort else None
  return find
 def may_in_course(self,m,i,offering_id,permission):
  off=self.teaching.offering(i,offering_id)
  return bool(off) and may(m,permission,self._unit_of(i,off),teaches=teaches_course(m.role,self.teaching.assignment(offering_id,m.account_id)))
 def staff(self,a,i,offering,permission):
  m=self.member(a,i)
  if not self.teaching.offering(i,offering):raise ValueError('teaching_offering_not_found')
  if not self.may_in_course(m,i,offering,permission):raise PermissionError('attendance_teacher_required')
  return m
 def policy(self,i):return self.repo.policy(i) or AttendancePolicy.default(i,self.now())
 def session(self,i,sid):
  x=self.repo.attendance_session(i,sid)
  if not x:raise ValueError('attendance_session_not_found')
  return x
 def qr_token(self,a,i,sid):
  x=self.session(i,sid);self.staff(a,i,x.offering_id,P.ATTENDANCE_OPEN)
  AttendanceSession.ensure_teaching_session_available(self.teaching.session(i,x.teaching_session_id))
  x.ensure_code_window(self.now())
  p=self.policy(i);slot=int(self.now().timestamp())//p.qr_ttl_seconds;payload={'v':1,'i':i,'s':sid,'e':x.qr_epoch,'t':slot};raw=json.dumps(payload,separators=(',',':'),sort_keys=True).encode();sig=hmac.new(self.secret,raw,hashlib.sha256).digest();return base64.urlsafe_b64encode(raw+sig).decode().rstrip('=')
 def verify(self,token,i,sid):
  try:
   data=base64.urlsafe_b64decode(token+'='*(-len(token)%4));raw,sig=data[:-32],data[-32:]
   if not hmac.compare_digest(sig,hmac.new(self.secret,raw,hashlib.sha256).digest()):raise ValueError
   p=json.loads(raw);pol=self.policy(i);slot=int(self.now().timestamp())//pol.qr_ttl_seconds
   if p['i']!=i or p['s']!=sid or p['t'] not in {slot,slot-1}:raise ValueError
   x=self.repo.attendance_session(i,sid)
   if not x or not x.accepts_qr(p['e'],self.now):raise ValueError
   AttendanceSession.ensure_teaching_session_available(self.teaching.session(i,x.teaching_session_id))
   return x,pol
  except Exception:raise ValueError('attendance_qr_invalid_or_expired')
 def proximity_token(self,a,i,sid):
  x=self.session(i,sid);self.staff(a,i,x.offering_id,P.ATTENDANCE_OPEN)
  x.ensure_open()
  p=self.policy(i)
  p.ensure_proximity_enabled()
  slot=int(self.now().timestamp())//p.proximity_ttl_seconds;payload={'v':1,'i':i,'s':sid,'e':x.qr_epoch,'p':slot};raw=json.dumps(payload,separators=(',',':'),sort_keys=True).encode();sig=hmac.new(self.proximity_secret,raw,hashlib.sha256).digest();return base64.urlsafe_b64encode(raw+sig).decode().rstrip('=')
 def verify_proximity(self,token,i,sid,x,p):
  if p.proximity_mode==ProximityMode.NONE:return True
  if not token:return False
  try:
   data=base64.urlsafe_b64decode(token+'='*(-len(token)%4));raw,sig=data[:-32],data[-32:]
   if not hmac.compare_digest(sig,hmac.new(self.proximity_secret,raw,hashlib.sha256).digest()):return False
   q=json.loads(raw);slot=int(self.now().timestamp())//p.proximity_ttl_seconds
   return q.get('i')==i and q.get('s')==sid and q.get('e')==x.qr_epoch and q.get('p') in {slot,slot-1}
  except Exception:return False
 def roster(self,a,i,sid):
  x=self.session(i,sid);self.staff(a,i,x.offering_id,P.ATTENDANCE_VIEW);return self.repo.records(sid)
 def attendance_board(self,a,i,teaching_session_id):
  member=self.member(a,i)
  lesson=self.teaching.session(i,teaching_session_id)
  if not lesson:raise ValueError('teaching_session_not_found')
  offering=self.teaching.offering(i,lesson.offering_id)
  if not offering:raise ValueError('teaching_offering_not_found')
  session=self.repo.attendance_for_teaching_session(i,teaching_session_id)
  if is_student(member.role):
   if not offering.is_published or offering.cohort_id not in self.campus.enrolled_cohort_ids(i,a):raise PermissionError('attendance_enrollment_required')
   return {'session':session,'roster':[],'record':self.repo.record(session.id,a) if session else None,'absences':[r for r in (self.absence_requests(a,i) if may_somewhere(member,P.ATTENDANCE_ABSENCES_VIEW) else ()) if session and r.attendance_session_id==session.id]}
  self.staff(a,i,offering.id,P.ATTENDANCE_VIEW)
  roster=[]
  for student in self.campus.cohort_student_ids(offering.cohort_id):
   recorded=self.repo.record(session.id,student) if session else None
   if not recorded and self.delivery:
    try:self.delivery.assert_student_eligible(student,i,offering.id)
    except (ValueError,PermissionError):continue
   person=self.people(i,student) if getattr(self,'people',None) else {}
   roster.append({'account_id':student,'display_name':person.get('display_name'),'matricule':person.get('matricule'),'record':recorded})
  return {'session':session,'roster':roster,'record':None,'absences':[r for r in (self.absence_requests(a,i) if may_somewhere(member,P.ATTENDANCE_ABSENCES_VIEW) else ()) if session and r.attendance_session_id==session.id]}
 def absence_requests(self,a,i):
  m=self.member(a,i)
  if not is_student(m.role) and not may_somewhere(m,P.ATTENDANCE_ABSENCES_VIEW):raise PermissionError('absence_read_forbidden')
  xs=self.repo.absences(i)
  if may(m,P.ATTENDANCE_ABSENCES_VIEW):return xs
  if is_student(m.role):return tuple(x for x in xs if x.student_account_id==a)
  result=[]
  for x in xs:
   session=self.repo.attendance_session(i,x.attendance_session_id)
   if session and self.may_in_course(m,i,session.offering_id,P.ATTENDANCE_ABSENCES_VIEW):
    result.append(x)
  return tuple(result)
 def calendar(self,a,i):
  m=self.member(a,i);xs=self.repo.events(i)
  if not is_student(m.role):return xs
  cohorts=self.campus.enrolled_cohort_ids(i,a)
  result=[]
  for x in xs:
   offering=self.teaching.offering(i,x.offering_id) if x.offering_id else None
   if x.offering_id and (not offering or offering.cohort_id not in cohorts):continue
   if x.cohort_id is not None and x.cohort_id not in cohorts:continue
   result.append(x)
  return tuple(result)
