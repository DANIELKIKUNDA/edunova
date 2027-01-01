from dataclasses import dataclass
from math import isfinite

@dataclass(frozen=True)
class LearningSignal:
    objective_id: str
    learner_count: int
    assessed_count: int
    mean_score: float | None = None
    failure_count: int = 0
    attendance_rate: float | None = None

    def ensure_consistent(self):
        """Aggregates must nest (failures within assessed within learners) and rates stay in 0..100."""
        if self.learner_count < 1 or self.assessed_count < 0 or self.assessed_count > self.learner_count or self.failure_count < 0 or self.failure_count > self.assessed_count:
            raise ValueError('pedintel_invalid_counts')
        if self.mean_score is not None and not (isfinite(self.mean_score) and 0 <= self.mean_score <= 100): raise ValueError('pedintel_invalid_score')
        if self.attendance_rate is not None and not (isfinite(self.attendance_rate) and 0 <= self.attendance_rate <= 100): raise ValueError('pedintel_invalid_attendance')

@dataclass(frozen=True)
class TeachingInsight:
    objective_id: str
    level: str
    action: str
    reason: str
    evidence: tuple[str, ...]
    confidence: str

@dataclass(frozen=True)
class PedagogicalReport:
    method: str
    predictive_model: bool
    objective_count: int
    insights: tuple[TeachingInsight, ...]
