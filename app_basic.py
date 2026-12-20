# Project-guide app, Task 4.2 (verbatim). Runs against the guide-compatible interface in langchain_config.py.
#   python -m streamlit run app_basic.py
# The full multi-page product is app.py.
import streamlit as st
from langchain_config import llm_chain, get_summary

st.set_page_config(
    page_title="Equity Research News Tool", layout="wide"
)
st.title("Equity Research News Tool")
st.write("Retrieve and summarize recent news using Groq.")
query = st.text_input(
    "Research Query",
    placeholder="Enter a company, industry, or market topic"
)

if st.button("Get News"):
    if query.strip():
        try:
            with st.spinner("Retrieving news articles..."):
                summaries = get_summary(query)
            if summaries:
                with st.spinner("Generating news summary..."):
                    response = llm_chain.invoke({
                        "query": query,
                        "summaries": summaries
                    })
                st.write("### News Summary")
                st.markdown(response)
                with st.expander("View Retrieved Articles"):
                    st.text(summaries)
            else:
                st.warning("No relevant news articles found.")
        except Exception:
            st.error("Unable to complete the request. Check "
                     "API keys, model availability, API limits, "
                     "and your internet connection.")
    else:
        st.warning("Please enter a research query.")
