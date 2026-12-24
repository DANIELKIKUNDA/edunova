"""Read side of campus_operations: never writes."""
from __future__ import annotations
import base64,hashlib,hmac,json,math,os,time,uuid
from dataclasses import replace
from datetime import timedelta
from app.modules.engagement.application.contracts import NotificationIntent, EngagementCategory, DeliveryChannel
from app.modules.campus.application.contracts import MemberRole
from app.modules.campus_operations.application.ports import CampusAccess
from app.modules.campus_operations.domain.model import *


class CampusOperationsQueries:
 def __init__(self,repo,campus:CampusAccess,teaching,now,audit=None,secret=None,proximity_secret=None,engagement=None,delivery=None):self.repo=repo;self.campus=campus;self.teaching=teaching;self.now=now;self.audit=audit;self.engagement=engagement;self.delivery=delivery;self.secret=(secret or os.getenv('ATTENDANCE_QR_SECRET') or 'development-attendance-secret-change-me').encode();self.proximity_secret=(proximity_secret or os.getenv('ATTENDANCE_PROXIMITY_SECRET') or 'development-proximity-secret-change-me').encode()
 def notify(self,account,title,body,key,link='/campus'):
  if not self.engagement:return False
  now=self.now();return self.engagement.schedule(NotificationIntent(id=f'cn_{uuid.uuid4().hex}',account_id=account,dedupe_key=key,category=EngagementCategory.SYSTEM,channel=DeliveryChannel.PUSH,title=title,body=body,deep_link=link,fire_at=now,expires_at=now+timedelta(days=7),priority=85))
 def announcement_targets(self,i,x):
  if x.offering_id:
   off=self.teaching.offering(i,x.offering_id)
   if not off:return ()
   students=list(self.campus.cohort_student_ids(off.cohort_id))
   teachers=[t.teacher_account_id for t in self.teaching.list_assignments(x.offering_id) if t.active]
   return tuple(students if x.audience in {'students','offering'} else teachers if x.audience=='teachers' else students+teachers)
  members=self.campus.active_members(i);return tuple(m.account_id for m in members if (x.audience=='institution' or x.audience=='students' and m.role==MemberRole.STUDENT or x.audience=='teachers' and m.role==MemberRole.TEACHER))
 def member(self,a,i):
  m=self.campus.active_member(i,a)
  if not m:raise PermissionError('campus_active_membership_required')
  return m
 def staff(self,a,i,offering):
  m=self.member(a,i)
  if m.role in {MemberRole.OWNER,MemberRole.RECTOR,MemberRole.ADMIN,MemberRole.ACADEMIC_ADMIN}:return m
  ta=self.teaching.assignment(offering,a)
  if m.role!=MemberRole.TEACHER or not ta or not ta.active:raise PermissionError('attendance_teacher_required')
  return m
 def policy(self,i):return self.repo.policy(i) or AttendancePolicy('default',i,15,True,False,None,None,80,50,False,ProximityMode.NONE,10,1,self.now())
 def session(self,i,sid):
  x=self.repo.attendance_session(i,sid)
  if not x:raise ValueError('attendance_session_not_found')
  return x
 def qr_token(self,a,i,sid):
  x=self.session(i,sid);self.staff(a,i,x.offering_id)
  if x.state!=AttendanceSessionState.OPEN:raise ValueError('attendance_not_open')
  p=self.policy(i);slot=int(self.now().timestamp())//p.qr_ttl_seconds;payload={'v':1,'i':i,'s':sid,'e':x.qr_epoch,'t':slot};raw=json.dumps(payload,separators=(',',':'),sort_keys=True).encode();sig=hmac.new(self.secret,raw,hashlib.sha256).digest();return base64.urlsafe_b64encode(raw+sig).decode().rstrip('=')
 def verify(self,token,i,sid):
  try:
   data=base64.urlsafe_b64decode(token+'='*(-len(token)%4));raw,sig=data[:-32],data[-32:]
   if not hmac.compare_digest(sig,hmac.new(self.secret,raw,hashlib.sha256).digest()):raise ValueError
   p=json.loads(raw);pol=self.policy(i);slot=int(self.now().timestamp())//pol.qr_ttl_seconds
   if p['i']!=i or p['s']!=sid or p['t'] not in {slot,slot-1}:raise ValueError
   x=self.repo.attendance_session(i,sid)
   if not x or x.state!=AttendanceSessionState.OPEN or p['e']!=x.qr_epoch or not(x.opens_at<=self.now()<=x.closes_at):raise ValueError
   return x,pol
  except Exception:raise ValueError('attendance_qr_invalid_or_expired')
 def proximity_token(self,a,i,sid):
  x=self.session(i,sid);self.staff(a,i,x.offering_id)
  if x.state!=AttendanceSessionState.OPEN:raise ValueError('attendance_not_open')
  p=self.policy(i)
  if p.proximity_mode!=ProximityMode.SIGNED_BEACON:raise ValueError('attendance_proximity_not_enabled')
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
  x=self.session(i,sid);self.staff(a,i,x.offering_id);return self.repo.records(sid)
 def absence_requests(self,a,i):
  m=self.member(a,i);xs=self.repo.absences(i)
  return tuple(x for x in xs if m.role!=MemberRole.STUDENT or x.student_account_id==a)
 def calendar(self,a,i):
  m=self.member(a,i);xs=self.repo.events(i)
  if m.role!=MemberRole.STUDENT:return xs
  cohorts=self.campus.enrolled_cohort_ids(i,a);return tuple(x for x in xs if x.cohort_id is None or x.cohort_id in cohorts)
