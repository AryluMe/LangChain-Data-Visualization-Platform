from __future__ import annotations

from pathlib import Path
from typing import List, Optional

from langchain.docstore.document import Document
from langchain_community.embeddings import HuggingFaceEmbeddings
from langchain_community.vectorstores import FAISS
from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.utils.environment import AppSettings
from app.utils.logger import get_logger

LOGGER = get_logger(__name__)


class VectorStoreManager:
    """Wrapper around FAISS vector store with optional persistence."""

    def __init__(self, settings: AppSettings):
        self._settings = settings
        self._embeddings = HuggingFaceEmbeddings(
            model_name=settings.embedding_model,
            cache_folder=str(settings.embedding_cache_dir) if settings.embedding_cache_dir else None,
        )
        self._store: Optional[FAISS] = None

    @property
    def store(self) -> FAISS:
        if self._store is None:
            raise RuntimeError("Vector store not initialised")
        return self._store

    def _split_documents(self, documents: List[Document]) -> List[Document]:
        splitter = RecursiveCharacterTextSplitter(
            chunk_size=1200,
            chunk_overlap=200,
            separators=["\n\n", "\n", " ", ""],
        )
        return splitter.split_documents(documents)

    def build(self, documents: List[Document]) -> List[Document]:
        LOGGER.info("Building vector store for %s documents", len(documents))
        chunks = self._split_documents(documents)
        self._store = FAISS.from_documents(chunks, self._embeddings)
        if self._settings.persist_vector_store:
            self._persist_store()
        return chunks

    def similarity_search(self, query: str, k: int = 4) -> List[Document]:
        return self.store.similarity_search(query, k=k)

    def _persist_store(self) -> None:
        vector_dir = Path(self._settings.vector_store_path)
        vector_dir.mkdir(parents=True, exist_ok=True)
        assert self._store is not None
        self._store.save_local(str(vector_dir))

    def try_load(self) -> bool:
        """Attempt to load persisted store, returning True on success."""

        if not self._settings.persist_vector_store:
            return False
        vector_dir = Path(self._settings.vector_store_path)
        if not vector_dir.exists():
            return False
        try:
            self._store = FAISS.load_local(
                str(vector_dir),
                self._embeddings,
                allow_dangerous_deserialization=True,
            )
            LOGGER.info("Loaded persisted vector store from %s", vector_dir)
            return True
        except Exception:  # pragma: no cover - recovery path
            LOGGER.exception("Failed to load vector store; rebuilding")
            return False
