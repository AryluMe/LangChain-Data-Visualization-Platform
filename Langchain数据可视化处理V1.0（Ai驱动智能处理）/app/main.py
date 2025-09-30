from __future__ import annotations

from typing import List

import streamlit as st

from app.core.manager import AnalysisManager, AnalysisSession
from app.ingestion.loaders import (
    describe_extension,
    get_enabled_extensions,
    get_extension_catalog,
)
from app.ingestion.models import UploadedArtifact
from app.llm.chains import AVAILABLE_OUTPUTS
from app.utils.logger import get_logger

LOGGER = get_logger(__name__)

STAGE_LABELS = {
    "ingestion": "解析文件",
    "analysis": "分析建议",
    "embedding": "构建向量",
    "visualization": "渲染可视化",
    "reporting": "整合报告",
    "completed": "完成",
}


def _stage_label(stage) -> str:
    if hasattr(stage, "value"):
        stage = stage.value
    return STAGE_LABELS.get(str(stage), str(stage))


st.set_page_config(page_title="AI 数据洞察助手", page_icon="🍎", layout="wide")

st.markdown(
    """
    <style>
    :root {
        --apple-blue: #0a84ff;
        --glass-bg: rgba(255, 255, 255, 0.7);
        --glass-border: rgba(255, 255, 255, 0.38);
        --shadow-lg: 0 26px 52px rgba(24, 32, 56, 0.18);
        --shadow-sm: 0 18px 36px rgba(31, 36, 47, 0.12);
        --text-primary: #1d1d1f;
        --text-secondary: #515154;
    }
    .stApp {
        background: radial-gradient(circle at top, #f5f5f7 0%, #ffffff 50%, #f0f1f5 100%);
        color: var(--text-primary);
        font-family: "SF Pro Text", "Helvetica Neue", Arial, sans-serif;
    }
     .main .block-container {
         padding-top: 2.2rem;
         padding-bottom: 4rem;
         max-width: 1200px;
         margin: 0 auto;
     }
    h1, h2, h3, h4 {
        font-family: "SF Pro Display", "Helvetica Neue", Arial, sans-serif;
        font-weight: 600;
        letter-spacing: -0.02em;
        color: var(--text-primary) !important;
        margin-bottom: 0.4rem;
    }
    .hero-card {
        background: linear-gradient(135deg, rgba(255,255,255,0.75), rgba(255,255,255,0.4));
        padding: 44px 56px;
        border-radius: 36px;
        box-shadow: var(--shadow-lg);
        backdrop-filter: blur(34px);
        margin-bottom: 2.2rem;
    }
    .hero-title {
        font-size: 2.5rem;
        margin-bottom: 0.6rem;
    }
    .hero-subtitle {
        font-size: 1.12rem;
        color: var(--text-secondary);
        max-width: 760px;
        line-height: 1.55;
    }
     .glass-card {
         background: var(--glass-bg);
         border-radius: 28px;
         padding: 28px;
         box-shadow: var(--shadow-sm);
         border: 1px solid var(--glass-border);
         backdrop-filter: blur(26px);
         margin-bottom: 1.6rem;
         position: relative;
     }
     .section-title {
         font-size: 1.18rem;
         margin-bottom: 0.8rem;
         margin-top: 0;
         line-height: 1.3;
         font-weight: 600;
     }
    .chip-wrapper {
        display: flex;
        flex-wrap: wrap;
        gap: 0.45rem;
        margin-top: 1rem;
    }
    .chip {
        padding: 6px 14px;
        border-radius: 999px;
        font-size: 0.86rem;
        border: 1px solid rgba(0,0,0,0.06);
        background: rgba(255,255,255,0.65);
        box-shadow: 0 4px 14px rgba(16, 19, 28, 0.08);
        color: var(--text-secondary);
    }
    .chip-off {
        opacity: 0.45;
        border-style: dashed;
    }
    .helper-text {
        color: var(--text-secondary);
        font-size: 0.9rem;
        margin-top: 0.35rem;
    }
    .step-list {
        margin: 0;
        padding-left: 1.2rem;
        color: var(--text-secondary);
        line-height: 1.6;
    }
     .status-pill {
         margin-top: 1.1rem;
         padding: 0.95rem 1.1rem;
         border-radius: 18px;
         background: rgba(10, 132, 255, 0.11);
         border: 1px solid rgba(10, 132, 255, 0.24);
         color: #0a84ff;
         font-weight: 500;
         white-space: pre-line;
         text-align: left;
         display: block;
     }
    .stProgress > div > div {
        border-radius: 999px;
    }
    .stProgress > div > div > div {
        background: linear-gradient(135deg, #34aadc, #0a84ff);
    }
    .stTextInput>div>div>input, textarea {
        border-radius: 18px !important;
        border: 1px solid rgba(60, 60, 67, 0.16) !important;
        padding: 0.75rem 1rem !important;
        background: rgba(255, 255, 255, 0.88) !important;
        box-shadow: inset 0 1px 3px rgba(15,15,20,0.08);
    }
    .stMultiSelect {
        background: transparent !important;
    }
    .stMultiSelect > div {
        border-radius: 18px;
        border: 1px solid rgba(60,60,67,0.16);
        padding: 0.5rem 0.6rem;
        background: rgba(255,255,255,0.88);
    }
    .stMultiSelect span[data-baseweb="tag"] {
        border-radius: 999px;
        background: rgba(10, 132, 255, 0.15);
        color: #0a84ff;
    }
    .stButton>button {
        border-radius: 999px;
        padding: 0.7rem 1.9rem;
        font-weight: 600;
        border: 1px solid rgba(255,255,255,0.45);
        background: linear-gradient(135deg, rgba(255,255,255,0.55), rgba(255,255,255,0.24));
        color: var(--text-primary);
        box-shadow: 0 18px 32px rgba(38, 90, 180, 0.16);
        backdrop-filter: blur(18px);
    }
    .stButton>button:hover {
        border-color: rgba(10,132,255,0.6);
        color: #0a84ff;
    }
    .stButton>button:disabled {
        background: rgba(255, 255, 255, 0.32);
        color: rgba(60,60,67,0.35);
        box-shadow: none;
        border-style: dashed;
    }
    [data-testid="stFileUploader"] section {
        border-radius: 22px;
        border: 1px dashed rgba(60, 60, 67, 0.16);
        padding: 1.4rem;
        background: rgba(255,255,255,0.9);
    }
     [data-testid="stHorizontalBlock"] > div {
         gap: 1.4rem !important;
     }
     .metric-table .row_heading {
         font-weight: 600;
     }
     
     /* 修复布局漂移 */
     .stMarkdown {
         margin: 0;
     }
     
     .stMarkdown h3 {
         margin-top: 0;
         margin-bottom: 0.8rem;
     }
     
     /* 确保表格和图表对齐 */
     .stDataFrame {
         margin: 0;
     }
     
     .stPlotlyChart {
         margin: 0;
     }
     
     /* 修复按钮组对齐 */
     .stButton > button {
         width: 100%;
         min-height: 48px;
     }
     
     /* 确保卡片内容对齐 */
     .glass-card > *:first-child {
         margin-top: 0;
     }
     
     .glass-card > *:last-child {
         margin-bottom: 0;
     }
     
     /* 修复文件上传器对齐 */
     [data-testid="stFileUploader"] {
         margin: 0;
     }
     
     /* 修复多选框对齐 */
     .stMultiSelect > div > div {
         align-items: center;
     }
    </style>
    """,
    unsafe_allow_html=True,
)

if "analysis_session" not in st.session_state:
    st.session_state["analysis_session"] = None
    st.session_state["analysis_result"] = None
    st.session_state["suggestions"] = None
    st.session_state["selected_outputs"] = []

enabled_extensions = get_enabled_extensions()
allowed_types = [ext.lstrip(".") for ext in enabled_extensions]
extension_catalog = get_extension_catalog()
disabled_extensions = [item for item in extension_catalog if not item["enabled"]]


def _render_section_title(text: str) -> None:
    st.markdown(f"<h3 class='section-title'>{text}</h3>", unsafe_allow_html=True)


def _render_extension_info() -> None:
    enabled_html = "".join(
        f"<span class='chip'>{ext} · {describe_extension(ext)}</span>" for ext in enabled_extensions
    )
    disabled_html = "".join(
        f"<span class='chip chip-off'>{item['extension']} · {item['label']}</span>" for item in disabled_extensions
    )
    st.markdown(
        """
        <div class="helper-text">当前环境支持的文件类型：</div>
        <div class="chip-wrapper">{enabled}</div>
        """.format(enabled=enabled_html),
        unsafe_allow_html=True,
    )
    if disabled_extensions:
        st.markdown(
            """
            <div class="helper-text">需额外依赖后可启用的类型：</div>
            <div class="chip-wrapper">{disabled}</div>
            """.format(disabled=disabled_html),
            unsafe_allow_html=True,
        )


def _to_artifacts(files) -> List[UploadedArtifact]:
    artifacts: List[UploadedArtifact] = []
    for file in files:
        data = file.getvalue()
        artifacts.append(UploadedArtifact(name=file.name, data=data, mime_type=file.type))
    return artifacts


st.markdown(
    """
    <div class="hero-card">
        <div class="hero-title">AI 驱动的数据处理与可视化平台</div>
        <div class="hero-subtitle">
            上传文档、表格或图片，输入分析目标，让智能体完成理解、洞察与高质感的可视化呈现。
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

upload_col, request_col = st.columns([1.15, 0.85], gap="large")

with upload_col:
    st.markdown("<div class='glass-card'>", unsafe_allow_html=True)
    _render_section_title("上传文件")
    uploaded_files = st.file_uploader(
        "",
        type=allowed_types,
        accept_multiple_files=True,
        label_visibility="collapsed",
        help="支持单个文件不超过 200MB，建议压缩后上传以提升处理速度。",
    )
    _render_extension_info()
    st.markdown("</div>", unsafe_allow_html=True)

with request_col:
    st.markdown("<div class='glass-card'>", unsafe_allow_html=True)
    _render_section_title("自然语言需求")
    user_request = st.text_area(
        "输入分析目标或特殊要求",
        placeholder="例如：提炼会议纪要要点，并生成预算趋势折线图。",
        height=152,
    )
    st.markdown(
        "<div class='helper-text'>可在此指定输出格式、重点关注指标或希望生成的附加文档。</div>",
        unsafe_allow_html=True,
    )
    st.markdown("</div>", unsafe_allow_html=True)

st.markdown("<div class='glass-card'>", unsafe_allow_html=True)
_render_section_title("工作流控制台")
st.markdown(
    """
    <ol class="step-list">
        <li>准备数据：解析上传文件并构建知识库。</li>
        <li>生成建议：调用大模型给出推荐输出类型。</li>
        <li>生成报告：根据选择合成洞察与可视化。</li>
    </ol>
    """,
    unsafe_allow_html=True,
)
progress_bar = st.progress(0)
status_placeholder = st.empty()

action_cols = st.columns(3, gap="medium")
with action_cols[0]:
    prepare_disabled = not uploaded_files
    prepare_clicked = st.button("准备数据", disabled=prepare_disabled)
with action_cols[1]:
    suggest_disabled = st.session_state.get("analysis_session") is None
    suggest_clicked = st.button("生成AI建议", disabled=suggest_disabled)
with action_cols[2]:
    generate_disabled = (
        st.session_state.get("analysis_session") is None
        or not st.session_state.get("selected_outputs")
    )
    generate_clicked = st.button("生成报告", disabled=generate_disabled)

st.markdown("</div>", unsafe_allow_html=True)

session: AnalysisSession | None = st.session_state.get("analysis_session")


def _emit_progress(event) -> None:
    progress_bar.progress(int(event.progress * 100))
    lines = [f"阶段：{_stage_label(event.stage)}", event.message]
    if event.detail:
        lines.append(event.detail)
    status_placeholder.markdown(
        "<div class='status-pill'>" + "\n".join(filter(None, lines)) + "</div>",
        unsafe_allow_html=True,
    )


if prepare_clicked:
    if not uploaded_files:
        st.warning("请先上传至少一个文件。")
    else:
        progress_bar.progress(0)
        status_placeholder.empty()
        manager = AnalysisManager()
        manager.register_progress_callback(_emit_progress)
        artifacts = _to_artifacts(uploaded_files)
        try:
            session = manager.create_session(artifacts)
            st.session_state["analysis_session"] = session
            st.session_state["analysis_result"] = None
            st.session_state["suggestions"] = None
            st.session_state["selected_outputs"] = []
            st.success("数据准备完成，可继续生成建议或报告。")
        except Exception as exc:
            LOGGER.exception("Failed to create session")
            st.error(f"数据准备失败：{exc}")

if suggest_clicked:
    if session is None:
        st.warning("请先完成数据准备。")
    else:
        try:
            status_placeholder.markdown(
                "<div class='status-pill'>阶段：分析建议\n调用大模型生成输出建议…</div>",
                unsafe_allow_html=True,
            )
            suggestion_payload = session.suggest_outputs(user_request)
            st.session_state["suggestions"] = suggestion_payload
            st.session_state["selected_outputs"] = [
                item.get("key") for item in suggestion_payload.suggestions if item.get("key")
            ]
            st.success("已获取模型建议，可在下方调整输出类型。")
        except Exception as exc:
            LOGGER.exception("Failed to get suggestions")
            st.error(f"生成建议失败：{exc}")

if generate_clicked:
    if session is None:
        st.warning("请先完成数据准备。")
    else:
        try:
            status_placeholder.markdown(
                "<div class='status-pill'>阶段：渲染可视化\n生成可视化内容…</div>",
                unsafe_allow_html=True,
            )
            result = session.generate_analysis(user_request, st.session_state["selected_outputs"])
            st.session_state["analysis_result"] = result
            st.success("报告与可视化已生成。")
        except Exception as exc:
            LOGGER.exception("Failed to generate analysis")
            st.error(f"生成报告失败：{exc}")

if session:
    profile = session.profile
    st.markdown("<div class='glass-card'>", unsafe_allow_html=True)
    _render_section_title("数据概览")
    if profile.table_profiles:
        table_rows = [
            {
                "表格": table.name,
                "行数": table.row_count,
                "数值列": ", ".join(table.numeric_columns) or "-",
                "类别列": ", ".join(table.categorical_columns) or "-",
            }
            for table in profile.table_profiles
        ]
        st.dataframe(table_rows, width="stretch")
    else:
        st.info("未检测到结构化表格数据。")
    if profile.preview_text:
        with st.expander("文档预览片段"):
            st.write(profile.preview_text)
    st.markdown("</div>", unsafe_allow_html=True)

suggestions = st.session_state.get("suggestions")

if suggestions:
    st.markdown("<div class='glass-card'>", unsafe_allow_html=True)
    _render_section_title("模型建议")
    if suggestions.summary:
        st.write(suggestions.summary)
    if suggestions.questions:
        st.caption("提示：模型希望进一步确认以下问题")
        for question in suggestions.questions:
            st.write(f"- {question}")
    st.markdown("</div>", unsafe_allow_html=True)

all_options = {item["key"]: item["label"] for item in AVAILABLE_OUTPUTS}

if session:
    st.markdown("<div class='glass-card'>", unsafe_allow_html=True)
    _render_section_title("选择输出类型")
    default_selection = st.session_state.get("selected_outputs") or ["markdown"]
    selected_keys = st.multiselect(
        "请选择需要生成的内容",
        options=list(all_options.keys()),
        format_func=lambda key: all_options.get(key, key),
        default=default_selection,
    )
    st.session_state["selected_outputs"] = selected_keys
    st.markdown("</div>", unsafe_allow_html=True)

result = st.session_state.get("analysis_result")

if result:
    st.markdown("<div class='glass-card'>", unsafe_allow_html=True)
    _render_section_title("Markdown 报告")
    st.markdown(result.markdown_report)
    st.markdown("</div>", unsafe_allow_html=True)

    st.markdown("<div class='glass-card'>", unsafe_allow_html=True)
    _render_section_title("可视化与导出")
    for viz in result.visualizations:
        st.markdown(f"**{viz.title}**")
        st.caption(viz.description)
        if viz.figure:
            st.plotly_chart(viz.figure, width="stretch")
        if viz.dataframe is not None:
            st.dataframe(viz.dataframe, width="stretch")
        if viz.csv_bytes:
            st.download_button(
                label=f"下载 {viz.title} 数据",
                data=viz.csv_bytes,
                file_name=f"{viz.title}.csv",
                mime="text/csv",
            )
    st.download_button(
        label="下载报告打包文件 (ZIP)",
        data=result.report_package.archive_bytes,
        file_name="analysis_package.zip",
        mime="application/zip",
    )
    st.markdown("</div>", unsafe_allow_html=True)
