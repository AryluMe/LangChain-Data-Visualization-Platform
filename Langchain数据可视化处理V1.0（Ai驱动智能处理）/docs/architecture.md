# Architecture Overview

## Goals
- Support multi-format data ingestion (documents, images, CSV) and unify content for downstream processing.
- Orchestrate analysis with LangChain leveraging a DeepSeek LLM and retrieval augmented generation (RAG).
- Provide pre-report LLM suggestions, configurable outputs, and visualizations with progress feedback for end users.
- Allow natural-language instructions to tailor processing, outputs, and report downloads.
- Keep sensitive credentials outside source by loading from `.env`.

## Key Components
- **Frontend (Streamlit)**: Handles uploads, natural language prompts, displays LLM suggestions for output formats, tracks progress, renders visualizations, and exposes download buttons.
- **Orchestration Layer (`app/core/manager.py`)**: Coordinates ingestion, embedding, RAG querying, visualization selection, and report assembly while emitting progress events.
- **Data Ingestion (`app/ingestion/`):** Uses LangChain document loaders to normalize supported file types into `Document` objects; includes light OCR for images via optional Tesseract.
- **Vector Store (`app/rag/vector_store.py`):** Builds FAISS index using sentence-transformer embeddings; caches per session for reuse.
- **LLM & Chains (`app/llm/`):** Wraps DeepSeek API via LangChain `ChatDeepSeek` (custom wrapper if needed) and defines chains for schema detection, suggestion generation, and report synthesis.
- **Visualization Engine (`app/visualization/`):** Detects numeric/categorical fields, proposes chart specs, and outputs Plotly figures alongside descriptive text.
- **Reporting (`app/reporting/`):** Produces Markdown and CSV/Excel summaries, bundles downloads, and bridges with natural-language directives.
- **MCP Integration (`app/mcp/`):** Adapts internal tools (document retrieval, metadata lookup, summary statistics) to Model Context Protocol so the DeepSeek agent can call them when available.

## Data Flow
1. User uploads files and provides optional natural-language directives.
2. Ingestion pipeline converts files into structured `Document` payloads with metadata.
3. Ingestion artifacts are embedded and indexed via FAISS for fast retrieval.
4. LLM performs schema/type inspection and returns proposal of visual outputs; frontend displays quick-select chips.
5. On user confirmation, the orchestration manager steps through: retrieval, analytics, visualization, report drafting.
6. Generated figures and report exports are surfaced; download buttons allow Markdown/CSV bundles.
7. Progress manager emits stage updates that the UI maps to status indicators & progress bar.

## Configuration & Dependencies
- Environment variables (DeepSeek API key, optional OpenAI/HF keys, paths) read through `pydantic-settings`.
- Dependency stack pinned within `requirements.txt` (Streamlit, LangChain, FAISS, pandas, plotly, pillow, pytesseract optional, python-dotenv, pydantic-settings, sentence-transformers).
- `.env.example` distributed to guide configuration without shipping secrets.

## Extensibility Notes
- Vector store abstraction permits swapping FAISS for PGVector or other managed stores.
- Visualization engine isolated from UI to enable CLI or scheduled report generation.
- MCP tool registry is modular to add domain-specific analysis actions.
- Progress events use a dataclass payload so different front-ends (CLI, API) can subscribe.
