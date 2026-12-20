import re
import time
from datetime import datetime

import streamlit as st

from langchain_config import stream_answer
from src.ingestion.news_service import NewsError
from src.rag import citations
from src.rag.retriever import ArticleIndex
from src.services.pipeline import fetch_articles, new_record, save_record
from src.ui.theme import article_card, hero
from src.utils.logger import get_logger, log_event, q_repr

log = get_logger()
ss, cfg = st.session_state, st.session_state["cfg"]
hero("💬 Ask AI", "Ask questions about the retrieved articles · answers cite sources and admit gaps")

cur = ss["current"]
if not cur:
    st.info("No research loaded yet. Enter a topic to fetch news, then ask questions about it.")
    with st.form("quick"):
        topic = st.text_input("Topic or company", placeholder="e.g. Tata Motors")
        if st.form_submit_button("Fetch news", type="primary"):
            try:
                with st.spinner("Fetching news…"):
                    arts = fetch_articles(topic.strip(), cfg) if topic.strip() else []
                if arts:
                    save_record(new_record(topic.strip(), arts, cfg["model"]))
                    st.rerun()
                else:
                    st.warning("No articles found. Try another topic.")
            except NewsError as e:
                st.error(str(e))
    st.stop()

if ss.get("chat_for") != cur["id"]:
    ss["chat"], ss["chat_for"] = [], cur["id"]

top = st.columns([4, 2, 2])
top[0].markdown(f"**Context:** {cur['query']} · {len(cur['articles'])} articles")
k = top[1].slider("Passages used", 3, 10, 6, help="Top-ranked articles sent to the model per question.")
fresh = top[2].toggle("🔄 Fresh news",
                      help="Search fresh news for each question instead of using the loaded articles.")

SUGGESTED = ["What are the key risks mentioned?", "What is the overall tone and why?",
             "Which sources disagree with each other?", "What happened most recently?",
             "What should I research next?"]
if not ss["chat"]:
    st.write("**Suggested questions:**")
    for c, sq in zip(st.columns(len(SUGGESTED)), SUGGESTED):
        if c.button(sq, key=f"sq_{sq}", width="stretch", help=sq):
            ss["pending_q"] = sq


def render_sources(msg: dict) -> None:
    if msg.get("sources"):
        with st.expander(f"📚 Sources used ({len(msg['sources'])})"):
            for sid, a in msg["sources"]:
                st.markdown(article_card(sid, a), unsafe_allow_html=True)


for msg in ss["chat"]:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        st.caption(f"🕒 {msg.get('ts', '')}")
        if msg.get("warning"):
            st.warning(msg["warning"])
        render_sources(msg)

question = st.chat_input("Ask a question about these articles…") or ss.pop("pending_q", None)
if question:
    t0, q_ts = time.perf_counter(), datetime.now().astimezone().strftime("%H:%M:%S %Z")
    with st.chat_message("user"):
        st.markdown(question)
        st.caption(f"🕒 {q_ts}")
    with st.chat_message("assistant"):
        try:
            pool, cited, bad = cur["articles"], set(), []
            if fresh:
                with st.spinner("Searching fresh news…"):
                    pool = fetch_articles(question, cfg)
            if not pool:
                answer, sources, warn = "I found no articles to answer from. Try a different question or topic.", [], None
                st.markdown(answer)
            else:
                # Short follow-ups borrow the previous user question for retrieval.
                prev = [m["content"] for m in ss["chat"] if m["role"] == "user"]
                rq = f"{prev[-1]} {question}" if prev and len(question.split()) < 6 else question
                hits = ArticleIndex(pool).search(rq, k)
                sources = [(n + 1, pool[idx]) for n, (idx, _) in enumerate(hits)]
                # Context IDs must match the IDs shown to the user.
                context = "\n\n".join(
                    f"[S{sid}] {a['title']} | {a['source']} | {a['published_at']}\n{a['description']}\nURL: {a['url']}"
                    for sid, a in sources)
                hist = "\n".join(f"{m['role'].title()}: {m['content'][:600]}" for m in ss["chat"][-6:])
                answer = st.write_stream(stream_answer(question, hist, context, cfg["model"], cfg["temperature"]))
                cited, bad, warn = citations.check(answer, {sid for sid, _ in sources}, "S")
                sources = [(sid, a) for sid, a in sources if sid in cited] or sources
                if warn:
                    st.warning(warn.strip())
            a_ts = datetime.now().astimezone().strftime("%H:%M:%S %Z")
            msg = dict(role="assistant", content=answer, sources=sources, warning=warn, ts=a_ts)
            ss["chat"] += [dict(role="user", content=question, ts=q_ts), msg]
            log_event(log, "chat_answer", status="ok", q=q_repr(question), k=k, fresh=fresh, pool=len(pool),
                      cited=len(cited) if pool else 0, invalid=len(bad) if pool else 0, chars=len(answer),
                      dur_ms=round((time.perf_counter() - t0) * 1000))
            render_sources(msg)
        except NewsError as e:
            st.error(str(e))
        except Exception as e:
            log_event(log, "chat_answer", "warning", status="error", err=type(e).__name__, q=q_repr(question))
            st.error(f"Answer failed ({type(e).__name__}). Check GROQ_API_KEY, model name and quota.")

if ss["chat"]:
    c1, c2, _ = st.columns([1, 1, 4])
    if c1.button("🧹 Clear chat"):
        ss["chat"] = []
        st.rerun()
    transcript = "\n\n".join(f"**{m['role'].title()}** ({m.get('ts', '')}): {m['content']}" for m in ss["chat"])
    c2.download_button("⬇️ Transcript", f"# Chat: {cur['query']}\n\n{transcript}\n", "chat.md", "text/markdown")
st.markdown('<div class="disclaimer">Answers use only the listed sources and may be wrong. '
            'Not investment advice.</div>', unsafe_allow_html=True)
