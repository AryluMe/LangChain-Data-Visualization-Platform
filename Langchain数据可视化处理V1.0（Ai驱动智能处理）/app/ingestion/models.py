from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import pandas as pd

if False:  # pragma: no cover - import for type checking only
    from langchain.docstore.document import Document


@dataclass(slots=True)
class UploadedArtifact:
    """Represents a file uploaded by the end user."""

    name: str
    data: bytes
    mime_type: Optional[str] = None

    def extension(self) -> str:
        return Path(self.name).suffix.lower()

    def to_path(self, base_dir: Path) -> Path:
        target = base_dir / self.name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(self.data)
        return target


@dataclass(slots=True)
class TabularData:
    """Stores structured tabular data for further analysis."""

    name: str
    dataframe: pd.DataFrame


@dataclass(slots=True)
class IngestionBundle:
    documents: list['Document']
    tables: list[TabularData]
    working_dir: Path
