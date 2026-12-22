import io
import json
import requests
import streamlit as st
from google import genai

try:
    from pypdf import PdfReader
except ImportError:
    PdfReader = None

from config import (
    MODEL, SYSTEM_PROMPT, JOB_SCHEMA,
    SENIORITY_COLOR, REMOTE_ICON,
    ATS_SYSTEM_PROMPT, ATS_SCHEMA,
)

st.set_page_config(page_title="Job Parser + ATS", page_icon="🔍")
st.title("🔍 Job Parser + ATS Scorer")
st.caption("Parse any job posting, then score your resume against it.")

with st.sidebar:
    st.header("Configuration")
    api_key = st.text_input("Gemini API Key", type="password")
    st.markdown("[Get a free key →](https://aistudio.google.com)")

if not api_key:
    st.info("Add your Gemini API key in the sidebar to get started.")
    st.stop()

client = genai.Client(api_key=api_key)


def fetch_from_url(url: str) -> str:
    resp = requests.get(
        f"https://r.jina.ai/{url}",
        headers={"Accept": "text/plain"},
        timeout=15,
    )
    resp.raise_for_status()
    return resp.text


def extract_pdf_text(file_bytes: bytes) -> str:
    if PdfReader is None:
        st.error("pypdf not installed. Paste your resume as text instead.")
        st.stop()
    reader = PdfReader(io.BytesIO(file_bytes))
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def call_gemini(contents, schema, system):
    result = client.models.generate_content(
        model=MODEL,
        contents=contents,
        config={
            "system_instruction": system,
            "response_mime_type": "application/json",
            "response_schema": schema,
        },
    )
    return json.loads(result.text)


def render_job(data: dict, source_url=None):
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
    with st.expander("Raw JSON"):
        st.json(data)
    st.download_button(
        "Download job JSON",
        json.dumps(data, indent=2),
        file_name="job.json",
        mime="application/json",
    )


def render_ats(ats: dict):
    score = ats["overall_score"]
    verdict = ats["verdict"]
    color = (
        "green" if score >= 75
        else "orange" if score >= 50
        else "red"
    )

    st.markdown(f"### ATS Score: :{color}[{score}/100 — {verdict}]")

    c1, c2 = st.columns(2)
    with c1:
        st.metric("Skills fit", f"{ats['skills_score']}/100")
    with c2:
        st.metric("Experience fit", f"{ats['experience_score']}/100")

    st.caption(ats["experience_summary"])
    st.markdown("---")

    col_match, col_miss = st.columns(2)
    with col_match:
        st.markdown("**Matched skills**")
        for s in ats["matched_skills"]:
            st.markdown(f"✅ {s}")
        if not ats["matched_skills"]:
            st.caption("None found")
    with col_miss:
        st.markdown("**Missing skills**")
        for s in ats["missing_skills"]:
            st.markdown(f"❌ {s}")
        if not ats["missing_skills"]:
            st.caption("None — great coverage!")

    if ats["keyword_gaps"]:
        st.markdown("**Keyword gaps** _(add these to your resume/cover letter)_")
        st.markdown(", ".join(f"`{k}`" for k in ats["keyword_gaps"]))

    st.markdown("---")
    col_str, col_gap = st.columns(2)
    with col_str:
        st.markdown("**Strengths**")
        for s in ats["strengths"]:
            st.markdown(f"- {s}")
    with col_gap:
        st.markdown("**Gaps**")
        for g in ats["gaps"]:
            st.markdown(f"- {g}")

    st.markdown("---")
    st.info(f"**Recommendation:** {ats['recommendation']}")

    with st.expander("Raw ATS JSON"):
        st.json(ats)


# ── Step 1: Parse job ──────────────────────────────────────────────────────

st.header("Step 1 — Parse job posting")
mode = st.radio("Input mode", ["Paste text", "Enter URL"], horizontal=True)

if mode == "Paste text":
    posting_input = st.text_area("Job posting", height=240,
                                 placeholder="Paste the full job description here...")
    ready = bool(posting_input.strip())
    source_url = None
else:
    url_input = st.text_input("Job posting URL",
                              placeholder="https://jobs.lever.co/company/job-id")
    posting_input = url_input
    ready = bool(url_input.strip())
    source_url = url_input.strip() if ready else None

if st.button("Parse job", type="primary", disabled=not ready):
    if mode == "Enter URL":
        with st.spinner("Fetching page..."):
            try:
                posting_text = fetch_from_url(url_input.strip())
            except requests.exceptions.HTTPError as e:
                st.error(f"Could not fetch the page ({e}). Try pasting the text directly.")
                st.stop()
            except requests.exceptions.RequestException as e:
                st.error(f"Network error: {e}")
                st.stop()
    else:
        posting_text = posting_input.strip()

    with st.spinner("Extracting structured data..."):
        job_data = call_gemini(
            f"Job posting:\n\n{posting_text}",
            JOB_SCHEMA,
            SYSTEM_PROMPT,
        )

    st.session_state["job_data"] = job_data
    st.session_state["source_url"] = source_url
    st.session_state["ats_result"] = None  # reset any prior ATS score

if "job_data" in st.session_state:
    render_job(st.session_state["job_data"], st.session_state.get("source_url"))

    # ── Step 2: ATS scoring ────────────────────────────────────────────────

    st.markdown("---")
    st.header("Step 2 — Score your resume")

    resume_tab1, resume_tab2 = st.tabs(["Upload PDF", "Paste text"])
    resume_text = None

    with resume_tab1:
        pdf_file = st.file_uploader("Upload your resume (PDF)", type=["pdf"])
        if pdf_file:
            resume_text = extract_pdf_text(pdf_file.read())

    with resume_tab2:
        pasted = st.text_area("Paste resume text", height=200,
                              placeholder="Copy-paste your resume here...")
        if pasted.strip():
            resume_text = pasted.strip()

    if st.button("Score my resume", type="primary", disabled=not resume_text):
        job = st.session_state["job_data"]
        prompt = (
            f"Job requirements:\n{json.dumps(job, indent=2)}\n\n"
            f"Candidate resume:\n{resume_text}"
        )
        with st.spinner("Scoring your fit..."):
            ats = call_gemini(prompt, ATS_SCHEMA, ATS_SYSTEM_PROMPT)
        st.session_state["ats_result"] = ats

    if st.session_state.get("ats_result"):
        st.markdown("---")
        render_ats(st.session_state["ats_result"])
