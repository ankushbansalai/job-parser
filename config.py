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

# ── Call 1: Skills normalization ──────────────────────────────────────────

NORMALIZE_SYSTEM_PROMPT = (
    "You are a skills taxonomy expert. "
    "Normalize skill names to their canonical industry-standard forms "
    "(e.g. 'ReactJS' → 'React', 'k8s' → 'Kubernetes', 'Postgres' → 'PostgreSQL'). "
    "Identify adjacent/related skills — where a resume skill is a parent, child, or "
    "sibling of a required job skill (e.g. 'JavaScript' is a parent of 'React'). "
    "Be generous with adjacency — partial credit is better than missing real matches."
)

NORMALIZE_SCHEMA = {
    "type": "object",
    "properties": {
        "normalized_job_skills": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Required job skills in canonical form",
        },
        "normalized_resume_skills": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Resume skills in canonical form",
        },
        "adjacent_matches": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "job_skill": {"type": "string"},
                    "resume_skill": {"type": "string"},
                    "relationship": {
                        "type": "string",
                        "enum": ["parent", "child", "sibling", "related"],
                    },
                    "partial_credit": {
                        "type": "number",
                        "description": "0.0–1.0 — how much credit to give (1.0 = full)",
                    },
                },
                "required": ["job_skill", "resume_skill", "relationship", "partial_credit"],
            },
            "description": "Job skills the candidate doesn't have exactly but has a related skill for",
        },
    },
    "required": ["normalized_job_skills", "normalized_resume_skills", "adjacent_matches"],
}

# ── Call 2: Resume enrichment ─────────────────────────────────────────────

ENRICH_SYSTEM_PROMPT = (
    "You are an expert resume parser. "
    "Extract structured work history with dates. "
    "For each skill found, identify the most recent role it appeared in and classify recency: "
    "'current' (last 2 years), 'recent' (2–5 years ago), 'stale' (5+ years ago). "
    "Also infer skills that are strongly implied by job titles and industries "
    "even if not explicitly listed."
)

ENRICH_SCHEMA = {
    "type": "object",
    "properties": {
        "current_title": {"type": "string"},
        "career_level": {
            "type": "string",
            "enum": ["Entry", "Mid", "Senior", "Lead", "Principal", "Executive"],
        },
        "total_years_experience": {"type": "number"},
        "work_history": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "company": {"type": "string"},
                    "start_year": {"type": "integer"},
                    "end_year": {"type": "integer", "description": "null if current role"},
                    "skills_used": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["title", "company", "start_year", "skills_used"],
            },
        },
        "skill_recency": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "skill": {"type": "string"},
                    "last_used_year": {"type": "integer"},
                    "recency_bucket": {
                        "type": "string",
                        "enum": ["current", "recent", "stale"],
                    },
                    "evidence": {
                        "type": "string",
                        "description": "Specific example from resume demonstrating this skill",
                    },
                },
                "required": ["skill", "last_used_year", "recency_bucket", "evidence"],
            },
        },
        "inferred_skills": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Skills strongly implied by titles/industries but not explicitly listed",
        },
    },
    "required": [
        "current_title", "career_level", "total_years_experience",
        "work_history", "skill_recency", "inferred_skills",
    ],
}

# ── Call 3: Final ATS scoring ─────────────────────────────────────────────

ATS_SYSTEM_PROMPT = (
    "You are a senior technical recruiter using Workday-level ATS scoring. "
    "Score the candidate using the enriched profile provided — normalized skills, "
    "recency data, adjacent skill matches, and inferred skills are all pre-computed. "
    "Weight required skills 3× over nice-to-have. "
    "Penalize stale skills (5+ years) by 50%. Give partial credit for adjacent matches. "
    "Score 90+ only for exceptional fits. Be honest — a 60 is a real 60. "
    "Base every claim on specific evidence from the resume."
)

ATS_SCHEMA = {
    "type": "object",
    "properties": {
        "overall_score": {"type": "integer", "description": "Overall fit 0–100"},
        "verdict": {
            "type": "string",
            "enum": ["Strong match", "Good match", "Partial match", "Weak match"],
        },
        "skills_score": {"type": "integer", "description": "Skills fit 0–100"},
        "experience_score": {"type": "integer", "description": "Experience fit 0–100"},
        "seniority_score": {"type": "integer", "description": "Seniority alignment 0–100"},
        "matched_skills": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "skill": {"type": "string"},
                    "match_type": {
                        "type": "string",
                        "enum": ["exact", "adjacent", "inferred"],
                    },
                    "recency": {
                        "type": "string",
                        "enum": ["current", "recent", "stale"],
                    },
                    "evidence": {"type": "string"},
                },
                "required": ["skill", "match_type", "recency", "evidence"],
            },
        },
        "missing_skills": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Required skills with no match — exact, adjacent, or inferred",
        },
        "stale_skills": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Skills the candidate has but only from 5+ years ago",
        },
        "seniority_analysis": {
            "type": "string",
            "description": "How candidate's current level compares to the job's required level",
        },
        "experience_summary": {"type": "string"},
        "keyword_gaps": {
            "type": "array",
            "items": {"type": "string"},
            "description": "High-frequency JD keywords missing from the resume — add these",
        },
        "strengths": {
            "type": "array",
            "items": {"type": "string"},
            "description": "3–5 specific evidence-backed strengths",
        },
        "gaps": {
            "type": "array",
            "items": {"type": "string"},
            "description": "3–5 specific evidence-backed gaps",
        },
        "cover_letter_hints": {
            "type": "array",
            "items": {"type": "string"},
            "description": "2–3 specific things to lead with in the cover letter",
        },
        "recommendation": {
            "type": "string",
            "description": "3-sentence verdict: apply/tailor/skip, what to highlight, what to address",
        },
    },
    "required": [
        "overall_score", "verdict", "skills_score", "experience_score",
        "seniority_score", "matched_skills", "missing_skills", "stale_skills",
        "seniority_analysis", "experience_summary", "keyword_gaps",
        "strengths", "gaps", "cover_letter_hints", "recommendation",
    ],
}
