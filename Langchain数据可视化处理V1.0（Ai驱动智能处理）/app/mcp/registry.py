from __future__ import annotations

from typing import Callable, List

from langchain_core.tools import Tool

from app.core.analyzer import IngestionProfile
from app.rag.vector_store import VectorStoreManager


def build_mcp_tools(
    profile: IngestionProfile,
    vector_store: VectorStoreManager,
) -> List[Tool]:
    """Expose lightweight tools compatible with Model Context Protocol."""

    def list_sources() -> str:
        sources = "\n".join(profile.document_sources) or "未找到文档来源"
        return f"当前文档来源:\n{sources}"

    def table_overview() -> str:
        if not profile.table_profiles:
            return "没有可用的表格数据"
        lines = []
        for table in profile.table_profiles:
            lines.append(
                f"表格: {table.name}, 行数: {table.row_count}, 数值列: {', '.join(table.numeric_columns) or '无'},"
                f" 类别列: {', '.join(table.categorical_columns) or '无'}"
            )
        return "\n".join(lines)

    def retrieve_context(query: str) -> str:
        docs = vector_store.similarity_search(query, k=3)
        if not docs:
            return "未检索到相关内容"
        return "\n\n".join(
            f"来源: {doc.metadata.get('source', 'unknown')}\n{doc.page_content}" for doc in docs
        )

    return [
        Tool.from_function(list_sources, name="list_sources", description="列出当前已分析的文档来源"),
        Tool.from_function(table_overview, name="table_overview", description="查看表格数据的总体结构"),
        Tool.from_function(retrieve_context, name="retrieve_context", description="根据自然语言问题检索相关内容"),
    ]
