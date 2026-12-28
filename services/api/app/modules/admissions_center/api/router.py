from fastapi import APIRouter,Depends,HTTPException
from pydantic import BaseModel
from fastapi.responses import Response
from app.modules.identity.api.router import current_auth
from app.modules.identity.application.auth_context import AuthContext
from app.runtime import runtime
router=APIRouter()
def w(f):
 try:return f()
 except PermissionError as e:raise HTTPException(403,str(e)) from e
 except ValueError as e:raise HTTPException(422,str(e)) from e
def out(x):return {**x.__dict__,'state':x.state.value,'created_at':x.created_at.isoformat(),'updated_at':x.updated_at.isoformat(),'decided_at':x.decided_at.isoformat() if x.decided_at else None}
class AssignIn(BaseModel):assignee:str;expected_version:int
class DocIn(BaseModel):state:str;note:str|None=None
class ActionIn(BaseModel):expected_version:int;reason:str|None=None
class DecisionIn(BaseModel):expected_version:int;decision:str;reason:str|None=None
@router.post('/institutions/{iid}/applications/{aid}/intake')
def intake(iid:str,aid:str,auth:AuthContext=Depends(current_auth)):return out(w(lambda:runtime.admission_center_commands.intake(auth.account_id,iid,aid)))
@router.get('/institutions/{iid}/reviews')
def listing(iid:str,state:str|None=None,auth:AuthContext=Depends(current_auth)):return [out(x) for x in w(lambda:runtime.admission_center_queries.list(auth.account_id,iid,state))]
@router.post('/institutions/{iid}/reviews/{rid}/assign')
def assign(iid:str,rid:str,req:AssignIn,auth:AuthContext=Depends(current_auth)):return out(w(lambda:runtime.admission_center_commands.assign(auth.account_id,iid,rid,req.assignee,req.expected_version)))
@router.put('/institutions/{iid}/reviews/{rid}/documents/{did}')
def doc(iid:str,rid:str,did:str,req:DocIn,auth:AuthContext=Depends(current_auth)):r=w(lambda:runtime.admission_center_commands.review_document(auth.account_id,iid,rid,did,req.state,req.note));return {**r.__dict__,'state':r.state.value,'reviewed_at':r.reviewed_at.isoformat()}
@router.post('/institutions/{iid}/reviews/{rid}/complete')
def complete(iid:str,rid:str,req:ActionIn,auth:AuthContext=Depends(current_auth)):return out(w(lambda:runtime.admission_center_commands.mark_complete(auth.account_id,iid,rid,req.expected_version)))
@router.post('/institutions/{iid}/reviews/{rid}/request-correction')
def correction(iid:str,rid:str,req:ActionIn,auth:AuthContext=Depends(current_auth)):return out(w(lambda:runtime.admission_center_commands.request_correction(auth.account_id,iid,rid,req.expected_version,req.reason or '')))
@router.post('/institutions/{iid}/reviews/{rid}/decision')
def decision(iid:str,rid:str,req:DecisionIn,auth:AuthContext=Depends(current_auth)):return out(w(lambda:runtime.admission_center_commands.decide(auth.account_id,iid,rid,req.expected_version,req.decision,req.reason)))
class CommitteeIn(BaseModel):
 campaign_id:str;name:str;chair_account_id:str;members:list[str]=[];quorum:int=1
class VoteIn(BaseModel):recommendation:str;note:str|None=None
@router.get('/institutions/{iid}/dashboard')
def dashboard(iid:str,auth:AuthContext=Depends(current_auth)):return w(lambda:runtime.admission_center_queries.dashboard(auth.account_id,iid))
@router.post('/institutions/{iid}/committees')
def committee(iid:str,req:CommitteeIn,auth:AuthContext=Depends(current_auth)):return w(lambda:runtime.admission_center_commands.create_committee(auth.account_id,iid,req.campaign_id,req.name,req.chair_account_id,req.members,req.quorum)).__dict__
@router.post('/institutions/{iid}/committees/{cid}/reviews/{rid}/vote')
def vote(iid:str,cid:str,rid:str,req:VoteIn,auth:AuthContext=Depends(current_auth)):return w(lambda:runtime.admission_center_commands.vote(auth.account_id,iid,cid,rid,req.recommendation,req.note)).__dict__
@router.get('/institutions/{iid}/committees/{cid}/reviews/{rid}/tally')
def tally(iid:str,cid:str,rid:str,auth:AuthContext=Depends(current_auth)):return w(lambda:runtime.admission_center_queries.committee_tally(auth.account_id,iid,cid,rid))
@router.get('/institutions/{iid}/reviews/{rid}/timeline')
def timeline(iid:str,rid:str,auth:AuthContext=Depends(current_auth)):return [x.__dict__ for x in w(lambda:runtime.admission_center_queries.timeline(auth.account_id,iid,rid))]

def application_summary(x):
 return None if x is None else {'id':x.id,'given_names':x.given_names,'family_name':x.family_name,'state':x.state.value,'submitted_at':x.submitted_at}
def campaign_summary(x):
 return None if x is None else {'id':x.id,'title':x.title,'program_unit_id':x.program_unit_id,'academic_year_id':x.academic_year_id,'curriculum_id':x.curriculum_id}
@router.get('/institutions/{iid}/applications')
def queue(iid:str,auth:AuthContext=Depends(current_auth)):
 return [{'application':application_summary(x['application']),'campaign':campaign_summary(x['campaign']),'review':out(x['review']) if x['review'] else None} for x in w(lambda:runtime.admission_center_queries.queue(auth.account_id,iid))]
@router.get('/institutions/{iid}/reviews/{rid}')
def detail(iid:str,rid:str,auth:AuthContext=Depends(current_auth)):
 d=w(lambda:runtime.admission_center_queries.detail(auth.account_id,iid,rid))
 a=d['application']
 return {'review':out(d['review']),'campaign':campaign_summary(d['campaign']),
         'application':{**application_summary(a),'birth_date':a.birth_date,'nationality_code':a.nationality_code,'email':a.email,'phone_number':a.phone_number,'city':a.city} if a else None,
         'documents':[{'id':x.id,'requirement_code':x.requirement_code,'original_name':x.original_name,'content_type':x.content_type,'size_bytes':x.size_bytes} for x in d['documents']],
         'document_reviews':[{'document_id':x.document_id,'state':x.state.value,'note':x.note,'reviewed_at':x.reviewed_at} for x in d['document_reviews']]}
@router.get('/institutions/{iid}/reviews/{rid}/documents/{did}/content')
def document_content(iid:str,rid:str,did:str,auth:AuthContext=Depends(current_auth)):
 doc,content=w(lambda:runtime.admission_center_queries.document_content(auth.account_id,iid,rid,did))
 return Response(content,media_type=doc.content_type,headers={'Content-Disposition':'attachment','Cache-Control':'no-store'})

@router.get('/institutions/{iid}/campaigns/{cid}/eligible-members')
def eligible(iid:str,cid:str,committee:bool=False,auth:AuthContext=Depends(current_auth)):
 return w(lambda:runtime.admission_center_queries.eligible_members(auth.account_id,iid,cid,committee))
@router.get('/institutions/{iid}/committees')
def committees(iid:str,auth:AuthContext=Depends(current_auth)):
 return w(lambda:runtime.admission_center_queries.committee_work(auth.account_id,iid))
