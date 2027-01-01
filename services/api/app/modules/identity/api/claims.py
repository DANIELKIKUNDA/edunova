"""Taking possession of an account opened by an institution. No one is signed in yet."""
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.modules.identity.api.router import grant_trial
from app.runtime import runtime
from app.shared.security.rate_limit import RateLimitExceeded

router = APIRouter()


class CodeIn(BaseModel):
    """Sent in the body: an address ends up in logs and histories."""
    code: str = Field(min_length=8, max_length=40)


class ClaimIn(CodeIn):
    login: str = Field(min_length=3, max_length=254)
    password: str = Field(max_length=256)


def guarded(request):
    """A whole class shares the address of its computer room; a code still cannot be found by trying."""
    try:
        runtime.rate_limiter.check(key=f"account-claim:{request.client.host if request.client else 'unknown'}",
                                   limit=300, window_seconds=900)
    except RateLimitExceeded as error:
        raise HTTPException(429, 'too_many_attempts') from error


def answer(action):
    try:
        return action()
    except ValueError as error:
        text = str(error)
        conflict = text in {'account_claim_closed', 'account_claim_expired', 'login_already_exists'}
        raise HTTPException(409 if conflict else 404 if text == 'account_claim_not_found' else 422, text) from error


@router.post('/claims/preview')
def preview(req: CodeIn, request: Request):
    guarded(request)
    opened_by, name = answer(lambda: runtime.account_claim_queries.preview(req.code))
    return {'opened_by': opened_by, 'display_name': name}


@router.post('/claims/accept')
def accept(req: ClaimIn, request: Request):
    guarded(request)
    account = answer(lambda: runtime.account_claim_commands.accept(req.code, req.login, req.password))
    grant_trial(account.id)
    runtime.audit.write(actor_id=account.id, action='identity.claimed', entity_type='account', entity_id=account.id)
    return {'account_id': account.id, 'login': account.email or account.phone_number}
