import time
from datetime import datetime

import streamlit as st

from langchain_config import stream_doc_answer
from src.rag import citations
from src.rag.documents import SUPPORTED, ChunkIndex, DocumentError, chunk_pages, extract_pages
from src.ui.theme import hero
from src.utils.logger import get_logger, log_event

log = get_logger()
ss, cfg = st.session_state, st.session_state["cfg"]
ss.setdefault("docs", {})       # name -> dict(pages, chunks, size)
ss.setdefault("doc_chat", [])
hero("📄 Documents", "Upload annual reports, filings or notes · ask questions · answers cite file and page")

up = st.file_uploader("Upload PDF, TXT or MD files (up to 15 MB each, 200 pages)", type=[e.strip(".") for e in SUPPORTED],
                      accept_multiple_files=True)
for f in up or []:
    key = f"{f.name}:{f.size}"
    if key in ss["docs"]:
        continue
    try:
        pages = extract_pages(f.getvalue(), f.name)
    except DocumentError as e:
        st.error(str(e))
        continue
    if not pages:
        st.warning(f"{f.name}: no extractable text. Scanned/image-only PDFs are not supported (no OCR).")
        continue
    chunks = chunk_pages(pages, f.name)
    ss["docs"][key] = dict(name=f.name, pages=len(pages), chunks=chunks, size=f.size)
    log_event(log, "doc_loaded", file=f.name, bytes=f.size, pages=len(pages), chunks=len(chunks))

# drop documents whose uploader entry was removed
names = {f"{f.name}:{f.size}" for f in up or []}
for k in [k for k in ss["docs"] if k not in names]:
    del ss["docs"][k]

docs = list(ss["docs"].values())
if not docs:
    st.info("Upload one or more documents to begin. Files stay in memory for this session only. "
            "When you ask a question, the most relevant passages are sent to Groq to write the answer.")
    st.stop()

all_chunks = [c for d in docs for c in d["chunks"]]
m = st.columns(3)
m[0].metric("Files", len(docs))
m[1].metric("Pages with text", sum(d["pages"] for d in docs))
m[2].metric("Searchable passages", len(all_chunks))

top = st.columns([3, 2])
k = top[1].slider("Passages used", 3, 12, 6, help="Top-ranked passages sent to the model per question.")
if top[0].button("🧹 Clear chat") and ss["doc_chat"]:
    ss["doc_chat"] = []
    st.rerun()

SUGGESTED = ["Summarize the key points", "What risks are disclosed?", "What revenue and profit figures are mentioned?",
             "What does management say about the outlook?"]
if not ss["doc_chat"]:
    st.write("**Suggested questions:**")
    for c, sq in zip(st.columns(len(SUGGESTED)), SUGGESTED):
        if c.button(sq, key=f"dsq_{sq}", width="stretch", help=sq):
            ss["pending_dq"] = sq


def render_sources(msg):
    if msg.get("sources"):
        with st.expander(f"📚 Passages used ({len(msg['sources'])})"):
            for pid, c in msg["sources"]:
                st.markdown(f"**[D{pid}] {c['doc']} · page {c['page']}**")
                st.caption(c["text"][:600] + ("…" if len(c["text"]) > 600 else ""))


for msg in ss["doc_chat"]:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        st.caption(f"🕒 {msg['ts']}")
        if msg.get("warning"):
            st.warning(msg["warning"])
        render_sources(msg)

question = st.chat_input("Ask a question about your documents…") or ss.pop("pending_dq", None)
if question:
    t0, q_ts = time.perf_counter(), datetime.now().astimezone().strftime("%H:%M:%S %Z")
    with st.chat_message("user"):
        st.markdown(question)
        st.caption(f"🕒 {q_ts}")
    with st.chat_message("assistant"):
        try:
            prev = [m_["content"] for m_ in ss["doc_chat"] if m_["role"] == "user"]
            rq = f"{prev[-1]} {question}" if prev and len(question.split()) < 6 else question
            hits = ChunkIndex(all_chunks).search(rq, k)
            sources = [(n + 1, all_chunks[i]) for n, (i, _) in enumerate(hits)]
            context = "\n\n".join(f"[D{pid}] ({c['doc']}, page {c['page']})\n{c['text']}" for pid, c in sources)
            hist = "\n".join(f"{m_['role'].title()}: {m_['content'][:600]}" for m_ in ss["doc_chat"][-6:])
            answer = st.write_stream(stream_doc_answer(question, hist, context, cfg["model"], cfg["temperature"]))
            cited, bad, warn = citations.check(answer, {pid for pid, _ in sources}, "D")
            if warn:
                st.warning(warn)
            shown = [(pid, c) for pid, c in sources if pid in cited] or sources
            msg = dict(role="assistant", content=answer, sources=shown, warning=warn,
                       ts=datetime.now().astimezone().strftime("%H:%M:%S %Z"))
            ss["doc_chat"] += [dict(role="user", content=question, ts=q_ts), msg]
            log_event(log, "doc_answer", status="ok", files=len(docs), k=k, cited=len(cited), invalid=len(bad),
                      chars=len(answer), dur_ms=round((time.perf_counter() - t0) * 1000))
            render_sources(msg)
        except Exception as e:
            log_event(log, "doc_answer", "warning", status="error", err=type(e).__name__)
            st.error(f"Answer failed ({type(e).__name__}). Check GROQ_API_KEY, model name and quota.")

st.markdown('<div class="disclaimer">Answers use only the retrieved passages and may be wrong or incomplete. '
            'Check the cited page. Not investment advice.</div>', unsafe_allow_html=True)
