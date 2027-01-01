from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from enum import StrEnum
from hashlib import sha256

class ApplicationState(StrEnum):
    DRAFT='draft'; READY='ready'; SUBMITTED='submitted'; WITHDRAWN='withdrawn'
class DocumentState(StrEnum):
    PENDING='pending'; UPLOADED='uploaded'; REPLACED='replaced'; DELETED='deleted'
class ConsentKind(StrEnum):
    PRIVACY='privacy'; APPLICATION_DECLARATION='application_declaration'

MAX_UPLOAD_CHUNK_BYTES = 1024 * 1024

@dataclass(frozen=True)
class ApplicationConsent:
    id:str; application_id:str; kind:ConsentKind; policy_version:str; accepted_at:datetime; evidence_hash:str

    @classmethod
    def accept(cls, id, application_id, kind, policy_version, evidence, now):
        kind = ConsentKind(kind)
        policy_version = policy_version.strip()
        if not policy_version:
            raise ValueError('application_policy_version_required')
        return cls(id, application_id, kind, policy_version, now, sha256(evidence.encode()).hexdigest())

@dataclass(frozen=True)
class SubmissionSnapshot:
    id:str; application_id:str; row_version:int; payload_sha256:str; document_manifest_sha256:str; created_at:datetime

@dataclass(frozen=True)
class CandidateApplication:
    id:str; account_id:str; institution_id:str; campaign_id:str; state:ApplicationState
    given_names:str; family_name:str; birth_date:str|None; nationality_code:str|None; gender:str|None
    address:str|None; city:str|None; country_code:str|None; phone_number:str|None; email:str|None
    row_version:int; created_at:datetime; updated_at:datetime; submitted_at:datetime|None=None; withdrawn_at:datetime|None=None

    @classmethod
    def start(cls, id, account_id, campaign, profile, now):
        given = (profile.get('given_names') or '').strip()
        family = (profile.get('family_name') or '').strip()
        if not given or not family:
            raise ValueError('application_name_required')
        return cls(id, account_id, campaign.institution_id, campaign.id, ApplicationState.DRAFT,
                   given, family, profile.get('birth_date'), profile.get('nationality_code'),
                   profile.get('gender'), profile.get('address'), profile.get('city'),
                   profile.get('country_code'), profile.get('phone_number'), profile.get('email'),
                   1, now, now)

    @property
    def is_submitted(self):
        return self.state == ApplicationState.SUBMITTED

    def ensure_editable(self):
        if self.state != ApplicationState.DRAFT:
            raise ValueError('application_not_editable')

    def ensure_still_draft(self):
        """Submission reports its own code for a dossier that already left draft."""
        if self.state != ApplicationState.DRAFT:
            raise ValueError('application_not_draft')

    def ensure_version(self, expected_version):
        if self.row_version != expected_version:
            raise ValueError('application_concurrent_modification')

    def _moved(self, now, **changes):
        return replace(self, row_version=self.row_version + 1, updated_at=now, **changes)

    def revised(self, changes, now):
        allowed = {'given_names', 'family_name', 'birth_date', 'nationality_code', 'gender',
                   'address', 'city', 'country_code', 'phone_number', 'email'}
        revised = self._moved(now, **{k: v for k, v in changes.items() if k in allowed})
        if not revised.given_names.strip() or not revised.family_name.strip():
            raise ValueError('application_name_required')
        return revised

    def reopened(self, now):
        return self._moved(now, state=ApplicationState.DRAFT, submitted_at=None)

    def withdrawn(self, now):
        if self.state not in {ApplicationState.DRAFT, ApplicationState.SUBMITTED}:
            raise ValueError('application_not_withdrawable')
        return self._moved(now, state=ApplicationState.WITHDRAWN, withdrawn_at=now)

    def submitted(self, now):
        return self._moved(now, state=ApplicationState.SUBMITTED, submitted_at=now)

@dataclass(frozen=True)
class ApplicationDocument:
    id:str; application_id:str; requirement_code:str; original_name:str; content_type:str; size_bytes:int
    sha256:str; storage_key:str; state:DocumentState; created_at:datetime; replaced_by:str|None=None

    @property
    def is_uploaded(self):
        """Only an uploaded document is part of the file; replaced or deleted ones are not."""
        return self.state == DocumentState.UPLOADED

@dataclass(frozen=True)
class UploadSession:
    id:str; application_id:str; requirement_code:str; original_name:str; content_type:str; total_bytes:int; total_chunks:int; expected_sha256:str|None; created_at:datetime; expires_at:datetime; completed_at:datetime|None=None

    @classmethod
    def open(cls, id, application_id, requirement_code, original_name, content_type,
             total_bytes, total_chunks, expected_sha256, max_bytes, now):
        """A resumable upload announces a bounded shape and, optionally, its digest."""
        if total_bytes < 1 or total_bytes > max_bytes or total_chunks < 1 or total_chunks > 64:
            raise ValueError('application_upload_shape_invalid')
        if expected_sha256 and (len(expected_sha256) != 64
                                or any(c not in '0123456789abcdef' for c in expected_sha256.lower())):
            raise ValueError('application_upload_digest_invalid')
        return cls(id, application_id, requirement_code, original_name, content_type, total_bytes,
                   total_chunks, expected_sha256.lower() if expected_sha256 else None, now,
                   now + timedelta(hours=24))

    @staticmethod
    def ensure_same_chunk(recorded_digest, digest):
        """A chunk index is replayed only with the same content."""
        if recorded_digest != digest:
            raise ValueError('application_upload_chunk_conflict')

    def ensure_not_completed(self):
        if self.completed_at:
            raise ValueError('application_upload_completed')

    def ensure_accepts_chunk(self, index, payload, now):
        self.ensure_not_completed()
        if now >= self.expires_at:
            raise ValueError('application_upload_expired')
        if index < 0 or index >= self.total_chunks or not payload or len(payload) > MAX_UPLOAD_CHUNK_BYTES:
            raise ValueError('application_upload_chunk_invalid')

    def ensure_all_chunks_received(self, chunks):
        if len(chunks) != self.total_chunks or [x[0] for x in chunks] != list(range(self.total_chunks)):
            raise ValueError('application_upload_incomplete')

    def ensure_assembled_payload_matches(self, payload):
        if len(payload) != self.total_bytes:
            raise ValueError('application_upload_size_mismatch')
        if self.expected_sha256 and sha256(payload).hexdigest() != self.expected_sha256:
            raise ValueError('application_upload_digest_mismatch')
