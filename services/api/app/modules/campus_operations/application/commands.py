"""Write side of campus_operations: each command is one transaction."""
from __future__ import annotations
from app.modules.access_control.application.contracts import Permission as P, may, may_somewhere
from app.shared.application.ports.unit_of_work import transactional
import base64,hashlib,hmac,json,os,time,uuid
from app.modules.engagement.application.contracts import NotificationIntent, EngagementCategory, DeliveryChannel
from app.modules.campus_operations.application.ports import CampusAccess
from app.modules.campus_operations.domain.model import *
from app.modules.campus_operations.domain.policies import audience_admits,ensure_calendar_scope,is_student,is_teacher,teaches_course


class CampusOperationsCommands:
 def __init__(self, queries, unit_of_work, repo,campus:CampusAccess,teaching,now,audit=None,secret=None,proximity_secret=None,engagement=None,delivery=None):self.queries=queries;self.unit_of_work=unit_of_work;self.repo=repo;self.campus=campus;self.teaching=teaching;self.now=now;self.audit=audit;self.engagement=engagement;self.delivery=delivery;self.secret=(secret or os.getenv('ATTENDANCE_QR_SECRET') or 'development-attendance-secret-change-me').encode();self.proximity_secret=(proximity_secret or os.getenv('ATTENDANCE_PROXIMITY_SECRET') or 'development-proximity-secret-change-me').encode()
 def _audit(self,a,action,t,id,meta=None):
  if self.audit:self.audit.write(actor_id=a,action=action,entity_type=t,entity_id=id,metadata=meta or {})
 @transactional
 def configure_policy(self,a,i,qr_ttl_seconds=DEFAULT_QR_TTL_SECONDS,require_device_binding=True,require_location=False,location_latitude=None,location_longitude=None,radius_meters=DEFAULT_RADIUS_METERS,max_accuracy_meters=DEFAULT_MAX_ACCURACY_METERS,require_network_proof=False,proximity_mode='none',proximity_ttl_seconds=DEFAULT_PROXIMITY_TTL_SECONDS):
  m=self.queries.member(a,i)
  if not may(m,P.ATTENDANCE_RULES):raise PermissionError('attendance_admin_required')
  x=AttendancePolicy.configure(self.repo.policy(i),f'ap_{uuid.uuid4().hex}',i,qr_ttl_seconds=qr_ttl_seconds,require_device_binding=require_device_binding,require_location=require_location,location_latitude=location_latitude,location_longitude=location_longitude,radius_meters=radius_meters,max_accuracy_meters=max_accuracy_meters,require_network_proof=require_network_proof,proximity_mode=proximity_mode,proximity_ttl_seconds=proximity_ttl_seconds,now=self.now());self.repo.save_policy(x);self._audit(a,'attendance.policy.updated','institution',i,{'qr_ttl':qr_ttl_seconds});return x
 @transactional
 def create_attendance(self,a,i,teaching_session_id,opens_at=None,closes_at=None):
  ts=self.teaching.session(i,teaching_session_id)
  if not ts:raise ValueError('teaching_session_not_found')
  self.queries.staff(a,i,ts.offering_id,P.ATTENDANCE_OPEN)
  AttendanceSession.ensure_none_exists(self.repo.attendance_for_teaching_session(i,teaching_session_id))
  x=AttendanceSession.plan(f'att_{uuid.uuid4().hex}',i,teaching_session_id,ts,opens_at=opens_at,closes_at=closes_at,created_by=a,now=self.now());self.repo.save_session(x);return x
 @transactional
 def open(self,a,i,sid,expected_version):
  x=self.repo.attendance_session(i,sid)
  if not x:raise ValueError('attendance_session_not_found')
  self.queries.staff(a,i,x.offering_id,P.ATTENDANCE_OPEN)
  AttendanceSession.ensure_teaching_session_available(self.teaching.session(i,x.teaching_session_id))
  y=x.open(expected_version,self.now());self.repo.save_session(y,x.row_version);self._audit(a,'attendance.opened','attendance_session',sid);return y
 @transactional
 def close(self,a,i,sid,expected_version):
  x=self.queries.session(i,sid);self.queries.staff(a,i,x.offering_id,P.ATTENDANCE_CLOSE)
  y=x.close(expected_version,self.now());self.repo.save_session(y,x.row_version)
  off=self.teaching.offering(i,x.offering_id);now=self.now()
  if off:
   for student_id in self.campus.cohort_student_ids(off.cohort_id):
    if not self.repo.record(sid,student_id):
     if self.delivery:
      try:self.delivery.assert_student_eligible(student_id,i,x.offering_id)
      except (PermissionError,ValueError):continue
     req=self.repo.absence_for_student_session(sid,student_id);justified=bool(req and req.is_approved)
     self.repo.save_record(AttendanceRecord(f'ar_{uuid.uuid4().hex}',i,sid,student_id,AttendanceStatus.JUSTIFIED if justified else AttendanceStatus.ABSENT,now,'closure',None,0,AttendanceReview.CONFIRMED if justified else AttendanceReview.CLEAR,'approved_absence_on_close' if justified else 'auto_absent_on_close',1,now))
  self._audit(a,'attendance.closed','attendance_session',sid);return y
 @transactional
 def bind_device(self,a,i,device_id):
  m=self.queries.member(a,i)
  AttendanceRecord.ensure_device_bindable(m.role,device_id)
  existing=self.repo.bound_device(i,a)
  if existing and existing!=device_id:raise PermissionError('attendance_device_change_requires_admin')
  self.repo.bind_device(i,a,device_id,self.now());return {'bound':True,'device_id':device_id}
 @transactional
 def scan(self,a,i,sid,token,device_id=None,latitude=None,longitude=None,accuracy_m=None,network_proof=False,proximity_token=None):
  m=self.queries.member(a,i)
  if not is_student(m.role):raise PermissionError('attendance_student_required')
  x,p=self.queries.verify(token,i,sid)
  off=self.teaching.offering(i,x.offering_id)
  if not off or a not in self.campus.cohort_student_ids(off.cohort_id):raise PermissionError('attendance_enrollment_required')
  if self.delivery:self.delivery.assert_student_eligible(a,i,x.offering_id)
  AttendanceRecord.ensure_not_recorded(self.repo.record(sid,a))
  found=p.assess_scan(device_id=device_id,bound_device=lambda:self.repo.bound_device(i,a),proximity_verified=lambda:self.queries.verify_proximity(proximity_token,i,sid,x,p),latitude=latitude,longitude=longitude,accuracy_m=accuracy_m)
  risk=found.risk_score;review=found.review;now=self.now();status=x.arrival_status(now)
  rec=AttendanceRecord(f'ar_{uuid.uuid4().hex}',i,sid,a,status,now,'dynamic_qr',device_id,risk,review,','.join(found.evidence),1,now);self.repo.save_record(rec);self._audit(a,'attendance.scanned','attendance_record',rec.id,{'risk':risk,'review':review.value});return rec
 @transactional
 def review(self,a,i,sid,student_account_id,status,decision,reason,expected_version):
  x=self.queries.session(i,sid);self.queries.staff(a,i,x.offering_id,P.ATTENDANCE_CORRECT);r=self.repo.record(sid,student_account_id)
  AttendanceRecord.ensure_reviewable(r,expected_version,reason)
  y=r.reviewed(status,decision,reason,self.now());self.repo.save_record(y,r.row_version);self._audit(a,'attendance.reviewed','attendance_record',r.id,{'decision':decision,'reason':reason});return y
 @transactional
 def create_announcement(self,a,i,title,body,audience='institution',offering_id=None,publish_at=None):
  m=self.queries.member(a,i)
  if not may_somewhere(m,P.COMMUNICATION_ANNOUNCE):raise PermissionError('announcement_staff_required')
  if offering_id:self.queries.staff(a,i,offering_id,P.COMMUNICATION_ANNOUNCE)
  elif not may(m,P.COMMUNICATION_ANNOUNCE):raise PermissionError('announcement_teacher_offering_required')
  x=Announcement.compose(f'an_{uuid.uuid4().hex}',i,offering_id,title=title,body=body,audience=audience,publish_at=publish_at,created_by=a,clock=self.now);state=x.state;self.repo.save_announcement(x);self._audit(a,'announcement.created','announcement',x.id,{'audience':audience,'state':state.value});
  if x.is_published:
   for target in self.queries.announcement_targets(i,x):self.queries.notify(target,title.strip(),body.strip(),f'announcement:{x.id}',f'/campus/announcements/{x.id}')
  return x
 @transactional
 def retract_announcement(self,a,i,id,reason,expected_version):
  x=self.repo.announcement(i,id)
  Announcement.ensure_retractable(x,expected_version,reason)
  if x.offering_id:self.queries.staff(a,i,x.offering_id,P.COMMUNICATION_RETRACT)
  # An institution-wide announcement belongs to the administration, as at creation.
  elif not may(self.queries.member(a,i),P.COMMUNICATION_RETRACT):raise PermissionError('announcement_staff_required')
  y=x.retract(self.now());self.repo.save_announcement(y,x.row_version);self._audit(a,'announcement.retracted','announcement',id,{'reason':reason});return y
 @transactional
 def announcements(self,a,i):
  m=self.queries.member(a,i);items=self.repo.announcements(i);now=self.now();result=[]
  for x in items:
   if x.is_due(now):
    x=x.publish(now);self.repo.save_announcement(x,x.row_version-1)
    for target in self.queries.announcement_targets(i,x):self.queries.notify(target,x.title,x.body,f'announcement:{x.id}',f'/campus/announcements/{x.id}')
   if not x.is_published:continue
   if not audience_admits(x.audience,m.role):continue
   if x.offering_id:
    off=self.teaching.offering(i,x.offering_id)
    if is_student(m.role) and (not off or a not in self.campus.cohort_student_ids(off.cohort_id)):continue
    if is_teacher(m.role) and not teaches_course(m.role,self.teaching.assignment(x.offering_id,a)):continue
   result.append(x)
  return tuple(result)
 @transactional
 def submit_absence(self,a,i,sid,reason,evidence_uri=None):
  m=self.queries.member(a,i)
  AbsenceRequest.ensure_submittable(m.role,reason)
  sess=self.repo.attendance_session(i,sid)
  if not sess:raise ValueError('attendance_session_not_found')
  off=self.teaching.offering(i,sess.offering_id)
  if not off or a not in self.campus.cohort_student_ids(off.cohort_id):raise PermissionError('attendance_enrollment_required')
  if self.delivery:self.delivery.assert_student_eligible(a,i,sess.offering_id)
  AbsenceRequest.ensure_none_exists(self.repo.absence_for_student_session(sid,a))
  now=self.now();x=AbsenceRequest(f'abs_{uuid.uuid4().hex}',i,sid,a,reason.strip(),evidence_uri,AbsenceRequestState.PENDING,None,None,1,now,now);self.repo.save_absence(x);self._audit(a,'absence.submitted','absence_request',x.id);return x
 @transactional
 def decide_absence(self,a,i,id,decision,reason,expected_version):
  x=self.repo.absence_request(i,id)
  AbsenceRequest.ensure_decidable(x,expected_version,decision,reason)
  sess=self.repo.attendance_session(i,x.attendance_session_id);self.queries.staff(a,i,sess.offering_id,P.ATTENDANCE_ABSENCES_DECIDE)
  now=self.now();y=x.decide(decision,reason,a,now);self.repo.save_absence(y,x.row_version)
  if decision=='approved':
   r=self.repo.record(x.attendance_session_id,x.student_account_id)
   if r:
    z=r.justified_by_absence(id,now);self.repo.save_record(z,r.row_version)
  self._audit(a,'absence.decided','absence_request',id,{'decision':decision,'reason':reason});self.queries.notify(x.student_account_id,'Justificatif d’absence',f'Décision : {decision}. {reason}',f'absence:{id}:{decision}',f'/campus/absences/{id}');return y
 @transactional
 def create_event(self,a,i,kind,title,starts_at,ends_at,details='',location=None,offering_id=None,cohort_id=None,source_ref=None):
  m=self.queries.member(a,i)
  if not may_somewhere(m,P.CALENDAR_CREATE):raise PermissionError('calendar_staff_required')
  if offering_id:self.queries.staff(a,i,offering_id,P.CALENDAR_CREATE)
  elif not may(m,P.CALENDAR_CREATE):raise PermissionError('calendar_teacher_offering_required')
  offering=self.teaching.offering(i,offering_id) if offering_id else None
  cohort_id=ensure_calendar_scope(offering_id,cohort_id,offering,lambda:bool(self.campus.cohort(i,cohort_id)))
  x=CalendarEvent.schedule(f'cev_{uuid.uuid4().hex}',i,offering_id,cohort_id,kind=kind,title=title,details=details,starts_at=starts_at,ends_at=ends_at,location=location,source_ref=source_ref,created_by=a,clock=self.now);self.repo.save_event(x);self._audit(a,'calendar.created','calendar_event',x.id,{'kind':kind});
  if cohort_id:
   for student_id in self.campus.cohort_student_ids(cohort_id):
    self.queries.notify(student_id,title.strip(),details.strip() or title.strip(),f'calendar:{x.id}',f'/campus/calendar/{x.id}')
  return x
 @transactional
 def update_event_state(self,a,i,id,state,reason,expected_version):
  x=self.repo.event(i,id)
  CalendarEvent.ensure_transition_allowed(x,expected_version,state,reason)
  if x.offering_id:self.queries.staff(a,i,x.offering_id,P.CALENDAR_MANAGE)
  else:
   m=self.queries.member(a,i)
   if not may(m,P.CALENDAR_MANAGE):raise PermissionError('calendar_admin_required')
  y=x.moved_to(state,self.now());self.repo.save_event(y,x.row_version);self._audit(a,'calendar.state_changed','calendar_event',id,{'state':state,'reason':reason});return y
 @transactional
 def operations_dashboard(self,a,i):
  m=self.queries.member(a,i)
  if not may(m,P.OPERATIONS_DASHBOARD):raise PermissionError('operations_staff_required')
  events=self.repo.events(i);absences=self.repo.absences(i);anns=self.repo.announcements(i)
  sessions=[]
  for off in self.teaching.list_offerings(i):
   sessions.extend(self.teaching.list_sessions(off.id))
  att=[]
  for ts in sessions:
   s=self.repo.attendance_for_teaching_session(i,ts.id)
   if s:att.extend(self.repo.records(s.id))
  total=len(att);return {'institution_id':i,'teaching_sessions':len(sessions),'attendance_records':total,'present':sum(r.is_present for r in att),'late':sum(r.is_late for r in att),'justified':sum(r.is_justified for r in att),'needs_review':sum(r.review==AttendanceReview.NEEDS_REVIEW for r in att),'absence_requests_pending':sum(x.is_pending for x in absences),'announcements_active':sum(x.state in ACTIVE_ANNOUNCEMENT_STATES for x in anns),'calendar_upcoming':sum(x.is_upcoming(self.now) for x in events)}
