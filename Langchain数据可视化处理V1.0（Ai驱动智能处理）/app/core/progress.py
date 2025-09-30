from dataclasses import dataclass
from enum import Enum
from typing import Optional


class ProgressStage(str, Enum):
    INGESTION = "ingestion"
    EMBEDDING = "embedding"
    ANALYSIS = "analysis"
    VISUALIZATION = "visualization"
    REPORTING = "reporting"
    COMPLETED = "completed"


@dataclass(slots=True)
class ProgressEvent:
    stage: ProgressStage
    message: str
    progress: float
    detail: Optional[str] = None
