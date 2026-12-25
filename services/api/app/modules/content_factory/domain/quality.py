"""What makes generated study material acceptable for human review."""
from __future__ import annotations

import re

from .model import GateSeverity

# Words this short carry no meaning when two assets are compared.
SIGNIFICANT_WORD_MIN_LENGTH=4
NEAR_DUPLICATE_SIMILARITY=.92
# Score out of 100 given to a run, lowered by each failed gate.
FULL_QUALITY_SCORE=100
BLOCKING_GATE_PENALTY=25
WARNING_GATE_PENALTY=8

def normalized_text(s:str)->str:
    return re.sub(r'\s+',' ',re.sub(r'[^\wÀ-ÿ]+',' ',s.lower())).strip()

def _tokens(s:str)->set[str]:
    return {x for x in normalized_text(s).split() if len(x)>=SIGNIFICANT_WORD_MIN_LENGTH}

def semantic_similarity(a:str,b:str)->float:
    x,y=_tokens(a),_tokens(b)
    return len(x&y)/len(x|y) if x and y else 0.0

def is_near_duplicate(a:str,b:str)->bool:
    return semantic_similarity(a,b)>=NEAR_DUPLICATE_SIMILARITY

def has_complete_provenance(evidence,assets)->bool:
    """Something was produced and each asset has its evidence."""
    return len(evidence)==len(assets) and len(assets)>0

def gate_severity(finding_is_blocking)->GateSeverity:
    return GateSeverity.BLOCKING if finding_is_blocking else GateSeverity.WARNING

def blocking_failures(gates):
    return [g for g in gates if g.severity==GateSeverity.BLOCKING and not g.passed]

def quality_score(gates)->int:
    warnings=sum(1 for g in gates if g.severity==GateSeverity.WARNING and not g.passed)
    return max(0,min(FULL_QUALITY_SCORE,FULL_QUALITY_SCORE-BLOCKING_GATE_PENALTY*len(blocking_failures(gates))-WARNING_GATE_PENALTY*warnings))
