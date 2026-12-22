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
