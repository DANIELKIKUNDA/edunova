"""Write side of official documents: each command is one transaction."""
import hashlib,secrets
from dataclasses import replace
from io import BytesIO
from uuid import uuid4
from reportlab.pdfgen.canvas import Canvas
from reportlab.graphics.barcode import qr
from reportlab.graphics.shapes import Drawing
from reportlab.graphics import renderPDF
from app.modules.official_documents.domain.model import OfficialDocument,DocumentState,OfficialDocumentEvent,OfficialDocumentTemplate
from app.modules.official_documents.domain.policies import (
    document_title, ensure_completed_registration, ensure_not_already_issued, ensure_published_template,
    ensure_replaceable, ensure_replacement_source_named, ensure_request_issuable, ensure_student_of_institution, held_process,
    latest_published_pass, revocation_reason, transcript_courses, transcript_lines,
)
from app.modules.service_desk.application.contracts import RequestState, RequestKind
from app.modules.official_documents.application.ports import CampusAccess
from app.modules.official_documents.application.queries import OfficialDocumentQueries
from app.modules.access_control.application.contracts import Permission
from app.modules.student_holds.application.contracts import Process
from app.modules.student_holds.application.ports import StudentHolds
from app.shared.application.ports.unit_of_work import transactional


class OfficialDocumentCommands:
 def __init__(self, queries: OfficialDocumentQueries, unit_of_work, repo, service_desk, campus: CampusAccess, students, now, holds: StudentHolds, jury=None, audit=None, academic_delivery_repo=None):
  self.queries = queries
  self.unit_of_work = unit_of_work
  self.holds = holds
  self.repo=repo;self.desk=service_desk;self.campus=campus;self.students=students;self.now=now;self.jury=jury;self.audit=audit;self.academic_delivery_repo=academic_delivery_repo
 def _audit(self,a,action,target,metadata=None):
  if self.audit:self.audit.record(actor_id=a,action=action,target_type='official_document',target_id=target,metadata=metadata or {})
 def _diploma_evidence(self,i,st):
  if not self.jury:raise ValueError('official_document_jury_unavailable')
  session,outcome=latest_published_pass(self.jury.published_passes(i,st.id))
  ensure_completed_registration(self.students.registrations(st.id),i,session)
  return session,outcome
 def _transcript_lines(self,st):
  if not self.academic_delivery_repo:raise ValueError('official_document_transcript_provenance_unavailable')
  courses=transcript_courses(self.students.registrations(st.id),self.students.course_registrations(st.id))
  return transcript_lines(courses,self.academic_delivery_repo.published_results(st.institution_id,st.id))
 def _issuer_snapshot(self,i):
  inst=self.campus.institution_profile(i)
  if not inst:raise ValueError('official_document_institution_not_found')
  return inst.name,inst.legal_name or inst.name,inst.country_code
 def _render(self,i,st,kind,title,serial,token,extra,issuer_name=None,issuer_legal_name=None,issuer_country_code=None,template_version='official-v1'):
  out=BytesIO();c=Canvas(out,pagesize=(595,842));c.setTitle(title);c.setFont('Helvetica-Bold',16);c.drawString(55,790,'DOCUMENT INSTITUTIONNEL - EDUNOVA');c.setFont('Helvetica',10)
  base=[f'Universite: {issuer_name or i}',f'Denomination legale: {issuer_legal_name or issuer_name or i}',f'Pays: {issuer_country_code or ""}',f'Modele: {template_version}',f'Type: {kind}',f'Numero: {serial}',f'Matricule: {st.matricule}',f'Etudiant: {getattr(st,"given_names","")} {getattr(st,"family_name","")}'.strip(),f'Titre: {title}',f'Date: {self.now().date().isoformat()}']
  y=755
  for line in base:
   c.drawString(55,y,line[:105]);y-=20
  y-=8
  for line in extra:
   if y<100:c.showPage();c.setFont('Helvetica',9);y=790
   c.drawString(55,y,line[:115]);y-=17
  verify=f'/v1/official-documents/verify/{token}'
  c.setFont('Helvetica',8);c.drawString(55,62,'Verification: '+verify[:90])
  widget=qr.QrCodeWidget(verify);bounds=widget.getBounds();w=bounds[2]-bounds[0];h=bounds[3]-bounds[1];d=Drawing(58,58,transform=[58/w,0,0,58/h,0,0]);d.add(widget);renderPDF.draw(d,c,475,45)
  c.showPage();c.save();return out.getvalue()
 @transactional
 def issue(self,a,i,request_id,title,replaces_document_id=None):
  self.queries._staff(a,i,Permission.DOCUMENTS_ISSUE);req=self.desk.get(a,i,request_id)
  ensure_request_issuable(req)
  title=document_title(title)
  st=self.students.get(req.student_id)
  ensure_student_of_institution(st,i)
  if held:=held_process(req.kind.value):self.holds.ensure_clear(i,st.id,Process(held))
  ensure_not_already_issued(self.repo.by_request(i,request_id))
  source_hash=None;source_jury=None;extra=[];replacement_original=None
  if req.kind==RequestKind.DIPLOMA:
   session,outcome=self._diploma_evidence(i,st);source_hash=outcome.evidence_hash;source_jury=outcome.id
   extra=[f'Decision jury: {outcome.decision.value}',f'Credits acquis: {outcome.credits_earned:g}/{outcome.credits_required:g}',f'Annee academique: {session.academic_year_id}',f'Curriculum: {session.curriculum_id}',f'Preuve academique: {outcome.evidence_hash}']
  elif req.kind==RequestKind.TRANSCRIPT:
   extra,source_hash=self._transcript_lines(st)
  elif req.kind in {RequestKind.DUPLICATE,RequestKind.ADMIN_CORRECTION}:
   ensure_replacement_source_named(replaces_document_id)
   original=self.repo.get(i,replaces_document_id)
   ensure_replaceable(original,st,req.kind)
   source_hash=original.sha256_hex;replacement_original=original if req.kind==RequestKind.ADMIN_CORRECTION else None;extra=[f'Origine: {original.serial_number}',f'Empreinte original: {original.sha256_hex}']
  doc_id=uuid4().hex;token=secrets.token_urlsafe(32);serial=f'EDN-{i[:8].upper()}-{doc_id[:16].upper()}'
  issuer_name,issuer_legal_name,issuer_country_code=self._issuer_snapshot(i)
  effective_kind=replacement_original.kind if replacement_original else req.kind.value
  template=self.repo.active_template(i,effective_kind)
  ensure_published_template(template)
  template_version=template.version
  pdf=self._render(i,st,req.kind.value,title,serial,token,extra,issuer_name,issuer_legal_name,issuer_country_code,template_version);digest=hashlib.sha256(pdf).hexdigest()
  doc=OfficialDocument(doc_id,i,req.student_id,request_id,serial,effective_kind,title,digest,pdf,hashlib.sha256(token.encode()).hexdigest(),DocumentState.ISSUED,a,self.now(),None,None,None,source_hash,source_jury,replaces_document_id,issuer_name,issuer_legal_name,issuer_country_code,template_version)
  from app.modules.service_desk.application.contracts import RequestEvent
  fulfilled=replace(req,state=RequestState.FULFILLED,output_document_ref=doc_id,output_sha256=digest,version=req.version+1,updated_at=self.now());event=RequestEvent(uuid4().hex,req.id,a,'fulfilled',None,self.now())
  doc_event=OfficialDocumentEvent(uuid4().hex,i,doc.id,a,'issued',None,self.now())
  if replacement_original:
   self.repo.replace_with_fulfillment(doc,fulfilled,req.version,event,doc_event,replacement_original.id,a,'Remplace par document corrige '+doc.serial_number,self.now())
  else:self.repo.issue_with_fulfillment(doc,fulfilled,req.version,event,doc_event)
  self._audit(a,'official_document.issued',doc.id,{'kind':doc.kind,'serial':doc.serial_number,'source_evidence_hash':source_hash});return doc,token
 @transactional
 def create_template(self,a,i,kind,version,name):
  self.queries._governance(a,i,Permission.DOCUMENTS_TEMPLATES_CREATE);kind=kind.strip();version=version.strip();name=name.strip()
  t=OfficialDocumentTemplate.draft(uuid4().hex,i,kind,version,name,a,self.now());self.repo.create_template(t);return t
 @transactional
 def publish_template(self,a,i,tid):
  self.queries._governance(a,i,Permission.DOCUMENTS_TEMPLATES_PUBLISH);self.repo.publish_template(i,tid,a,self.now());self._audit(a,'official_document.template_published',tid)
 @transactional
 def revoke(self,a,i,d,reason):
  self.queries._governance(a,i,Permission.DOCUMENTS_REVOKE)
  reason=revocation_reason(reason)
  doc=self.repo.get(i,d)
  if not doc:raise ValueError('official_document_not_found')
  event=OfficialDocumentEvent(uuid4().hex,i,d,a,'revoked',reason,self.now())
  self.repo.revoke(i,d,a,reason,self.now(),event);self._audit(a,'official_document.revoked',d,{'reason':reason.strip()})
