from __future__ import annotations

import ast
import json
import re
from typing import Any, Iterable, List

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.prompts import ChatPromptTemplate

from app.core.analyzer import IngestionProfile, tabular_descriptive_stats
from app.ingestion.models import TabularData
from app.rag.vector_store import VectorStoreManager

AVAILABLE_OUTPUTS = [
    {"key": "bar_chart", "label": "柱状图"},
    {"key": "line_chart", "label": "折线图"},
    {"key": "pie_chart", "label": "饼图"},
    {"key": "scatter_plot", "label": "散点图"},
    {"key": "table", "label": "数据表"},
    {"key": "markdown", "label": "Markdown 报告"},
    {"key": "csv_export", "label": "CSV 导出"},
    {"key": "flow", "label": "流程概览"},
    {"key": "kpi", "label": "关键指标"},
]

OUTPUT_LABEL_MAP = {item["key"]: item["label"] for item in AVAILABLE_OUTPUTS}

FALLBACK_SUGGESTION = {
    "summary": "模型暂未返回建议，请手动选择输出类型。",
    "suggestions": [{"key": "markdown", "reason": "Markdown 报告便于快速阅读总体洞察。"}],
    "questions": [],
}


def _extract_content(message: AIMessage | str) -> str:
    if isinstance(message, AIMessage):
        if isinstance(message.content, str):
            return message.content
        return "".join(part.get("text", "") for part in message.content if isinstance(part, dict))
    return message


def _strip_json(text: str) -> str:
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if match:
        return match.group(0)
    return text


def _parse_json_like(payload: str) -> dict[str, Any]:
    for parser in (json.loads, ast.literal_eval):
        try:
            data = parser(payload)
            break
        except Exception:
            data = None
    if isinstance(data, dict):
        return data
    if isinstance(data, list) and data and isinstance(data[0], dict):
        return data[0]
    return {}


def _normalise_suggestion_payload(payload: dict[str, Any]) -> dict[str, Any]:
    summary = str(payload.get("summary", "")).strip()
    raw_suggestions = payload.get("suggestions", [])
    suggestions: List[dict[str, str]] = []
    if isinstance(raw_suggestions, list):
        for item in raw_suggestions:
            if not isinstance(item, dict):
                continue
            key = item.get("key")
            if key not in OUTPUT_LABEL_MAP:
                continue
            reason = str(item.get("reason") or OUTPUT_LABEL_MAP[key]).strip()
            suggestions.append({"key": key, "reason": reason})
    raw_questions = payload.get("questions", [])
    questions: List[str] = []
    if isinstance(raw_questions, list):
        for question in raw_questions:
            if isinstance(question, str) and question.strip():
                questions.append(question.strip())
    if not summary and not suggestions:
        return FALLBACK_SUGGESTION
    return {
        "summary": summary or FALLBACK_SUGGESTION["summary"],
        "suggestions": suggestions,
        "questions": questions,
    }


def _serialize_for_prompt(value: Any) -> str:
    """Dump python对象为 JSON 字符串并转义花括号，避免被 str.format 吞掉。"""

    raw = json.dumps(value, ensure_ascii=False, indent=2)
    return raw.replace("{", "{{").replace("}", "}}")


SUGGESTION_PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "你是一名数据分析助手。请依据提供的表格概览、文本预览以及用户需求，从给定的输出清单中挑选最合适的结果形式。"
            "务必返回合法 JSON，结构为 {{summary: str, suggestions: [{{key: str, reason: str}}], questions: [str]}}。"
            "summary 与 reason 使用简体中文撰写，除 JSON 外不要输出任何额外文字。",
        ),
        (
            "human",
            "用户需求：{user_request}\n\n可选输出：{available_outputs}\n\n"
            "数据表概览：{table_summary}\n\n文档示例：{document_preview}",
        ),
    ]
)


REPORT_PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "你是一名资深数据分析与可视化顾问，请结合检索上下文、统计摘要以及用户选择的结果形式，生成结构化的 Markdown 报告。"
            "报告需包含：摘要、核心发现、洞察建议，并针对所选输出类型分别撰写对应内容。若包含 CSV 导出，请在报告中说明数据包已生成及其要点。",
        ),
        (
            "human",
            "用户需求：{user_request}\n\n输出偏好：{selected_outputs}\n\n"
            "统计摘要：{stats_summary}\n\n检索上下文：{rag_context}\n\n"
            "文档概览：{document_preview}",
        ),
    ]
)


def generate_output_suggestions(
    llm: BaseChatModel,
    profile: IngestionProfile,
    user_request: str,
) -> dict[str, Any]:
    table_summary = [
        {
            "name": table.name,
            "rows": table.row_count,
            "numeric_columns": table.numeric_columns,
            "categorical_columns": table.categorical_columns,
        }
        for table in profile.table_profiles
    ]
    result = llm.invoke(
        SUGGESTION_PROMPT.format_messages(
            user_request=user_request or "(未提供)",
            available_outputs=_serialize_for_prompt(AVAILABLE_OUTPUTS),
            table_summary=_serialize_for_prompt(table_summary),
            document_preview=(profile.preview_text or "(暂无示例)").replace("{", "{{").replace("}", "}}"),
        )
    )
    content = _extract_content(result)
    payload = _strip_json(content)
    parsed = _parse_json_like(payload)
    if not parsed:
        return FALLBACK_SUGGESTION
    return _normalise_suggestion_payload(parsed)


def _format_stats(tables: Iterable[TabularData]) -> str:
    sections: List[str] = []
    for table in tables:
        stats_df = tabular_descriptive_stats(table)
        if stats_df.empty:
            continue
        sections.append(f"### {table.name}\n{stats_df.to_markdown(index=False)}")
    return "\n\n".join(sections) or "暂无数值统计"


def synthesize_report(
    llm: BaseChatModel,
    vector_manager: VectorStoreManager,
    profile: IngestionProfile,
    tables: Iterable[TabularData],
    user_request: str,
    selected_outputs: List[str],
) -> str:
    rag_docs = vector_manager.similarity_search(user_request or "数据综述", k=6)
    rag_context = "\n\n".join(
        f"来源：{doc.metadata.get('source', 'unknown')}\n{doc.page_content}" for doc in rag_docs
    )
    stats_summary = _format_stats(tables)
    output_preferences = [
        {"key": key, "label": OUTPUT_LABEL_MAP.get(key, key)} for key in (selected_outputs or ["markdown"])
    ]
    response = llm.invoke(
        REPORT_PROMPT.format_messages(
            user_request=user_request or "(未提供)",
            selected_outputs=_serialize_for_prompt(output_preferences),
            stats_summary=stats_summary.replace("{", "{{").replace("}", "}}"),
            rag_context=(rag_context or "暂无检索上下文").replace("{", "{{").replace("}", "}}"),
            document_preview=(profile.preview_text or "(无预览)").replace("{", "{{").replace("}", "}}"),
        )
    )
    return _extract_content(response)
