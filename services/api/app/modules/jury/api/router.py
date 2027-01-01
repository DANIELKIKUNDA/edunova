from dataclasses import asdict,is_dataclass
from datetime import datetime
from fastapi import APIRouter,Depends,HTTPException,Response
from pydantic import BaseModel,Field
from app.runtime import runtime
from app.modules.identity.api.router import current_auth
from app.modules.identity.application.auth_context import AuthContext
router=APIRouter()
def call(fn):
    try:return fn()
    except PermissionError as e:raise HTTPException(403,str(e))
    except ValueError as e:raise HTTPException(400,str(e))
def data(x):
    return {k:(v.value if hasattr(v,'value') else v.isoformat() if isinstance(v,datetime) else asdict(v) if is_dataclass(v) else v) for k,v in x.__dict__.items()}
class RulesIn(BaseModel):
    pass_mark:float=10;compensate_in_unit:bool=True;compensate_in_semester:bool=True;eliminatory_mark:float|None=None;honours:str='none';semesters:list[int]=Field(default_factory=list,max_length=100);debt_credits:float=0
class CreateIn(BaseModel):
    cohort_id:str;academic_year_id:str;curriculum_id:str;name:str;min_credits:float;quorum:int=1;rules:RulesIn|None=None
class EvaluateIn(BaseModel):
    student_id:str;reason:str
class ReasonIn(BaseModel):
    reason:str
class TransitionIn(BaseModel):
    expected_version:int
class LockIn(TransitionIn):
    deferral_reason:str|None=Field(default=None,max_length=1000)
class MemberIn(BaseModel):
    account_id:str;role:str='member';voting:bool=True
class VoteIn(BaseModel):
    student_id:str;choice:str;rationale:str
@router.post('/institutions/{iid}/sessions')
def create(iid:str,q:CreateIn,auth:AuthContext=Depends(current_auth)):
    return data(call(lambda:runtime.jury_commands.create(auth.account_id,iid,**q.model_dump())))
@router.get('/institutions/{iid}/sessions/{sid}')
def get(iid:str,sid:str,auth:AuthContext=Depends(current_auth)):
    return data(call(lambda:runtime.jury_queries.get(auth.account_id,iid,sid)))
@router.post('/institutions/{iid}/sessions/{sid}/evaluate')
def evaluate(iid:str,sid:str,q:EvaluateIn,auth:AuthContext=Depends(current_auth)):
    return data(call(lambda:runtime.jury_commands.evaluate(auth.account_id,iid,sid,q.student_id,q.reason)))
@router.post('/institutions/{iid}/sessions/{sid}/lock')
def lock(iid:str,sid:str,q:LockIn,auth:AuthContext=Depends(current_auth)):
    return data(call(lambda:runtime.jury_commands.lock(auth.account_id,iid,sid,q.expected_version,q.deferral_reason)))
@router.post('/institutions/{iid}/sessions/{sid}/publish')
def publish(iid:str,sid:str,q:TransitionIn,auth:AuthContext=Depends(current_auth)):
    return data(call(lambda:runtime.jury_commands.publish(auth.account_id,iid,sid,q.expected_version)))
@router.get('/institutions/{iid}/sessions/{sid}/outcomes')
def outcomes(iid:str,sid:str,auth:AuthContext=Depends(current_auth)):
    return [data(x) for x in call(lambda:runtime.jury_queries.outcomes(auth.account_id,iid,sid))]

@router.post('/institutions/{iid}/sessions/{sid}/members')
def add_member(iid:str,sid:str,q:MemberIn,auth:AuthContext=Depends(current_auth)):
    return data(call(lambda:runtime.jury_commands.add_member(auth.account_id,iid,sid,q.account_id,q.role,q.voting)))
@router.post('/institutions/{iid}/sessions/{sid}/votes')
def vote(iid:str,sid:str,q:VoteIn,auth:AuthContext=Depends(current_auth)):
    return data(call(lambda:runtime.jury_commands.vote(auth.account_id,iid,sid,q.student_id,q.choice,q.rationale)))
@router.post('/institutions/{iid}/sessions/{sid}/minutes')
def minutes(iid:str,sid:str,auth:AuthContext=Depends(current_auth)):
    return data(call(lambda:runtime.jury_commands.generate_minutes(auth.account_id,iid,sid)))

@router.get('/institutions/{iid}/sessions')
def sessions(iid:str,auth:AuthContext=Depends(current_auth)):
    return [{**data(x['session']),'cohort_name':x['cohort_name'],'year_name':x['year_name']} for x in call(lambda:runtime.jury_queries.listing(auth.account_id,iid))]
@router.get('/institutions/{iid}/options')
def options(iid:str,auth:AuthContext=Depends(current_auth)):
    return call(lambda:runtime.jury_queries.options(auth.account_id,iid))
@router.get('/institutions/{iid}/sessions/{sid}/board')
def board(iid:str,sid:str,auth:AuthContext=Depends(current_auth)):
    d=call(lambda:runtime.jury_queries.board(auth.account_id,iid,sid))
    return {'session':data(d['session']),'students':[{**s,'outcome':data(s['outcome']) if s['outcome'] else None,'votes':[data(v) for v in s['votes']]} for s in d['students']],
       'members':[{**m,'member':data(m['member'])} for m in d['members']],'eligible_members':d['eligible_members'],'waiting':d['waiting'],'resits_ready':d['resits_ready'],'minutes':data(d['minutes']) if d['minutes'] else None}
@router.get('/institutions/{iid}/my-decisions')
def my_decisions(iid:str,auth:AuthContext=Depends(current_auth)):
    return [{'session':data(x['session']),'outcome':data(x['outcome'])} for x in call(lambda:runtime.jury_queries.student_decisions(auth.account_id,iid))]

@router.post('/institutions/{iid}/sessions/{sid}/evaluate-all')
def evaluate_all(iid:str,sid:str,q:ReasonIn,auth:AuthContext=Depends(current_auth)):
    return call(lambda:runtime.jury_commands.evaluate_all(auth.account_id,iid,sid,q.reason))
@router.post('/institutions/{iid}/sessions/{sid}/adopt-all')
def adopt_all(iid:str,sid:str,q:ReasonIn,auth:AuthContext=Depends(current_auth)):
    return call(lambda:runtime.jury_commands.adopt_all(auth.account_id,iid,sid,q.reason))
@router.get('/institutions/{iid}/sessions/{sid}/grid')
def grid(iid:str,sid:str,auth:AuthContext=Depends(current_auth)):
    d=call(lambda:runtime.jury_queries.grid(auth.account_id,iid,sid))
    return {**d,'session':data(d['session']),'students':[{**s,'transcript':asdict(s['transcript'])} for s in d['students']]}
@router.get('/institutions/{iid}/sessions/{sid}/documents/{kind}.pdf')
def document(iid:str,sid:str,kind:str,auth:AuthContext=Depends(current_auth)):
    content=call(lambda:runtime.jury_queries.document(auth.account_id,iid,sid,kind))
    return Response(content,media_type='application/pdf',headers={'Content-Disposition':f'attachment; filename="{kind}.pdf"','Cache-Control':'no-store'})
