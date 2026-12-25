"""Streamlit frontend for the Research Paper Intelligence Assistant."""

from __future__ import annotations

import os
from typing import Any

import httpx
import streamlit as st
from dotenv import load_dotenv

from research_assistant.ui.auth import require_login
from research_assistant.ui.safe_text import md_safe

load_dotenv(override=False)

API_BASE_URL = os.getenv("API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")


def _api_request(method: str, path: str, **kwargs: Any) -> Any:
    url = f"{API_BASE_URL}{path}"
    token = os.getenv("API_TOKEN", "").strip()
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    timeout = 900.0 if path == "/documents/upload" else 120.0  # D13-05
    response = httpx.request(method, url, timeout=timeout, headers=headers, **kwargs)
    if response.status_code >= 400:
        try:
            detail = response.json().get("detail", response.text)
        except Exception:
            detail = response.text
        raise RuntimeError(f"API error ({response.status_code}): {detail}")
    return response.json()


def _format_citations(citations: list[dict[str, Any]]) -> None:
    if not citations:
        st.caption("No citations attached.")
        return
    for idx, cit in enumerate(citations, start=1):
        label = cit.get("paper_title") or cit.get("filename")
        if cit.get("filename") and cit["filename"] != label:  # CI-01: titles can be shared
            label = f"{label} · {cit['filename']}"
        p_start = cit.get("page_start")
        p_end = cit.get("page_end")
        page_str = f"p. {p_start}" if p_start == p_end else f"pp. {p_start}-{p_end}"
        section = f" | {cit['section']}" if cit.get("section") else ""
        with st.expander(md_safe(f"[{idx}] {label} ({page_str}{section})")):
            st.text(cit.get("excerpt", ""))


def main() -> None:
    st.set_page_config(
        page_title="Research Paper Intelligence Assistant",
        page_icon="📄",
        layout="wide",
    )
    st.title("Research Paper Intelligence Assistant")
    # D12-12: on narrow screens wrap the tabs instead of cutting them off. Static CSS only.
    st.html('<style>@media (max-width: 640px) { [role="tablist"] { flex-wrap: wrap; } }</style>')
    require_login()
    st.caption("Upload academic PDFs, search semantically, ask cited questions, summarize, and compare papers.")

    try:
        health = _api_request("GET", "/health")
        st.sidebar.success(
            f"Backend Connected ({health['version']})\n\n"
            f"Embeddings: `{health['embedding_provider']}`\n\n"
            f"LLM: `{health['llm_provider']}`"
        )
    except Exception as exc:
        st.sidebar.error(md_safe(f"Backend unreachable at {API_BASE_URL}: {exc}"))
        st.stop()

    try:
        documents: list[dict[str, Any]] = _api_request("GET", "/documents")
    except Exception as exc:
        st.error(md_safe(f"Could not load the library: {exc}. Check that API_TOKEN is the same for the API and the UI."))
        st.stop()
    ready_docs = [d for d in documents if d["status"] == "ready"]
    doc_labels = {
        d["id"]: f"{d['title'] or d['filename']} ({d['filename']})"
        for d in ready_docs
    }

    tab_lib, tab_search, tab_qa, tab_sum, tab_cmp = st.tabs(
        ["Library & Upload", "Semantic Search", "RAG Q&A", "Structured Summary", "Compare Papers"]
    )

    with tab_lib:
        st.subheader("Upload Research Papers (PDF)")
        for kind, message in st.session_state.pop("flash", []):
            getattr(st, kind)(message)
        uploaded_files = st.file_uploader(
            "Select one or more PDF files",
            type=["pdf"],
            accept_multiple_files=True,
            help="Maximum 50 MB per PDF file.",
            key=f"uploader_{st.session_state.get('uploader_run', 0)}",
        )
        if st.button("Upload & Index", disabled=not uploaded_files):
            files_payload = [
                ("files", (f.name, f.getvalue(), "application/pdf")) for f in uploaded_files
            ]
            with st.spinner("Uploading, extracting, chunking, and indexing..."):
                res = _api_request("POST", "/documents/upload", files=files_payload)
            flash = [("success", f"Succeeded: {res['succeeded_count']} | Duplicates: {res['duplicate_count']} | Failed: {res['failed_count']}")]
            for item in res["results"]:
                if not item["success"]:
                    flash.append(("error", md_safe(f"{item['filename']}: {item['error']}")))
                    continue
                if item.get("duplicate_kind") == "content":
                    flash.append(("info", md_safe(f"{item['filename']}: same text as an existing paper; not added again.")))
                if item.get("possible_duplicate_of"):
                    flash.append(("warning", md_safe(f"{item['filename']}: very similar to an existing paper (possible near-duplicate).")))
                if item.get("index_state") == "index_failed":
                    flash.append(("error", md_safe(f"{item['filename']}: uploaded but NOT searchable (indexing failed): {item.get('index_error')}")))
                for w in (item.get("document") or {}).get("quality_warnings", []):
                    flash.append(("warning", md_safe(f"{item['filename']}: {w}")))
            st.session_state["flash"] = flash
            st.session_state["uploader_run"] = st.session_state.get("uploader_run", 0) + 1
            st.rerun()

        st.subheader(f"Document Library ({len(documents)})")
        if not documents:
            st.info("No papers uploaded yet.")
        for doc in documents:
            col1, col2, col3 = st.columns([6, 2, 2])
            with col1:
                st.markdown(f"**{md_safe(doc['title'] or doc['filename'])}**")
                meta = f"File: {md_safe(doc['filename'])} | Status: `{doc['status']}` | Pages: {doc['page_count'] or '-'}"
                if doc.get("authors"):
                    meta += f" | Authors: {md_safe(doc['authors'])}"
                if doc.get("year"):
                    meta += f" | Year: {doc['year']}"
                meta += f" | Index: `{doc.get('index_state', 'unknown')}`"
                st.caption(meta)
                if doc.get("error_message"):
                    st.warning(md_safe(doc["error_message"]))
                for w in doc.get("quality_warnings") or []:
                    st.warning(md_safe(w))
                if doc.get("index_state") in ("index_failed", "index_missing", "index_incomplete", "not_indexed"):
                    st.error(md_safe(f"Index problem ({doc['index_state']}). {doc.get('index_error') or ''}"))
                if doc.get("possible_duplicate_of"):
                    st.warning("Possible near-duplicate of another paper in the library.")
                if doc["status"] == "ready":
                    with st.expander("Inspect extracted pages"):
                        pages = _api_request("GET", f"/documents/{doc['id']}/pages")
                        for p in pages:
                            sec = f" — *{md_safe(p['active_section'])}*" if p.get("active_section") else ""
                            st.markdown(f"**Page {p['page_number']}**{sec}")
                            st.text(p["text"][:800] + ("..." if len(p["text"]) > 800 else ""))
            with col2:
                if doc["status"] == "failed" and st.button("Retry", key=f"retry_{doc['id']}"):
                    _api_request("POST", f"/documents/{doc['id']}/retry")
                    st.rerun()
                broken = doc.get("index_state") in ("index_failed", "index_missing", "index_incomplete", "not_indexed")
                if doc["status"] == "ready" and broken and st.button("Re-index", key=f"reindex_{doc['id']}"):
                    _api_request("POST", f"/documents/{doc['id']}/index", params={"force": "true"})
                    st.rerun()
            with col3:
                if st.session_state.get("confirm_delete") != doc["id"]:
                    if st.button("Delete", key=f"del_{doc['id']}"):
                        st.session_state["confirm_delete"] = doc["id"]
                        st.rerun()
                else:
                    st.caption("Delete this paper permanently?")
                    if st.button("Yes, delete", key=f"yes_{doc['id']}"):
                        _api_request("DELETE", f"/documents/{doc['id']}")
                        del st.session_state["confirm_delete"]
                        st.rerun()
                    if st.button("Cancel", key=f"no_{doc['id']}"):
                        del st.session_state["confirm_delete"]
                        st.rerun()

        # D13-12: rejected uploads are listed apart from the library.
        quarantine = _api_request("GET", "/quarantine")
        entries = (quarantine or {}).get("entries") or []
        if entries:
            used, limit = quarantine["used_bytes"] / 1048576, quarantine["max_bytes"] / 1048576
            st.subheader(f"Quarantine ({len(entries)})")
            st.caption(
                f"Rejected uploads. Not searched or cited. Kept until you delete them. "
                f"{used:.1f} of {limit:.0f} MB used, {len(entries)} of {quarantine['max_files']} files."
            )
        for entry in entries:
            col1, col2, col3 = st.columns([6, 2, 2])
            with col1:
                st.markdown(f"**{md_safe(entry['filename'])}**")
                st.caption(md_safe(entry["reason"]))
            with col2:
                if entry["retryable"] and st.button("Retry", key=f"qretry_{entry['id']}"):
                    res = _api_request("POST", f"/quarantine/{entry['id']}/retry")
                    if res:
                        kind = "success" if res["status"] == "restored" else "warning"
                        st.session_state["flash"] = [(kind, md_safe(f"{entry['filename']}: {res['message']}"))]
                    st.rerun()
            with col3:
                if st.session_state.get("confirm_quarantine") != entry["id"]:
                    if st.button("Delete", key=f"qdel_{entry['id']}"):
                        st.session_state["confirm_quarantine"] = entry["id"]
                        st.rerun()
                else:
                    st.caption("Delete this file permanently?")
                    if st.button("Yes, delete", key=f"qyes_{entry['id']}"):
                        _api_request("DELETE", f"/quarantine/{entry['id']}")
                        del st.session_state["confirm_quarantine"]
                        st.rerun()
                    if st.button("Cancel", key=f"qno_{entry['id']}"):
                        del st.session_state["confirm_quarantine"]
                        st.rerun()

    with tab_search:
        st.subheader("Semantic Search")
        query = st.text_input("Search query", placeholder="e.g., attention mechanism evaluation metrics")
        col_a, col_b, col_c = st.columns([4, 2, 2])
        with col_a:
            selected_ids = st.multiselect(
                "Filter by papers (optional)",
                options=list(doc_labels.keys()),
                format_func=lambda did: doc_labels[did],
            )
        with col_b:
            year_filter = st.number_input("Year filter (0 = any)", min_value=0, max_value=2100, value=0)
        with col_c:
            top_k = st.slider("Top results", min_value=1, max_value=20, value=5)

        # D12-12: a text box commits only on Enter or focus loss, so the button must not be disabled.
        clicked = st.button("Search")
        if clicked and not query.strip():
            st.warning("Type a search query first.")
        if clicked and query.strip():
            payload: dict[str, Any] = {"query": query, "top_k": top_k}
            if selected_ids:
                payload["document_ids"] = selected_ids
            if year_filter > 0:
                payload["year"] = int(year_filter)
            with st.spinner("Searching..."):
                data = _api_request("POST", "/search", json=payload)
            for w in data.get("warnings", []):
                st.warning(md_safe(w))
            if not data["results"]:
                st.info("No matching passages found.")
            for hit in data["results"]:
                p_str = f"p. {hit['page_start']}" if hit["page_start"] == hit["page_end"] else f"pp. {hit['page_start']}-{hit['page_end']}"
                sec = f" | {hit['section']}" if hit.get("section") else ""
                st.markdown(f"**{md_safe(hit['title'] or hit['filename'])}** ({p_str}{md_safe(sec)}) — Score: `{hit['score']}`")
                st.text(hit["text"])
                st.divider()

    with tab_qa:
        st.subheader("Grounded RAG Question Answering")
        question = st.text_area("Ask a question about your uploaded papers")
        qa_docs = st.multiselect(
            "Restrict to specific papers (leave empty for entire library)",
            options=list(doc_labels.keys()),
            format_func=lambda did: doc_labels[did],
            key="qa_docs",
        )
        # D12-12: a text box commits only on Enter or focus loss, so the button must not be disabled.
        clicked = st.button("Ask")
        if clicked and not question.strip():
            st.warning("Type a question first.")
        if clicked and question.strip():
            payload = {"question": question, "top_k": 5}
            if qa_docs:
                payload["document_ids"] = qa_docs
            with st.spinner("Retrieving evidence and generating answer..."):
                ans = _api_request("POST", "/qa", json=payload)
            for w in ans.get("warnings", []):
                st.warning(md_safe(w))
            if not ans["has_sufficient_evidence"]:
                st.warning(md_safe(ans["answer"]))
            else:
                st.text(ans["answer"])
                st.caption(f"Provider: `{ans['provider']}` | Extractive fallback: `{ans['used_fallback_mode']}`")
                st.markdown("**Supporting Citations**")
                _format_citations(ans["citations"])

    with tab_sum:
        st.subheader("Structured Paper Summary")
        if not ready_docs:
            st.info("Upload and process at least one paper first.")
        else:
            sum_doc_id = st.selectbox(
                "Select a paper",
                options=list(doc_labels.keys()),
                format_func=lambda did: doc_labels[did],
            )
            if st.button("Generate Summary"):
                with st.spinner("Generating structured summary..."):
                    s = _api_request("POST", f"/summaries/{sum_doc_id}")
                st.markdown(f"### {md_safe(s['title'] or sum_doc_id)}")
                for w in s.get("warnings", []):
                    st.warning(md_safe(w))
                for field, label in [
                    ("research_problem", "Research Problem"),
                    ("objective", "Objective"),
                    ("method", "Method"),
                    ("dataset", "Dataset"),
                    ("key_findings", "Key Findings"),
                    ("limitations", "Limitations"),
                ]:
                    st.markdown(f"**{label}:**")
                    st.text(s[field])
                    _format_citations(s["citations"].get(field, []))

    with tab_cmp:
        st.subheader("Multi-Paper Comparison")
        if len(ready_docs) < 2:
            st.info("Upload at least two ready papers to compare.")
        else:
            cmp_ids = st.multiselect(
                "Select at least 2 papers",
                options=list(doc_labels.keys()),
                format_func=lambda did: doc_labels[did],
                key="cmp_ids",
            )
            focus = st.text_input("Optional comparison focus", placeholder="e.g., evaluation datasets")
            if st.button("Compare Papers", disabled=len(cmp_ids) < 2):
                payload = {"document_ids": cmp_ids}
                if focus.strip():
                    payload["focus"] = focus.strip()
                with st.spinner("Comparing selected papers..."):
                    comp = _api_request("POST", "/compare", json=payload)
                for w in comp.get("warnings", []):
                    st.warning(md_safe(w))
                st.markdown("**Synthesis:**")
                st.text(comp["synthesis"])
                status = comp.get("disagreement_status", "not_assessed")
                label = {"not_assessed": "not assessed", "possible_conflicts": "possible conflicts"}.get(status, status)
                st.markdown(f"**Disagreements ({md_safe(label)}):**")
                st.text(comp["disagreements"])
                table_rows = []
                for row in comp["rows"]:
                    entry = {"Dimension": row["dimension"]}
                    for pid in comp["paper_ids"]:
                        entry[md_safe(comp["paper_titles"][pid])] = md_safe(row["values_by_paper"].get(pid, "Not specified"))
                    table_rows.append(entry)
                st.table(table_rows)
                st.markdown("**Comparison Evidence & Citations**")
                for row in comp["rows"]:
                    with st.expander(md_safe(f"Citations: {row['dimension']}")):
                        for pid in comp["paper_ids"]:
                            st.markdown(f"*{md_safe(comp['paper_titles'][pid])}*")
                            _format_citations(row["citations_by_paper"].get(pid, []))


def run() -> None:
    try:
        main()
    except (RuntimeError, httpx.HTTPError) as exc:  # D12-06: no traceback in the page
        st.error(md_safe(f"The request could not be completed: {exc}"))


if __name__ == "__main__":
    run()
