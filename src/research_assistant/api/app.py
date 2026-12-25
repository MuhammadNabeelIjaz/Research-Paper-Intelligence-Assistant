"""FastAPI application and REST endpoints for the Research Paper Intelligence Assistant."""

from __future__ import annotations

import os

import logging
import sqlite3
import threading
from dataclasses import asdict

from fastapi import Depends, FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from research_assistant import __version__
from research_assistant.api.container import AppContainer, build_container
from research_assistant.api.schemas import (
    BatchUploadResponse,
    ChunkResponse,
    CitationResponse,
    CompareRequest,
    ConflictResponse,
    ReindexResponse,
    ComparisonResponse,
    ComparisonRowResponse,
    DocumentPageResponse,
    DocumentResponse,
    HealthResponse,
    IndexResponse,
    QARequest,
    QAResponse,
    SearchRequest,
    SearchResponse,
    SearchResultResponse,
    StructuredSummaryResponse,
    UploadItemResponse,
)
from fastapi.security import HTTPBearer

from research_assistant.api.auth import install_auth
from research_assistant.api.security import allowed_hosts, install_request_guard
from research_assistant.chunking.exceptions import ChunkingError, DocumentNotReadyError
from research_assistant.documents.exceptions import DocumentError, DocumentNotFoundError
from research_assistant.documents.models import Document
from research_assistant.rag.exceptions import InsufficientPapersError, LLMProviderError, RAGError
from research_assistant.search.exceptions import DocumentNotIndexedError, IndexCompatibilityError, SearchError

logger = logging.getLogger(__name__)


def _to_doc_response(doc: Document) -> DocumentResponse:
    return DocumentResponse(
        id=doc.id,
        filename=doc.filename,
        sha256=doc.sha256,
        file_size_bytes=doc.file_size_bytes,
        page_count=doc.page_count,
        title=doc.title,
        authors=doc.authors,
        year=doc.year,
        status=doc.status.value,
        error_message=doc.error_message,
        created_at=doc.created_at,
        updated_at=doc.updated_at,
        quality_warnings=doc.quality_warnings,
        pages_with_text=doc.pages_with_text,
        index_state=doc.index_state,
        indexed_chunk_count=doc.indexed_chunk_count,
        index_error=doc.index_error,
        title_source=doc.title_source,
        authors_source=doc.authors_source,
        year_source=doc.year_source,
        possible_duplicate_of=doc.possible_duplicate_of,
        duplicate_similarity=doc.duplicate_similarity,
    )


def _checked_response(c: AppContainer, doc):
    """Document response whose index_state reflects what the vector store really holds (D12-03)."""
    response = _to_doc_response(doc)
    response.index_state = c.search_service.effective_index_state(doc)
    if response.index_state == "index_missing":
        response.index_error = "Search index entries are missing. Re-index this paper."
    return response


MAX_FILES_PER_UPLOAD = 20


def create_app(container: AppContainer | None = None) -> FastAPI:
    """Create and configure the FastAPI application."""
    app_container = container or build_container()
    app = FastAPI(
        # Documentation only (adds Swagger's Authorize button); api/auth.py does the enforcing.
        dependencies=[Depends(HTTPBearer(auto_error=False))],
        title=app_container.settings.app_name,
        version=__version__,
        description="REST API for PDF ingestion, semantic search, cited RAG Q&A, summaries, and comparison.",
    )
    app.state.container = app_container

    install_auth(app, os.getenv("API_TOKEN", "").strip())
    install_request_guard(
        app, allowed_hosts(app_container.settings.api_host, os.getenv("API_ALLOWED_HOSTS", ""))
    )

    upload_lock = threading.Lock()
    app_container.doc_service.fail_interrupted()

    @app.exception_handler(sqlite3.Error)
    async def _database_error_handler(_: Request, exc: sqlite3.Error) -> JSONResponse:
        logger.error("Database error: %s", exc)
        return JSONResponse(
            status_code=503,
            content={"detail": "The database is unavailable (locked or damaged). Try again, or restore it from a backup."},
        )

    @app.exception_handler(DocumentNotFoundError)
    async def _not_found_handler(_: Request, exc: DocumentNotFoundError) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.exception_handler(DocumentNotReadyError)
    async def _not_ready_handler(_: Request, exc: DocumentNotReadyError) -> JSONResponse:
        return JSONResponse(status_code=409, content={"detail": str(exc)})

    @app.exception_handler(DocumentNotIndexedError)
    async def _not_indexed_handler(_: Request, exc: DocumentNotIndexedError) -> JSONResponse:
        return JSONResponse(status_code=409, content={"detail": str(exc)})

    @app.exception_handler(IndexCompatibilityError)
    async def _incompatible_index_handler(_: Request, exc: IndexCompatibilityError) -> JSONResponse:
        return JSONResponse(status_code=409, content={"detail": str(exc)})

    @app.exception_handler(InsufficientPapersError)
    async def _insufficient_papers_handler(_: Request, exc: InsufficientPapersError) -> JSONResponse:
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    @app.exception_handler(ValueError)
    async def _value_error_handler(_: Request, exc: ValueError) -> JSONResponse:
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    @app.exception_handler(DocumentError)
    async def _document_error_handler(_: Request, exc: DocumentError) -> JSONResponse:
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    @app.exception_handler(ChunkingError)
    async def _chunking_error_handler(_: Request, exc: ChunkingError) -> JSONResponse:
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    @app.exception_handler(LLMProviderError)
    async def _llm_error_handler(_: Request, exc: LLMProviderError) -> JSONResponse:
        return JSONResponse(status_code=502, content={"detail": str(exc)})

    @app.exception_handler(SearchError)
    async def _search_error_handler(_: Request, exc: SearchError) -> JSONResponse:
        return JSONResponse(status_code=500, content={"detail": str(exc)})

    @app.exception_handler(RAGError)
    async def _rag_error_handler(_: Request, exc: RAGError) -> JSONResponse:
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    @app.get("/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        c: AppContainer = app.state.container
        c.doc_repo.get_by_id("health-check")  # D12-05: a locked or damaged database answers 503
        return HealthResponse(
            status="ok",
            app_name=c.settings.app_name,
            version=__version__,
            embedding_provider=c.embedding_provider.name,
            llm_provider=c.llm_provider.name,
        )

    @app.post("/documents/upload", response_model=BatchUploadResponse)
    async def upload_documents(
        files: list[UploadFile] = File(...),
        auto_index: bool = Query(default=True),
    ) -> BatchUploadResponse:
        c: AppContainer = app.state.container
        if len(files) > MAX_FILES_PER_UPLOAD:
            raise HTTPException(status_code=400, detail=f"Upload at most {MAX_FILES_PER_UPLOAD} files at a time.")
        payload: list[tuple[str, bytes]] = []
        for upload in files:
            # D12-09: one byte over the limit is enough for validation to reject the file.
            content = await upload.read(c.settings.max_pdf_size_bytes + 1)
            payload.append((upload.filename or "upload.pdf", content))
        # D12-01: keep the event loop free while extracting and indexing.
        return await run_in_threadpool(process_upload, c, payload, auto_index)

    def process_upload(c: AppContainer, payload: list[tuple[str, bytes]], auto_index: bool) -> BatchUploadResponse:
        with upload_lock:  # one at a time: PyMuPDF is not thread safe
            return index_upload(c, payload, auto_index)

    def index_upload(c: AppContainer, payload: list[tuple[str, bytes]], auto_index: bool) -> BatchUploadResponse:
        batch = c.doc_service.upload_pdfs(payload)
        items: list[UploadItemResponse] = []
        for item in batch.results:
            indexed_count = 0
            if item.success and item.document is not None and auto_index and not item.is_duplicate:
                try:
                    idx_res = c.search_service.index_document(item.document.id)
                    indexed_count = idx_res.indexed_count
                except Exception as exc:
                    # index_document has already recorded index_state='index_failed' (F8).
                    logger.warning("Auto-indexing failed for '%s': %s", item.document.id, exc)
            current = c.doc_repo.get_by_id(item.document.id) if item.document else None
            items.append(
                UploadItemResponse(
                    filename=item.filename,
                    success=item.success,
                    is_duplicate=item.is_duplicate,
                    indexed_chunks=indexed_count,
                    duplicate_kind=item.duplicate_kind,
                    possible_duplicate_of=item.possible_duplicate_of,
                    index_state=current.index_state if current else None,
                    index_error=current.index_error if current else None,
                    document=_to_doc_response(current or item.document) if item.document else None,
                    error=item.error,
                )
            )
        return BatchUploadResponse(
            succeeded_count=batch.succeeded_count,
            failed_count=batch.failed_count,
            duplicate_count=batch.duplicate_count,
            results=items,
        )

    @app.get("/quarantine")
    def list_quarantine() -> dict:
        q = app.state.container.doc_service.quarantine
        entries = q.list() if q else []
        return {
            "entries": [{k: v for k, v in asdict(e).items() if k != "sha256"} for e in entries],
            "used_bytes": sum(e.size_bytes for e in entries),
            "max_bytes": q.max_bytes if q else 0,
            "max_files": q.max_files if q else 0,
        }

    @app.post("/quarantine/{entry_id}/retry")
    def retry_quarantined(entry_id: str) -> dict:
        c: AppContainer = app.state.container
        with upload_lock:
            try:
                result = c.doc_service.retry_quarantined(entry_id)
            except DocumentNotFoundError:
                raise
            except DocumentError as exc:
                return {"status": "rejected", "message": str(exc)}
            if result.duplicate_kind == "content":
                return {
                    "status": "duplicate",
                    "message": "Same text as an existing paper; not added. The file stays in quarantine.",
                }
            doc = result.document
            message = "Added to the library."
            if not result.is_duplicate:
                try:
                    c.search_service.index_document(doc.id)
                except Exception as exc:
                    logger.warning("Indexing after quarantine retry failed for '%s': %s", doc.id, exc)
                    message = "Added to the library, but indexing failed."
            return {"status": "restored", "message": message, "document_id": doc.id}

    @app.delete("/quarantine/{entry_id}")
    def delete_quarantined(entry_id: str) -> dict[str, str]:
        q = app.state.container.doc_service.quarantine
        with upload_lock:
            if q is None:
                raise DocumentNotFoundError("Quarantined file was not found.")
            q.delete(entry_id)
        return {"status": "deleted", "id": entry_id}

    @app.get("/documents", response_model=list[DocumentResponse])
    def list_documents() -> list[DocumentResponse]:
        c: AppContainer = app.state.container
        return [_checked_response(c, d) for d in c.doc_service.list_documents()]

    @app.get("/documents/{document_id}", response_model=DocumentResponse)
    def get_document(document_id: str) -> DocumentResponse:
        c: AppContainer = app.state.container
        return _checked_response(c, c.doc_service.get_document(document_id))

    @app.get("/documents/{document_id}/pages", response_model=list[DocumentPageResponse])
    def get_document_pages(document_id: str) -> list[DocumentPageResponse]:
        c: AppContainer = app.state.container
        pages = c.doc_service.get_document_pages(document_id)
        return [
            DocumentPageResponse(
                page_number=p.page_number,
                text=p.text,
                section_headings=p.section_headings,
                active_section=p.active_section,
            )
            for p in pages
        ]

    @app.post("/documents/{document_id}/retry", response_model=DocumentResponse)
    def retry_document(document_id: str, auto_index: bool = Query(default=True)) -> DocumentResponse:
        c: AppContainer = app.state.container
        with upload_lock:  # PyMuPDF is not thread safe
            doc = c.doc_service.retry_processing(document_id)
        if auto_index:
            try:
                c.search_service.index_document(doc.id, force=True)
            except Exception as exc:
                logger.warning("Re-indexing after retry failed for '%s': %s", doc.id, exc)
        return _to_doc_response(c.doc_repo.get_by_id(doc.id) or doc)

    @app.post("/documents/{document_id}/refresh-metadata", response_model=DocumentResponse)
    def refresh_metadata(document_id: str) -> DocumentResponse:
        """Re-read title/authors/year from the stored PDF and sync the vector metadata (F3/F4)."""
        c: AppContainer = app.state.container
        with upload_lock:  # PyMuPDF is not thread safe
            doc = c.doc_service.refresh_metadata(document_id)
        c.search_service.refresh_vector_metadata(document_id)
        return _to_doc_response(doc)

    @app.post("/documents/reindex", response_model=ReindexResponse)
    def reindex_all(force: bool = Query(default=True)) -> ReindexResponse:
        """Re-chunk and re-index every READY document (needed once after upgrading chunking rules)."""
        c: AppContainer = app.state.container
        done: list[str] = []
        failed: dict[str, str] = {}
        for doc in c.doc_service.list_documents():
            if doc.status.value != "ready":
                continue
            try:
                c.search_service.index_document(doc.id, force=force)
                done.append(doc.id)
            except Exception as exc:
                failed[doc.id] = str(exc)
        return ReindexResponse(reindexed=done, failed=failed)

    @app.delete("/documents/{document_id}")
    def delete_document(document_id: str) -> dict[str, str]:
        c: AppContainer = app.state.container
        # D14-01: vectors go first. If that fails, the paper stays listed and can be deleted again.
        with c.search_service.write_lock:
            c.doc_service.get_document(document_id)  # 404 before the vector store is touched
            c.search_service.remove_document(document_id)
            c.doc_service.delete_document(document_id)
        return {"status": "deleted", "document_id": document_id}

    @app.post("/documents/{document_id}/index", response_model=IndexResponse)
    def index_document(document_id: str, force: bool = Query(default=False)) -> IndexResponse:
        c: AppContainer = app.state.container
        res = c.search_service.index_document(document_id, force=force)
        return IndexResponse(**asdict(res))

    @app.get("/documents/{document_id}/chunks", response_model=list[ChunkResponse])
    def get_document_chunks(document_id: str) -> list[ChunkResponse]:
        c: AppContainer = app.state.container
        chunks = c.chunk_service.get_chunks(document_id)
        return [
            ChunkResponse(
                id=ch.id,
                document_id=ch.document_id,
                chunk_index=ch.chunk_index,
                text=ch.text,
                char_count=ch.char_count,
                page_start=ch.page_start,
                page_end=ch.page_end,
                section=ch.section,
            )
            for ch in chunks
        ]

    @app.post("/search", response_model=SearchResponse)
    def semantic_search(req: SearchRequest) -> SearchResponse:
        c: AppContainer = app.state.container
        outcome = c.search_service.search_with_diagnostics(
            req.query,
            top_k=req.top_k,
            document_ids=req.document_ids,
            year=req.year,
        )
        return SearchResponse(
            query=req.query,
            results=[SearchResultResponse(**asdict(hit)) for hit in outcome.results],
            warnings=outcome.warnings,
            unindexed_document_ids=outcome.unindexed_document_ids,
        )

    @app.post("/qa", response_model=QAResponse)
    def question_answering(req: QARequest) -> QAResponse:
        c: AppContainer = app.state.container
        ans = c.rag_service.answer_question(
            req.question,
            top_k=req.top_k,
            document_ids=req.document_ids,
        )
        return QAResponse(
            question=ans.question,
            answer=ans.answer,
            citations=[CitationResponse(**asdict(cit)) for cit in ans.citations],
            has_sufficient_evidence=ans.has_sufficient_evidence,
            provider=ans.provider,
            used_fallback_mode=ans.used_fallback_mode,
            warnings=ans.warnings,
            unindexed_document_ids=ans.unindexed_document_ids,
        )

    @app.post("/summaries/{document_id}", response_model=StructuredSummaryResponse)
    def summarize_document(document_id: str) -> StructuredSummaryResponse:
        c: AppContainer = app.state.container
        summary = c.rag_service.summarize_paper(document_id)
        return StructuredSummaryResponse(
            document_id=summary.document_id,
            title=summary.title,
            authors=summary.authors,
            year=summary.year,
            research_problem=summary.research_problem,
            objective=summary.objective,
            method=summary.method,
            dataset=summary.dataset,
            key_findings=summary.key_findings,
            limitations=summary.limitations,
            citations={
                k: [CitationResponse(**asdict(cit)) for cit in v]
                for k, v in summary.citations.items()
            },
            provider=summary.provider,
            warnings=summary.warnings,
        )

    @app.post("/compare", response_model=ComparisonResponse)
    def compare_documents(req: CompareRequest) -> ComparisonResponse:
        c: AppContainer = app.state.container
        comp = c.rag_service.compare_papers(req.document_ids, focus=req.focus)
        return ComparisonResponse(
            paper_ids=comp.paper_ids,
            paper_titles=comp.paper_titles,
            rows=[
                ComparisonRowResponse(
                    dimension=row.dimension,
                    values_by_paper=row.values_by_paper,
                    citations_by_paper={
                        pid: [CitationResponse(**asdict(cit)) for cit in cits]
                        for pid, cits in row.citations_by_paper.items()
                    },
                )
                for row in comp.rows
            ],
            synthesis=comp.synthesis,
            disagreements=comp.disagreements,
            provider=comp.provider,
            disagreement_status=comp.disagreement_status,
            warnings=comp.warnings,
            conflicts=[
                ConflictResponse(
                    kind=cf.kind,
                    paper_ids=cf.paper_ids,
                    description=cf.description,
                    citations=[CitationResponse(**asdict(cit)) for cit in cf.citations],
                )
                for cf in comp.conflicts
            ],
        )

    return app


def get_default_app() -> FastAPI:
    """Factory for uvicorn --factory research_assistant.api.app:get_default_app."""
    return create_app()
