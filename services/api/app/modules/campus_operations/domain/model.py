from __future__ import annotations
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from enum import StrEnum
from math import asin,cos,radians,sin,sqrt, isfinite
from app.modules.campus_operations.domain.policies import is_student
class AttendanceSessionState(StrEnum): DRAFT='draft'; OPEN='open'; CLOSED='closed'; CANCELLED='cancelled'
class AttendanceStatus(StrEnum): PRESENT='present'; LATE='late'; ABSENT='absent'; JUSTIFIED='justified'
class AttendanceReview(StrEnum): CLEAR='clear'; NEEDS_REVIEW='needs_review'; CONFIRMED='confirmed'; REJECTED='rejected'
class ProximityMode(StrEnum): NONE='none'; SIGNED_BEACON='signed_beacon'
class AnnouncementState(StrEnum): DRAFT='draft'; SCHEDULED='scheduled'; PUBLISHED='published'; RETRACTED='retracted'
class AbsenceRequestState(StrEnum): PENDING='pending'; APPROVED='approved'; REJECTED='rejected'; WITHDRAWN='withdrawn'
class CalendarEventKind(StrEnum): SESSION='session'; EXAM='exam'; DEADLINE='deadline'; EVENT='event'; CHANGE='change'
class CalendarEventState(StrEnum): SCHEDULED='scheduled'; CANCELLED='cancelled'; COMPLETED='completed'
# An announcement still live: it counts as active and can be retracted.
ACTIVE_ANNOUNCEMENT_STATES=frozenset({AnnouncementState.PUBLISHED,AnnouncementState.SCHEDULED})
# Attendance policy of an institution that has not configured its own.
DEFAULT_QR_TTL_SECONDS=15; DEFAULT_RADIUS_METERS=80; DEFAULT_MAX_ACCURACY_METERS=50; DEFAULT_PROXIMITY_TTL_SECONDS=10
# Attendance scan scoring: each failed proof adds risk, capped at the maximum.
RISK_DEVICE_BINDING=70; RISK_LEGACY_NETWORK_PROOF=20; RISK_PROXIMITY=80; RISK_LOCATION_MISSING=50; RISK_LOCATION_ACCURACY=25; RISK_OUTSIDE_RADIUS=70
RISK_MAXIMUM=100; RISK_REVIEW_THRESHOLD=40
LATE_AFTER=timedelta(minutes=10)
EARTH_RADIUS_METERS=6371000
def distance_meters(latitude,longitude,other_latitude,other_longitude):
 """Great-circle distance (haversine)."""
 dlat=radians(latitude-other_latitude);dlon=radians(longitude-other_longitude)
 aa=sin(dlat/2)**2+cos(radians(other_latitude))*cos(radians(latitude))*sin(dlon/2)**2
 return 2*EARTH_RADIUS_METERS*asin(sqrt(aa))
def coordinates_are_plausible(latitude,longitude):
 """NaN compares false with everything, so it would pass every distance check."""
 return all(v is None or (isfinite(v) and abs(v)<=limit) for v,limit in ((latitude,90),(longitude,180)))
@dataclass(frozen=True,slots=True)
class ScanAssessment:
 risk_score:int; evidence:tuple[str,...]
 @property
 def review(self):return AttendanceReview.NEEDS_REVIEW if self.risk_score>=RISK_REVIEW_THRESHOLD else AttendanceReview.CLEAR
@dataclass(frozen=True,slots=True)
class AttendancePolicy:
 id:str; institution_id:str; qr_ttl_seconds:int; require_device_binding:bool; require_location:bool; location_latitude:float|None; location_longitude:float|None; radius_meters:int; max_accuracy_meters:int; require_network_proof:bool; proximity_mode:ProximityMode; proximity_ttl_seconds:int; row_version:int; updated_at:datetime

 @staticmethod
 def default(institution_id,now):
  """Device binding is required, location and proximity proofs are not."""
  return AttendancePolicy('default',institution_id,DEFAULT_QR_TTL_SECONDS,True,False,None,None,DEFAULT_RADIUS_METERS,DEFAULT_MAX_ACCURACY_METERS,False,ProximityMode.NONE,DEFAULT_PROXIMITY_TTL_SECONDS,1,now)
 @staticmethod
 def configure(previous,new_id,institution_id,*,qr_ttl_seconds,require_device_binding,require_location,location_latitude,location_longitude,radius_meters,max_accuracy_meters,require_network_proof,proximity_mode,proximity_ttl_seconds,now):
  if not 5<=qr_ttl_seconds<=60 or not 5<=proximity_ttl_seconds<=30 or not 10<=radius_meters<=1000 or not 5<=max_accuracy_meters<=500 or (require_location and (location_latitude is None or location_longitude is None)) or not coordinates_are_plausible(location_latitude,location_longitude):raise ValueError('attendance_policy_invalid')
  return AttendancePolicy(previous.id if previous else new_id,institution_id,qr_ttl_seconds,require_device_binding,require_location,location_latitude,location_longitude,radius_meters,max_accuracy_meters,require_network_proof,ProximityMode(proximity_mode),proximity_ttl_seconds,(previous.row_version+1 if previous else 1),now)
 def assess_scan(self,*,device_id,bound_device,proximity_verified,latitude,longitude,accuracy_m):
  """A doubtful scan is still recorded, for a person to review. `bound_device` and
  `proximity_verified` are only asked when the policy requires that proof."""
  risk=0;ev=[]
  if self.require_device_binding:
   bound=bound_device()
   if not bound or bound!=device_id:risk+=RISK_DEVICE_BINDING;ev.append('device_binding_failed')
  if self.require_network_proof:risk+=RISK_LEGACY_NETWORK_PROOF;ev.append('legacy_network_proof_untrusted')
  if self.proximity_mode==ProximityMode.SIGNED_BEACON and not proximity_verified():risk+=RISK_PROXIMITY;ev.append('signed_proximity_failed')
  if self.require_location:
   if None in (latitude,longitude,accuracy_m,self.location_latitude,self.location_longitude):risk+=RISK_LOCATION_MISSING;ev.append('location_missing')
   elif not (coordinates_are_plausible(latitude,longitude) and isfinite(accuracy_m) and accuracy_m>=0):risk+=RISK_LOCATION_MISSING;ev.append('location_invalid')
   else:
    if accuracy_m>self.max_accuracy_meters:risk+=RISK_LOCATION_ACCURACY;ev.append('location_accuracy_low')
    dist=distance_meters(latitude,longitude,self.location_latitude,self.location_longitude)
    if dist>self.radius_meters:risk+=RISK_OUTSIDE_RADIUS;ev.append(f'outside_radius:{int(dist)}m')
  return ScanAssessment(min(RISK_MAXIMUM,risk),tuple(ev))
 def ensure_proximity_enabled(self):
  if self.proximity_mode!=ProximityMode.SIGNED_BEACON:raise ValueError('attendance_proximity_not_enabled')
@dataclass(frozen=True,slots=True)
class AttendanceSession:
 id:str; institution_id:str; teaching_session_id:str; offering_id:str; state:AttendanceSessionState; opens_at:datetime; closes_at:datetime; qr_epoch:int; row_version:int; created_by:str; created_at:datetime; updated_at:datetime

 @staticmethod
 def ensure_none_exists(existing):
  if existing:raise ValueError('attendance_session_exists')
 @staticmethod
 def plan(id,institution_id,teaching_session_id,teaching_session,*,opens_at,closes_at,created_by,now):
  """By default the roll call opens with the class and lasts at most 30 minutes."""
  AttendanceSession.ensure_teaching_session_available(teaching_session)
  opens=opens_at or teaching_session.starts_at;closes=closes_at or min(teaching_session.ends_at,opens+timedelta(minutes=30))
  if closes<=opens:raise ValueError('attendance_window_invalid')
  return AttendanceSession(id,institution_id,teaching_session_id,teaching_session.offering_id,AttendanceSessionState.DRAFT,opens,closes,0,1,created_by,now,now)
 @staticmethod
 def ensure_teaching_session_available(lesson):
  if not lesson or getattr(lesson,'state',None)=='cancelled':raise ValueError('attendance_teaching_session_cancelled')
 def _ensure_transition(self,expected_version,from_state):
  if self.row_version!=expected_version or self.state!=from_state:raise ValueError('attendance_invalid_transition')
 def open(self,expected_version,now):
  self._ensure_transition(expected_version,AttendanceSessionState.DRAFT)
  return replace(self,state=AttendanceSessionState.OPEN,qr_epoch=self.qr_epoch+1,row_version=self.row_version+1,updated_at=now)
 def close(self,expected_version,now):
  self._ensure_transition(expected_version,AttendanceSessionState.OPEN)
  return replace(self,state=AttendanceSessionState.CLOSED,row_version=self.row_version+1,updated_at=now)
 def ensure_open(self):
  if self.state!=AttendanceSessionState.OPEN:raise ValueError('attendance_not_open')
 def ensure_code_window(self,now):
  self.ensure_open()
  if not self.opens_at<=now<=self.closes_at:raise ValueError('attendance_code_outside_window')
 def arrival_status(self,now):
  """Late from ten minutes after the roll call opened."""
  return AttendanceStatus.LATE if now>self.opens_at+LATE_AFTER else AttendanceStatus.PRESENT
 def accepts_qr(self,epoch,clock):
  """A code is honoured only while the session is open, for its current epoch and window."""
  return self.state==AttendanceSessionState.OPEN and epoch==self.qr_epoch and self.opens_at<=clock()<=self.closes_at
@dataclass(frozen=True,slots=True)
class AttendanceRecord:
 id:str; institution_id:str; attendance_session_id:str; student_account_id:str; status:AttendanceStatus; recorded_at:datetime; method:str; device_id:str|None; risk_score:int; review:AttendanceReview; evidence:str; row_version:int; updated_at:datetime

 @staticmethod
 def ensure_device_bindable(member_role,device_id):
  if not is_student(member_role) or len(device_id.strip())<8:raise ValueError('attendance_device_invalid')
 @staticmethod
 def ensure_not_recorded(existing):
  if existing:raise ValueError('attendance_already_recorded')
 @staticmethod
 def ensure_reviewable(record,expected_version,reason):
  if not record or record.row_version!=expected_version or not reason.strip():raise ValueError('attendance_review_invalid')
 @property
 def is_present(self):return self.status==AttendanceStatus.PRESENT
 @property
 def is_late(self):return self.status==AttendanceStatus.LATE
 @property
 def is_justified(self):return self.status==AttendanceStatus.JUSTIFIED
 def reviewed(self,status,decision,reason,now):
  return replace(self,status=AttendanceStatus(status),review=AttendanceReview(decision),evidence=(self.evidence+';review:'+reason.strip()).strip(';'),row_version=self.row_version+1,updated_at=now)
 def justified_by_absence(self,absence_request_id,now):
  return replace(self,status=AttendanceStatus.JUSTIFIED,review=AttendanceReview.CONFIRMED,evidence=(self.evidence+';absence_approved:'+absence_request_id).strip(';'),row_version=self.row_version+1,updated_at=now)
@dataclass(frozen=True,slots=True)
class Announcement:
 id:str; institution_id:str; offering_id:str|None; title:str; body:str; audience:str; state:AnnouncementState; publish_at:datetime; published_at:datetime|None; created_by:str; row_version:int; created_at:datetime; updated_at:datetime

 @staticmethod
 def compose(id,institution_id,offering_id,*,title,body,audience,publish_at,created_by,clock):
  if audience not in {'institution','students','teachers','offering'} or audience=='offering' and not offering_id or not title.strip() or not body.strip():raise ValueError('announcement_invalid')
  now=clock();due=publish_at or now;state=AnnouncementState.PUBLISHED if due<=now else AnnouncementState.SCHEDULED
  return Announcement(id,institution_id,offering_id,title.strip(),body.strip(),audience,state,due,now if state==AnnouncementState.PUBLISHED else None,created_by,1,now,now)
 @staticmethod
 def ensure_retractable(announcement,expected_version,reason):
  if not announcement or announcement.row_version!=expected_version or announcement.state not in ACTIVE_ANNOUNCEMENT_STATES or not reason.strip():raise ValueError('announcement_retract_invalid')
 @property
 def is_published(self):
  return self.state==AnnouncementState.PUBLISHED
 def retract(self,now):
  return replace(self,state=AnnouncementState.RETRACTED,row_version=self.row_version+1,updated_at=now)
 def is_due(self,now):
  return self.state==AnnouncementState.SCHEDULED and self.publish_at<=now
 def publish(self,now):
  return replace(self,state=AnnouncementState.PUBLISHED,published_at=now,row_version=self.row_version+1,updated_at=now)
@dataclass(frozen=True,slots=True)
class AbsenceRequest:
 id:str; institution_id:str; attendance_session_id:str; student_account_id:str; reason:str; evidence_uri:str|None; state:AbsenceRequestState; decision_reason:str|None; decided_by:str|None; row_version:int; created_at:datetime; updated_at:datetime

 @staticmethod
 def ensure_submittable(member_role,reason):
  if not is_student(member_role) or not reason.strip():raise ValueError('absence_request_invalid')
 @staticmethod
 def ensure_none_exists(existing):
  if existing:raise ValueError('absence_request_exists')
 @staticmethod
 def ensure_decidable(request,expected_version,decision,reason):
  if not request or request.row_version!=expected_version or request.state!=AbsenceRequestState.PENDING or decision not in {'approved','rejected'} or not reason.strip():raise ValueError('absence_decision_invalid')
 @property
 def is_pending(self):return self.state==AbsenceRequestState.PENDING
 @property
 def is_approved(self):return self.state==AbsenceRequestState.APPROVED
 def decide(self,decision,reason,decided_by,now):
  return replace(self,state=AbsenceRequestState(decision),decision_reason=reason.strip(),decided_by=decided_by,row_version=self.row_version+1,updated_at=now)
@dataclass(frozen=True,slots=True)
class CalendarEvent:
 id:str; institution_id:str; offering_id:str|None; cohort_id:str|None; kind:CalendarEventKind; title:str; details:str; starts_at:datetime; ends_at:datetime; location:str|None; state:CalendarEventState; source_ref:str|None; row_version:int; created_by:str; created_at:datetime; updated_at:datetime

 @staticmethod
 def schedule(id,institution_id,offering_id,cohort_id,*,kind,title,details,starts_at,ends_at,location,source_ref,created_by,clock):
  if ends_at<=starts_at or not title.strip():raise ValueError('calendar_event_invalid')
  now=clock()
  return CalendarEvent(id,institution_id,offering_id,cohort_id,CalendarEventKind(kind),title.strip(),details.strip(),starts_at,ends_at,location,CalendarEventState.SCHEDULED,source_ref,1,created_by,now,now)
 @staticmethod
 def ensure_transition_allowed(event,expected_version,state,reason):
  if not event or event.row_version!=expected_version or state not in {'cancelled','completed'} or not reason.strip():raise ValueError('calendar_transition_invalid')
 def is_upcoming(self,clock):
  """Still scheduled and not over; the clock is only read for a scheduled event."""
  return self.state==CalendarEventState.SCHEDULED and self.ends_at>=clock()
 def moved_to(self,state,now):
  return replace(self,state=CalendarEventState(state),row_version=self.row_version+1,updated_at=now)
