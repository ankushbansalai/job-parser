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
    NORMALIZE_SYSTEM_PROMPT, NORMALIZE_SCHEMA,
    ENRICH_SYSTEM_PROMPT, ENRICH_SCHEMA,
    ATS_SYSTEM_PROMPT, ATS_SCHEMA,
)

st.set_page_config(page_title="Job Parser + ATS", page_icon="🔍")
st.title("🔍 Job Parser + ATS Scorer")
st.caption("Parse any job posting, then score your resume against it — Workday-level matching.")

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


def call_gemini(contents, schema, system, retries=4):
    from google.genai.errors import ServerError, ClientError
    import time
    for attempt in range(retries):
        try:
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
        except (ServerError, ClientError) as e:
            code = str(e)
            if attempt < retries - 1 and ("503" in code or "429" in code):
                delay = 10 if "429" in code else 5 * (attempt + 1)
                time.sleep(delay)
            else:
                raise


def run_ats_pipeline(job_data: dict, resume_text: str) -> dict:
    """3-call Workday-style pipeline: normalize → enrich → score."""

    job_skills = job_data["required_skills"] + job_data.get("nice_to_have_skills", [])

    # Call 1: normalize skills and find adjacent matches
    norm = call_gemini(
        f"Job skills:\n{json.dumps(job_skills)}\n\nResume:\n{resume_text}",
        NORMALIZE_SCHEMA,
        NORMALIZE_SYSTEM_PROMPT,
    )

    # Call 2: enrich resume with recency, work history, inferred skills
    enriched = call_gemini(
        f"Resume:\n{resume_text}",
        ENRICH_SCHEMA,
        ENRICH_SYSTEM_PROMPT,
    )

    # Call 3: score using all enriched context
    scoring_input = (
        f"Job requirements:\n{json.dumps(job_data, indent=2)}\n\n"
        f"Normalized skills analysis:\n{json.dumps(norm, indent=2)}\n\n"
        f"Enriched candidate profile:\n{json.dumps(enriched, indent=2)}"
    )
    ats = call_gemini(scoring_input, ATS_SCHEMA, ATS_SYSTEM_PROMPT)

    # Attach enriched profile so the UI can show work history
    ats["_enriched"] = enriched
    return ats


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


def score_badge(score: int) -> str:
    if score >= 75:
        return f":green[{score}]"
    elif score >= 50:
        return f":orange[{score}]"
    return f":red[{score}]"


def render_ats(ats: dict):
    score = ats["overall_score"]
    verdict = ats["verdict"]
    enriched = ats.get("_enriched", {})

    # Header
    color = "green" if score >= 75 else "orange" if score >= 50 else "red"
    st.markdown(f"## ATS Score: :{color}[{score}/100] — {verdict}")

    # Score breakdown
    c1, c2, c3 = st.columns(3)
    c1.metric("Skills fit", f"{ats['skills_score']}/100")
    c2.metric("Experience fit", f"{ats['experience_score']}/100")
    c3.metric("Seniority fit", f"{ats['seniority_score']}/100")

    st.caption(f"**Experience:** {ats['experience_summary']}")
    st.caption(f"**Seniority:** {ats['seniority_analysis']}")

    st.markdown("---")

    # Matched skills with match type + recency + evidence
    st.markdown("### Skills breakdown")
    matched = ats.get("matched_skills", [])
    if matched:
        match_icons = {"exact": "✅", "adjacent": "🔶", "inferred": "💡"}
        recency_icons = {"current": "🟢", "recent": "🟡", "stale": "🔴"}
        for m in matched:
            icon = match_icons.get(m["match_type"], "✅")
            rec = recency_icons.get(m["recency"], "")
            st.markdown(
                f"{icon} **{m['skill']}** {rec} `{m['match_type']}` — _{m['evidence']}_"
            )

    missing = ats.get("missing_skills", [])
    stale = ats.get("stale_skills", [])
    if missing or stale:
        col_miss, col_stale = st.columns(2)
        with col_miss:
            if missing:
                st.markdown("**Missing (required)**")
                for s in missing:
                    st.markdown(f"❌ {s}")
        with col_stale:
            if stale:
                st.markdown("**Stale skills (5+ yrs ago)**")
                for s in stale:
                    st.markdown(f"⚠️ {s}")

    # Keyword gaps
    if ats.get("keyword_gaps"):
        st.markdown("---")
        st.markdown("### Keyword gaps _(add these to your resume)_")
        st.markdown(" ".join(f"`{k}`" for k in ats["keyword_gaps"]))

    # Strengths & gaps
    st.markdown("---")
    col_str, col_gap = st.columns(2)
    with col_str:
        st.markdown("### Strengths")
        for s in ats.get("strengths", []):
            st.markdown(f"- {s}")
    with col_gap:
        st.markdown("### Gaps")
        for g in ats.get("gaps", []):
            st.markdown(f"- {g}")

    # Cover letter hints
    if ats.get("cover_letter_hints"):
        st.markdown("---")
        st.markdown("### Cover letter — lead with these")
        for i, hint in enumerate(ats["cover_letter_hints"], 1):
            st.markdown(f"**{i}.** {hint}")

    # Recommendation
    st.markdown("---")
    st.info(f"**Recommendation:** {ats['recommendation']}")

    # Parsed work history
    if enriched.get("work_history"):
        st.markdown("---")
        with st.expander("Parsed work history"):
            for role in enriched["work_history"]:
                end = role.get("end_year") or "Present"
                st.markdown(
                    f"**{role['title']}** at {role['company']} "
                    f"({role['start_year']}–{end})"
                )
                if role.get("skills_used"):
                    st.caption(", ".join(role["skills_used"]))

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
                st.error(f"Could not fetch ({e}). Try pasting the text directly.")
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
    st.session_state["ats_result"] = None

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
        progress = st.empty()
        progress.info("Step 1/3 — Normalizing and mapping skills...")
        try:
            ats = run_ats_pipeline.__wrapped__ if hasattr(run_ats_pipeline, "__wrapped__") else None
            # Run with progress updates
            job = st.session_state["job_data"]
            job_skills = job["required_skills"] + job.get("nice_to_have_skills", [])

            norm = call_gemini(
                f"Job skills:\n{json.dumps(job_skills)}\n\nResume:\n{resume_text}",
                NORMALIZE_SCHEMA,
                NORMALIZE_SYSTEM_PROMPT,
            )

            progress.info("Step 2/3 — Extracting work history and skill recency...")
            enriched = call_gemini(
                f"Resume:\n{resume_text}",
                ENRICH_SCHEMA,
                ENRICH_SYSTEM_PROMPT,
            )

            progress.info("Step 3/3 — Scoring fit across all dimensions...")
            scoring_input = (
                f"Job requirements:\n{json.dumps(job, indent=2)}\n\n"
                f"Normalized skills analysis:\n{json.dumps(norm, indent=2)}\n\n"
                f"Enriched candidate profile:\n{json.dumps(enriched, indent=2)}"
            )
            ats_result = call_gemini(scoring_input, ATS_SCHEMA, ATS_SYSTEM_PROMPT)
            ats_result["_enriched"] = enriched

            progress.empty()
            st.session_state["ats_result"] = ats_result

        except Exception as e:
            progress.empty()
            st.error(f"Scoring failed: {e}")

    if st.session_state.get("ats_result"):
        st.markdown("---")
        render_ats(st.session_state["ats_result"])
