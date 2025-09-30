from __future__ import annotations

import shutil
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable, List, Optional

from app.core.analyzer import IngestionProfile, profile_ingestion
from app.core.progress import ProgressEvent, ProgressStage
from app.ingestion.loaders import IngestionError, ingest_artifacts
from app.ingestion.models import IngestionBundle, UploadedArtifact
from app.llm.chains import generate_output_suggestions, synthesize_report
from app.llm.deepseek import create_deepseek_chat
from app.mcp.registry import build_mcp_tools
from app.rag.vector_store import VectorStoreManager
from app.reporting.builder import ReportPackage, build_report_package
from app.utils.environment import AppSettings, get_settings
from app.visualization.engine import VisualizationResult, generate_visualizations


@dataclass(slots=True)
class SuggestionResult:
    summary: str
    suggestions: List[dict]
    questions: List[str]


@dataclass(slots=True)
class AnalysisResult:
    markdown_report: str
    visualizations: List[VisualizationResult]
    report_package: ReportPackage


ProgressCallback = Callable[[ProgressEvent], None]


class AnalysisSession:
    def __init__(
        self,
        bundle: IngestionBundle,
        profile: IngestionProfile,
        vector_store: VectorStoreManager,
        settings: AppSettings,
        progress_callback: Optional[ProgressCallback] = None,
    ) -> None:
        self._bundle = bundle
        self._profile = profile
        self._vector_store = vector_store
        self._settings = settings
        self._progress_callback = progress_callback
        self._llm = create_deepseek_chat(settings)
        self.mcp_tools = build_mcp_tools(profile, vector_store)

    @property
    def profile(self) -> IngestionProfile:
        return self._profile

    def _emit(self, stage: ProgressStage, message: str, progress: float, detail: Optional[str] = None) -> None:
        if self._progress_callback:
            self._progress_callback(ProgressEvent(stage=stage, message=message, progress=progress, detail=detail))

    def suggest_outputs(self, user_request: str) -> SuggestionResult:
        self._emit(ProgressStage.ANALYSIS, "调用大模型生成输出建议", 0.35)
        payload = generate_output_suggestions(self._llm, self._profile, user_request)
        return SuggestionResult(
            summary=payload.get("summary", ""),
            suggestions=payload.get("suggestions", []),
            questions=payload.get("questions", []),
        )

    def generate_analysis(self, user_request: str, selected_outputs: Iterable[str]) -> AnalysisResult:
        outputs = list(selected_outputs)
        self._emit(ProgressStage.VISUALIZATION, "生成可视化内容", 0.6)
        visuals = generate_visualizations(self._bundle.tables, outputs)
        self._emit(ProgressStage.REPORTING, "整合报告", 0.8)
        markdown = synthesize_report(
            self._llm,
            self._vector_store,
            self._profile,
            self._bundle.tables,
            user_request,
            outputs,
        )
        package = build_report_package(markdown, visuals)
        self._emit(ProgressStage.COMPLETED, "分析完成", 1.0)
        return AnalysisResult(markdown_report=markdown, visualizations=visuals, report_package=package)


class AnalysisManager:
    def __init__(self, settings: Optional[AppSettings] = None):
        self._settings = settings or get_settings()
        self._progress_callback: Optional[ProgressCallback] = None

    def register_progress_callback(self, callback: ProgressCallback) -> None:
        self._progress_callback = callback

    def _emit(self, stage: ProgressStage, message: str, progress: float, detail: Optional[str] = None) -> None:
        if self._progress_callback:
            self._progress_callback(ProgressEvent(stage=stage, message=message, progress=progress, detail=detail))

    def create_session(self, artifacts: Iterable[UploadedArtifact]) -> AnalysisSession:
        working_dir = self._prepare_session_dir()
        try:
            self._emit(ProgressStage.INGESTION, "解析上传文件", 0.1)
            bundle = ingest_artifacts(artifacts, working_dir)
            self._emit(ProgressStage.ANALYSIS, "整理数据画像", 0.2)
            profile = profile_ingestion(bundle)

            self._emit(ProgressStage.EMBEDDING, "加载向量模型", 0.3, detail=self._settings.embedding_model)
            vector_store = VectorStoreManager(self._settings)
            self._emit(ProgressStage.EMBEDDING, "构建向量索引", 0.45, detail=f"文档数: {len(bundle.documents)}")
            vector_store.build(bundle.documents)

            return AnalysisSession(
                bundle=bundle,
                profile=profile,
                vector_store=vector_store,
                settings=self._settings,
                progress_callback=self._progress_callback,
            )
        except IngestionError as exc:
            raise RuntimeError(f"文件解析失败：{exc}") from exc
        except Exception as exc:  # pragma: no cover - session safeguards
            raise RuntimeError(f"创建分析会话失败: {exc}") from exc

    def _prepare_session_dir(self) -> Path:
        session_dir = self._settings.temp_dir / str(uuid.uuid4())
        if session_dir.exists():
            shutil.rmtree(session_dir)
        session_dir.mkdir(parents=True, exist_ok=True)
        return session_dir
