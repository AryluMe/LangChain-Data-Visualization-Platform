from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, List, Optional

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from app.ingestion.models import TabularData


@dataclass(slots=True)
class VisualizationResult:
    key: str
    title: str
    description: str
    figure: Optional[go.Figure] = None
    dataframe: Optional[pd.DataFrame] = None
    csv_bytes: Optional[bytes] = None


def _first_datetime_column(df: pd.DataFrame) -> Optional[str]:
    for column in df.columns:
        if pd.api.types.is_datetime64_any_dtype(df[column]):
            return column
        try:
            converted = pd.to_datetime(df[column], errors="ignore")
            if pd.api.types.is_datetime64_any_dtype(converted):
                df[column] = converted
                return column
        except Exception:  # pragma: no cover - heuristic fallback
            continue
    return None


def _build_bar_chart(table: TabularData) -> Optional[VisualizationResult]:
    df = table.dataframe
    categorical_cols = df.select_dtypes(include="object").columns.tolist()
    numeric_cols = df.select_dtypes(include="number").columns.tolist()
    if not categorical_cols or not numeric_cols:
        return None
    cat = categorical_cols[0]
    num = numeric_cols[0]
    grouped = df.groupby(cat)[num].sum().reset_index().sort_values(num, ascending=False).head(15)
    fig = px.bar(grouped, x=cat, y=num, title=f"{table.name} - {num}按{cat}汇总")
    fig.update_layout(margin=dict(l=40, r=20, t=60, b=60))
    return VisualizationResult(
        key="bar_chart",
        title=f"{table.name} 柱状图",
        description=f"按{cat}汇总{num}的柱状图，展示前15个类别。",
        figure=fig,
    )


def _build_line_chart(table: TabularData) -> Optional[VisualizationResult]:
    df = table.dataframe.copy()
    numeric_cols = df.select_dtypes(include="number").columns.tolist()
    if not numeric_cols:
        return None
    date_col = _first_datetime_column(df)
    if not date_col:
        return None
    num = numeric_cols[0]
    df = df.sort_values(date_col)
    fig = px.line(df, x=date_col, y=num, title=f"{table.name} - {num}时间趋势")
    fig.update_layout(margin=dict(l=40, r=20, t=60, b=60))
    return VisualizationResult(
        key="line_chart",
        title=f"{table.name} 折线图",
        description=f"展示{num}随{date_col}变化的趋势图。",
        figure=fig,
    )


def _build_pie_chart(table: TabularData) -> Optional[VisualizationResult]:
    df = table.dataframe
    categorical_cols = df.select_dtypes(include="object").columns.tolist()
    numeric_cols = df.select_dtypes(include="number").columns.tolist()
    if not categorical_cols or not numeric_cols:
        return None
    cat = categorical_cols[0]
    num = numeric_cols[0]
    grouped = df.groupby(cat)[num].sum().reset_index().sort_values(num, ascending=False).head(10)
    fig = px.pie(grouped, names=cat, values=num, title=f"{table.name} - {num}占比")
    return VisualizationResult(
        key="pie_chart",
        title=f"{table.name} 饼图",
        description=f"展示前10个{cat}在{num}指标上的占比。",
        figure=fig,
    )


def _build_scatter_plot(table: TabularData) -> Optional[VisualizationResult]:
    df = table.dataframe
    numeric_cols = df.select_dtypes(include="number").columns.tolist()
    if len(numeric_cols) < 2:
        return None
    x_col, y_col = numeric_cols[:2]
    fig = px.scatter(df, x=x_col, y=y_col, title=f"{table.name} - {x_col}与{y_col}")
    return VisualizationResult(
        key="scatter_plot",
        title=f"{table.name} 散点图",
        description=f"探索{x_col}与{y_col}之间的关系。",
        figure=fig,
    )


def _build_table_preview(table: TabularData) -> VisualizationResult:
    preview = table.dataframe.head(50)
    return VisualizationResult(
        key="table",
        title=f"{table.name} 表格预览",
        description="前50行数据预览。",
        dataframe=preview,
        csv_bytes=preview.to_csv(index=False).encode("utf-8"),
    )


def generate_visualizations(
    tables: Iterable[TabularData],
    selected_outputs: Iterable[str],
) -> List[VisualizationResult]:
    outputs = set(selected_outputs)
    results: List[VisualizationResult] = []
    for table in tables:
        if "table" in outputs:
            results.append(_build_table_preview(table))
        if "bar_chart" in outputs:
            chart = _build_bar_chart(table)
            if chart:
                results.append(chart)
        if "line_chart" in outputs:
            chart = _build_line_chart(table)
            if chart:
                results.append(chart)
        if "pie_chart" in outputs:
            chart = _build_pie_chart(table)
            if chart:
                results.append(chart)
        if "scatter_plot" in outputs:
            chart = _build_scatter_plot(table)
            if chart:
                results.append(chart)
        if "csv_export" in outputs:
            results.append(
                VisualizationResult(
                    key="csv_export",
                    title=f"{table.name} CSV 导出",
                    description="下载当前表格的 CSV 数据。",
                    csv_bytes=table.dataframe.to_csv(index=False).encode("utf-8"),
                )
            )
    return results
