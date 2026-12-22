MODEL = "gemini-3.5-flash-lite"

SYSTEM_PROMPT = (
    "You are an expert recruiter and job analyst. "
    "Extract structured information from the given job posting. "
    "Be precise: only include what is explicitly stated. "
    "If a field is not mentioned, use null or an empty list. "
    "For seniority, infer from title and requirements if not stated explicitly."
)

# JSON schema for Gemini's structured output
JOB_SCHEMA = {
    "type": "object",
    "properties": {
        "role": {"type": "string", "description": "Job title"},
        "company": {"type": "string", "description": "Company name"},
        "location": {"type": "string", "description": "City, state/country or 'Remote'"},
        "salary_range": {"type": "string", "description": "Salary or compensation range, null if not stated"},
        "seniority": {
            "type": "string",
            "enum": ["Entry", "Mid", "Senior", "Lead", "Principal", "Executive"],
            "description": "Seniority level inferred from title and requirements",
        },
        "remote_policy": {
            "type": "string",
            "enum": ["Remote", "Hybrid", "Onsite", "Unspecified"],
        },
        "required_skills": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Must-have technical skills and tools",
        },
        "nice_to_have_skills": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Preferred but not required skills",
        },
        "summary": {
            "type": "string",
            "description": "One sentence capturing what this role is and who it's for",
        },
    },
    "required": [
        "role", "company", "location", "seniority", "remote_policy",
        "required_skills", "nice_to_have_skills", "summary",
    ],
}

SENIORITY_COLOR = {
    "Entry": "🟢",
    "Mid": "🔵",
    "Senior": "🟡",
    "Lead": "🟠",
    "Principal": "🔴",
    "Executive": "🟣",
}

REMOTE_ICON = {
    "Remote": "🌐",
    "Hybrid": "🏢🏠",
    "Onsite": "🏢",
    "Unspecified": "❓",
}

ATS_SYSTEM_PROMPT = (
    "You are a senior technical recruiter and career coach. "
    "Compare the candidate's resume against the job requirements and score the fit. "
    "Be honest and specific — a 90+ score means the candidate is an exceptional match. "
    "Base scores on evidence in the resume, not assumptions."
)

ATS_SCHEMA = {
    "type": "object",
    "properties": {
        "overall_score": {
            "type": "integer",
            "description": "Overall fit score 0–100",
        },
        "verdict": {
            "type": "string",
            "enum": ["Strong match", "Good match", "Partial match", "Weak match"],
        },
        "skills_score": {
            "type": "integer",
            "description": "Skills fit score 0–100",
        },
        "matched_skills": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Required skills the candidate clearly has",
        },
        "missing_skills": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Required skills absent from the resume",
        },
        "experience_score": {
            "type": "integer",
            "description": "Experience level fit score 0–100",
        },
        "experience_summary": {
            "type": "string",
            "description": "One sentence on how well experience level matches",
        },
        "keyword_gaps": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Important keywords from the job not present in the resume",
        },
        "strengths": {
            "type": "array",
            "items": {"type": "string"},
            "description": "2–4 specific reasons the candidate is a strong fit",
        },
        "gaps": {
            "type": "array",
            "items": {"type": "string"},
            "description": "2–4 specific gaps or weaknesses relative to this role",
        },
        "recommendation": {
            "type": "string",
            "description": "2–3 sentence actionable advice: apply, tailor first, or skip — and what to highlight",
        },
    },
    "required": [
        "overall_score", "verdict", "skills_score", "matched_skills",
        "missing_skills", "experience_score", "experience_summary",
        "keyword_gaps", "strengths", "gaps", "recommendation",
    ],
}
