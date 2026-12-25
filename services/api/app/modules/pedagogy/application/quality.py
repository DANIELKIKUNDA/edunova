"""The quality gate is a domain rule; kept importable from the application."""
from app.modules.pedagogy.domain.quality import PedagogyQualityGate, QualityDecision

__all__ = ["PedagogyQualityGate", "QualityDecision"]
