import hmac
import os

from fastapi import APIRouter, Header, HTTPException, Response
from fastapi.responses import PlainTextResponse
from app.modules.operations.application.metrics import metrics
from app.runtime import runtime
router=APIRouter()
@router.get('/live')
def live(): return runtime.operations.liveness()
@router.get('/ready')
def ready(response:Response):
    ok,payload=runtime.operations.readiness()
    if not ok: response.status_code=503
    return payload

@router.get('/metrics',response_class=PlainTextResponse)
def operational_metrics(authorization: str | None = Header(default=None)):
    """Only the monitoring system, which holds METRICS_TOKEN. Without a token set, the route is closed."""
    token = os.getenv('METRICS_TOKEN', '')
    if not token:
        raise HTTPException(status_code=404, detail='Not Found')
    if not hmac.compare_digest((authorization or '').encode(), f'Bearer {token}'.encode()):
        raise HTTPException(status_code=401, detail='metrics_token_required')
    return metrics.render_prometheus()
