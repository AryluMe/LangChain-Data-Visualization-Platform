from __future__ import annotations

from collections.abc import Iterable
from operator import itemgetter
from pathlib import Path
from typing import List

import pandas as pd
from langchain.docstore.document import Document
from langchain_community.document_loaders import (
    CSVLoader,
    Docx2txtLoader,
    PyPDFLoader,
    TextLoader,
    UnstructuredMarkdownLoader,
)

try:  # PPT 解析依赖 unstructured 额外模块
    from langchain_community.document_loaders import UnstructuredPowerPointLoader
    HAS_PPT_SUPPORT = True
except ImportError:  # pragma: no cover - optional依赖
    HAS_PPT_SUPPORT = False

try:  # 图片 OCR 依赖 Pillow + pytesseract
    import pytesseract  # type: ignore
    from PIL import Image

    HAS_IMAGE_OCR = True
except ImportError:  # pragma: no cover - optional依赖
    HAS_IMAGE_OCR = False
    pytesseract = None  # type: ignore
    Image = None  # type: ignore

from app.ingestion.models import IngestionBundle, TabularData, UploadedArtifact
from app.utils.logger import get_logger

LOGGER = get_logger(__name__)

SUPPORTED_BASE_TYPES = {
    ".pdf": "PDF 文档",
    ".doc": "Word 文档",
    ".docx": "Word 文档",
    ".md": "Markdown",
    ".markdown": "Markdown",
    ".csv": "CSV 表格",
    ".tsv": "TSV 表格",
    ".txt": "文本",
    ".log": "日志",
    ".xlsx": "Excel 表格",
    ".xls": "Excel 表格",
}

OPTIONAL_TYPES = {
    ".ppt": ("PowerPoint", HAS_PPT_SUPPORT),
    ".pptx": ("PowerPoint", HAS_PPT_SUPPORT),
    ".png": ("图片 (OCR)", HAS_IMAGE_OCR),
    ".jpg": ("图片 (OCR)", HAS_IMAGE_OCR),
    ".jpeg": ("图片 (OCR)", HAS_IMAGE_OCR),
    ".bmp": ("图片 (OCR)", HAS_IMAGE_OCR),
}


class IngestionError(RuntimeError):
    pass


def get_extension_catalog() -> List[dict]:
    """返回所有已声明的扩展名及其启用状态。"""

    catalog: List[dict] = []
    for ext, label in SUPPORTED_BASE_TYPES.items():
        catalog.append({"extension": ext, "label": label, "enabled": True})
    for ext, (label, enabled) in OPTIONAL_TYPES.items():
        catalog.append({"extension": ext, "label": label, "enabled": bool(enabled)})
    catalog.sort(key=itemgetter("extension"))
    return catalog


def get_enabled_extensions() -> List[str]:
    """返回当前环境可用的上传后缀列表。"""

    extensions = set(SUPPORTED_BASE_TYPES.keys())
    for ext, (_, enabled) in OPTIONAL_TYPES.items():
        if enabled:
            extensions.add(ext)
    return sorted(extensions)


def describe_extension(ext: str) -> str:
    if ext in SUPPORTED_BASE_TYPES:
        return SUPPORTED_BASE_TYPES[ext]
    info = OPTIONAL_TYPES.get(ext)
    if info:
        label, enabled = info
        if enabled:
            return label
        return f"{label}（需额外依赖，当前未启用）"
    return "未支持的类型"


def _ensure_supported(ext: str) -> None:
    if ext in SUPPORTED_BASE_TYPES:
        return
    info = OPTIONAL_TYPES.get(ext)
    if info and info[1]:
        return
    detail = describe_extension(ext)
    raise IngestionError(f"当前环境不支持 {ext} 文件：{detail}。")


def _load_image(path: Path) -> List[Document]:
    if not HAS_IMAGE_OCR:
        raise IngestionError("图片解析需要安装 pillow 与 pytesseract，可在 requirements 中启用。")
    image = Image.open(path)  # type: ignore[call-arg]
    extracted_text = pytesseract.image_to_string(image)  # type: ignore[attr-defined]
    if not extracted_text.strip():
        extracted_text = "[Image with no OCR result]"
    return [
        Document(
            page_content=extracted_text,
            metadata={"source": path.name, "ingestion_type": "image"},
        )
    ]


def _load_powerpoint(path: Path) -> List[Document]:
    if not HAS_PPT_SUPPORT:
        raise IngestionError("PowerPoint 解析需要安装 `unstructured` 相关依赖，当前未启用。")
    loader = UnstructuredPowerPointLoader(str(path))
    return loader.load()


def _load_by_extension(path: Path) -> List[Document]:
    ext = path.suffix.lower()
    _ensure_supported(ext)
    if ext == ".pdf":
        loader = PyPDFLoader(str(path))
        return loader.load()
    if ext in {".doc", ".docx"}:
        loader = Docx2txtLoader(str(path))
        return loader.load()
    if ext in {".ppt", ".pptx"}:
        return _load_powerpoint(path)
    if ext in {".md", ".markdown"}:
        loader = UnstructuredMarkdownLoader(str(path))
        return loader.load()
    if ext in {".csv"}:
        loader = CSVLoader(str(path))
        return loader.load()
    if ext in {".tsv"}:
        loader = CSVLoader(str(path), csv_args={"delimiter": "\t"})
        return loader.load()
    if ext in {".txt", ".log"}:
        loader = TextLoader(str(path), encoding="utf-8")
        return loader.load()
    if ext in {".xlsx", ".xls"}:
        df = pd.read_excel(path)
        return [
            Document(
                page_content=df.to_markdown(index=False),
                metadata={"source": path.name, "ingestion_type": "spreadsheet"},
            )
        ]
    if ext in {".png", ".jpg", ".jpeg", ".bmp"}:
        return _load_image(path)
    raise IngestionError(f"暂不支持的文件类型: {ext}")


def _try_load_table(path: Path) -> TabularData | None:
    ext = path.suffix.lower()
    try:
        if ext == ".csv":
            df = pd.read_csv(path)
            return TabularData(name=path.name, dataframe=df)
        if ext == ".tsv":
            df = pd.read_csv(path, sep="\t")
            return TabularData(name=path.name, dataframe=df)
        if ext in {".xlsx", ".xls"}:
            df = pd.read_excel(path)
            return TabularData(name=path.name, dataframe=df)
    except Exception as exc:  # pragma: no cover - best effort
        LOGGER.warning("解析表格 %s 失败: %s", path.name, exc)
        return None
    return None


def ingest_artifacts(
    artifacts: Iterable[UploadedArtifact],
    working_dir: Path,
) -> IngestionBundle:
    """持久化上传文件并解析为结构化数据。"""

    working_dir.mkdir(parents=True, exist_ok=True)
    documents: List[Document] = []
    tables: List[TabularData] = []
    for artifact in artifacts:
        try:
            storage_path = artifact.to_path(working_dir)
            maybe_table = _try_load_table(storage_path)
            if maybe_table is not None:
                tables.append(maybe_table)
            loaded_docs = _load_by_extension(storage_path)
            for doc in loaded_docs:
                doc.metadata.setdefault("source", artifact.name)
                doc.metadata.setdefault("file_path", str(storage_path))
            documents.extend(loaded_docs)
        except IngestionError:
            raise
        except Exception as exc:  # pragma: no cover - ingestion robustness
            LOGGER.exception("文件 %s 解析失败", artifact.name)
            raise IngestionError(str(exc)) from exc
    return IngestionBundle(documents=documents, tables=tables, working_dir=working_dir)
