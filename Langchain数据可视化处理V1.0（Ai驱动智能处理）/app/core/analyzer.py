from __future__ import annotations

from dataclasses import dataclass
from typing import List

import pandas as pd
from langchain.docstore.document import Document

from app.ingestion.models import IngestionBundle, TabularData


@dataclass(slots=True)
class TableProfile:
    name: str
    row_count: int
    columns: List[str]
    numeric_columns: List[str]
    categorical_columns: List[str]


@dataclass(slots=True)
class IngestionProfile:
    table_profiles: List[TableProfile]
    document_sources: List[str]
    total_documents: int
    preview_text: str


def _approximate_tokens(text: str) -> int:
    return max(1, len(text) // 4)


def _preview_documents(documents: List[Document], token_limit: int = 1500) -> str:
    collected: List[str] = []
    current_tokens = 0
    for doc in documents:
        remaining = token_limit - current_tokens
        if remaining <= 0:
            break
        snippet = doc.page_content[: remaining * 4]
        collected.append(f"Source: {doc.metadata.get('source', 'unknown')}\n{snippet}")
        current_tokens += _approximate_tokens(snippet)
    return "\n\n".join(collected)


def _profile_table(table: TabularData) -> TableProfile:
    df = table.dataframe
    numeric_cols = df.select_dtypes(include="number").columns.tolist()
    categorical_cols = [c for c in df.columns if c not in numeric_cols]
    return TableProfile(
        name=table.name,
        row_count=int(df.shape[0]),
        columns=df.columns.tolist(),
        numeric_columns=numeric_cols,
        categorical_columns=categorical_cols,
    )


def profile_ingestion(bundle: IngestionBundle) -> IngestionProfile:
    table_profiles = [_profile_table(table) for table in bundle.tables]
    document_sources = list({doc.metadata.get("source", "unknown") for doc in bundle.documents})
    preview_text = _preview_documents(bundle.documents)
    return IngestionProfile(
        table_profiles=table_profiles,
        document_sources=document_sources,
        total_documents=len(bundle.documents),
        preview_text=preview_text,
    )


def tabular_descriptive_stats(table: TabularData) -> pd.DataFrame:
    numeric_df = table.dataframe.select_dtypes(include="number")
    if numeric_df.empty:
        return pd.DataFrame()
    stats = numeric_df.describe().transpose()
    stats["mean_abs"] = numeric_df.abs().mean()
    return stats.reset_index().rename(columns={"index": "column"})
