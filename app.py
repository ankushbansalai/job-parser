import json
import requests
import streamlit as st
from google import genai

from config import (
    MODEL, SYSTEM_PROMPT, JOB_SCHEMA,
    SENIORITY_COLOR, REMOTE_ICON,
)

st.set_page_config(page_title="Job Parser", page_icon="🔍")
st.title("🔍 Job Posting Parser")
st.caption("Paste a job posting or drop a URL — get clean, structured data back instantly.")

with st.sidebar:
    st.header("Configuration")
    api_key = st.text_input("Gemini API Key", type="password")
    st.markdown("[Get a free key →](https://aistudio.google.com)")

if not api_key:
    st.info("Add your Gemini API key in the sidebar to get started.")
    st.stop()

client = genai.Client(api_key=api_key)


def fetch_from_url(url: str) -> str:
    """Fetch page content via Jina Reader — handles JS-rendered pages."""
    resp = requests.get(
        f"https://r.jina.ai/{url}",
        headers={"Accept": "text/plain"},
        timeout=15,
    )
    resp.raise_for_status()
    return resp.text


def render_results(data: dict, source_url: str | None = None):
    if source_url:
        st.caption(f"Fetched from: {source_url}")

    col1, col2, col3 = st.columns([3, 1, 1])
    with col1:
        st.subheader(data["role"])
        st.write(f"**{data['company']}** · {data['location']}")
    with col2:
        seniority = data["seniority"]
        st.metric("Seniority", f"{SENIORITY_COLOR.get(seniority, '')} {seniority}")
    with col3:
        policy = data["remote_policy"]
        st.metric("Work style", f"{REMOTE_ICON.get(policy, '')} {policy}")

    if data.get("salary_range"):
        st.info(f"**Compensation:** {data['salary_range']}")

    st.markdown("---")
    st.write(f"_{data['summary']}_")
    st.markdown("---")

    col_req, col_nice = st.columns(2)
    with col_req:
        st.markdown("**Required skills**")
        for skill in data["required_skills"]:
            st.markdown(f"- {skill}")
    with col_nice:
        st.markdown("**Nice to have**")
        for skill in data["nice_to_have_skills"]:
            st.markdown(f"- {skill}")
        if not data["nice_to_have_skills"]:
            st.caption("None listed")

    st.markdown("---")
    with st.expander("Raw JSON"):
        st.json(data)
    st.download_button(
        "Download JSON",
        json.dumps(data, indent=2),
        file_name="job.json",
        mime="application/json",
    )


# --- Input mode ---
mode = st.radio("Input mode", ["Paste text", "Enter URL"], horizontal=True)

if mode == "Paste text":
    posting = st.text_area(
        "Job posting",
        height=280,
        placeholder="Paste the full job description here...",
    )
    ready = bool(posting.strip())

    if st.button("Parse", type="primary", disabled=not ready):
        with st.spinner("Extracting structured data..."):
            result = client.models.generate_content(
                model=MODEL,
                contents=f"Job posting:\n\n{posting.strip()}",
                config={
                    "system_instruction": SYSTEM_PROMPT,
                    "response_mime_type": "application/json",
                    "response_schema": JOB_SCHEMA,
                },
            )
            data = json.loads(result.text)
        render_results(data)

else:
    url = st.text_input(
        "Job posting URL",
        placeholder="https://jobs.lever.co/company/job-id",
    )
    ready = bool(url.strip())

    if st.button("Fetch & Parse", type="primary", disabled=not ready):
        with st.spinner("Fetching page..."):
            try:
                page_text = fetch_from_url(url.strip())
            except requests.exceptions.HTTPError as e:
                st.error(f"Could not fetch the page ({e}). Try pasting the text directly.")
                st.stop()
            except requests.exceptions.RequestException as e:
                st.error(f"Network error: {e}")
                st.stop()

        with st.spinner("Extracting structured data..."):
            result = client.models.generate_content(
                model=MODEL,
                contents=f"Job posting:\n\n{page_text}",
                config={
                    "system_instruction": SYSTEM_PROMPT,
                    "response_mime_type": "application/json",
                    "response_schema": JOB_SCHEMA,
                },
            )
            data = json.loads(result.text)
        render_results(data, source_url=url.strip())
