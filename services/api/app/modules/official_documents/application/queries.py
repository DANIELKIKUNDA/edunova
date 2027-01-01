"""Read side of official documents: never writes."""
import hashlib
from app.modules.official_documents.domain.policies import could_be_verification_token, ensure_diplomas_found, ensure_document_governance, ensure_document_staff
from app.modules.official_documents.application.ports import BindPages, CampusAccess
from app.modules.access_control.application.contracts import Permission
from app.modules.access_control.application.ports import AccessRights


class OfficialDocumentQueries:
 def __init__(self,repo,service_desk,campus:CampusAccess,students,now,rights:AccessRights,bind:BindPages=None,audit=None,academic_delivery_repo=None):self.rights=rights;self.bind=bind;self.repo=repo;self.desk=service_desk;self.campus=campus;self.students=students;self.now=now;self.audit=audit;self.academic_delivery_repo=academic_delivery_repo
 def _staff(self,a,i,permission=Permission.DOCUMENTS_VIEW):ensure_document_staff(self.rights.rights_of(i,a).allows(permission))
 def _governance(self,a,i,permission):ensure_document_governance(self.rights.rights_of(i,a).allows(permission))
 def get(self,a,i,d):
  doc=self.repo.get(i,d)
  if not doc:raise ValueError('official_document_not_found')
  st=self.students.get(doc.student_id)
  if not st or (a!=st.account_id and not self._authorized_staff(a,i)):raise PermissionError('official_document_access_denied')
  return doc
 def diplomas_to_print(self,a,i,award_ids):
  """One file for the printer, in the order asked."""
  self._staff(a,i);found=self.repo.standing_diplomas(i,award_ids)
  return self.bind(tuple(self.repo.get(i,found[x]).pdf_bytes for x in ensure_diplomas_found([x for x in award_ids if x in found])))
 def _authorized_staff(self,a,i):
  try:self._staff(a,i);return True
  except PermissionError:return False
 def history(self,a,i,d):
  self._staff(a,i)
  if not self.repo.get(i,d):raise ValueError('official_document_not_found')
  return self.repo.events(i,d)
 def verify(self,token):
  if not could_be_verification_token(token):return {'valid':False,'status':'unknown'}
  doc=self.repo.by_token_hash(hashlib.sha256(token.encode()).hexdigest())
  if not doc:return {'valid':False,'status':'unknown'}
  return {'valid':doc.is_issued,'status':doc.state.value,'serial_number':doc.serial_number,'document_type':doc.kind,'sha256':doc.sha256_hex,'issued_at':doc.issued_at.isoformat(),'replaces_document_id':doc.replaces_document_id,'issuer_name':doc.issuer_name,'issuer_legal_name':doc.issuer_legal_name,'issuer_country_code':doc.issuer_country_code,'template_version':doc.template_version}
