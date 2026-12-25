"""Capture Exa searches made by AI agents, so retrieval changes can be compared and tested."""

from searchtrace.mock import MockExa
from searchtrace.models import ExecutionRecord, SessionRecord
from searchtrace.tracer import Execution, SearchTrace, Session

__version__ = "0.1.0"
__all__ = ["Execution", "ExecutionRecord", "MockExa", "SearchTrace", "Session", "SessionRecord"]
