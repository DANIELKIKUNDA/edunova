from dataclasses import dataclass, replace
from datetime import date, datetime
from enum import StrEnum

class PlacementState(StrEnum):
    PROPOSED='proposed'
    APPROVED='approved'
    ACTIVE='active'
    COMPLETED='completed'
    CANCELLED='cancelled'

TRANSITIONS={PlacementState.PROPOSED:{PlacementState.APPROVED,PlacementState.CANCELLED},PlacementState.APPROVED:{PlacementState.ACTIVE,PlacementState.CANCELLED},PlacementState.ACTIVE:{PlacementState.COMPLETED,PlacementState.CANCELLED}}

@dataclass(frozen=True)
class Placement:
    id:str
    institution_id:str
    student_id:str
    academic_registration_id:str
    host_name:str
    supervisor_account_id:str
    start_date:str
    end_date:str
    state:PlacementState
    version:int
    created_at:datetime
    updated_at:datetime

    @staticmethod
    def ensure_student_eligible(student,institution_id):
        if not student or student.institution_id!=institution_id or student.state!='active':
            raise ValueError('placement_student_scope_mismatch')

    @staticmethod
    def ensure_active_registration(registrations,registration_id,institution_id):
        if not any(r.id==registration_id and r.institution_id==institution_id and r.state=='enrolled' for r in registrations):
            raise ValueError('placement_active_registration_required')

    @staticmethod
    def propose(id,institution_id,student_id,academic_registration_id,*,host_name,supervisor,supervisor_account_id,start_date,end_date,now):
        """A staff supervisor, a named host and a coherent ISO date range."""
        if not supervisor or supervisor.role=='student':
            raise ValueError('placement_supervisor_invalid')
        if not host_name.strip() or len(host_name)>200:
            raise ValueError('placement_host_invalid')
        try:
            start=date.fromisoformat(start_date);end=date.fromisoformat(end_date)
        except ValueError:
            raise ValueError('placement_dates_invalid')
        if start>end:
            raise ValueError('placement_dates_invalid')
        return Placement(id,institution_id,student_id,academic_registration_id,host_name.strip(),supervisor_account_id,start_date,end_date,PlacementState.PROPOSED,1,now,now)

    def transition(self,state,expected_version,reason,now):
        if not reason.strip():
            raise ValueError('placement_reason_required')
        if self.version!=expected_version:
            raise ValueError('placement_concurrent_modification')
        target=PlacementState(state)
        if target not in TRANSITIONS.get(self.state,set()):
            raise ValueError('placement_invalid_transition')
        return replace(self,state=target,version=self.version+1,updated_at=now)

    def log_activity(self,id,activity_date,description,now):
        """A learner reports only during an active placement, inside its dates."""
        if self.state!=PlacementState.ACTIVE:
            raise ValueError('placement_not_active')
        try:
            day=date.fromisoformat(activity_date)
        except ValueError:
            raise ValueError('placement_log_date_invalid')
        if not date.fromisoformat(self.start_date)<=day<=date.fromisoformat(self.end_date):
            raise ValueError('placement_log_outside_dates')
        if not description.strip() or len(description)>3000:
            raise ValueError('placement_log_invalid')
        return PlacementLog(id,self.id,self.student_id,activity_date,description.strip(),now)

@dataclass(frozen=True)
class PlacementLog:
    id:str
    placement_id:str
    student_id:str
    activity_date:str
    description:str
    created_at:datetime
