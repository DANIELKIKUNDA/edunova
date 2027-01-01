from sqlalchemy import update

from app.modules.service_desk.infrastructure.sqlalchemy_repo import RequestEventRow, ServiceRequestRow


class SqlRequestFulfilment:
    def fulfil(self, transaction, *, request, expected_version, output_ref, output_sha256, event):
        result = transaction.execute(update(ServiceRequestRow).where(
            ServiceRequestRow.id == request.id, ServiceRequestRow.institution_id == request.institution_id,
            ServiceRequestRow.version == expected_version, ServiceRequestRow.state == 'approved').values(
            state='fulfilled', output_document_ref=output_ref, output_sha256=output_sha256,
            version=request.version, updated_at=request.updated_at))
        if result.rowcount != 1:
            return False
        transaction.add(RequestEventRow(**event.__dict__))
        return True
