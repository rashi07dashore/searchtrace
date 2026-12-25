"""Deterministic comparison and diagnosis of captured searches. No I/O and no models."""

from searchtrace_diagnosis.compare import compare
from searchtrace_diagnosis.comparison import Comparison, Difference, Evidence
from searchtrace_diagnosis.regression import (
    CaseResult,
    Expectations,
    RelevanceMetrics,
    evaluate,
    relevance,
)
from searchtrace_diagnosis.report import DiagnosisReport, diagnose

__all__ = [
    "CaseResult",
    "Comparison",
    "DiagnosisReport",
    "Difference",
    "Evidence",
    "Expectations",
    "RelevanceMetrics",
    "compare",
    "diagnose",
    "evaluate",
    "relevance",
]
