"""
Layer 2+3: structural and LLM-as-judge quality tests.
Requires GEMINI_API_KEY env var.
"""
import json
import os
import time
import pytest
from google import genai
from google.api_core.exceptions import ServerError

from config import MODEL, SYSTEM_PROMPT, JOB_SCHEMA, VALID_SENIORITY, VALID_REMOTE

# Reuse the valid enum lists from config
VALID_SENIORITY = ["Entry", "Mid", "Senior", "Lead", "Principal", "Executive"]
VALID_REMOTE = ["Remote", "Hybrid", "Onsite", "Unspecified"]

api_key = os.environ.get("GEMINI_API_KEY")
if not api_key:
    pytest.skip("GEMINI_API_KEY not set", allow_module_level=True)

client = genai.Client(api_key=api_key)

# --- Fixtures: realistic job postings ---
FIXTURES = [
    {
        "id": "pm_remote",
        "posting": """
            Senior Product Manager – Growth (Remote, US)
            Acme Corp | San Francisco, CA (Remote OK)
            Salary: $160,000 – $190,000 + equity

            We're looking for a Senior PM to own our growth product surface.
            You'll work with eng, design, and data to drive activation and retention.

            Requirements:
            - 5+ years PM experience
            - Strong SQL and data analysis skills
            - Experience with A/B testing frameworks
            - Familiarity with growth loops and funnel optimization

            Nice to have:
            - Experience at a marketplace or two-sided platform
            - Python for lightweight data work
        """,
        "expect_seniority": "Senior",
        "expect_remote": "Remote",
        "must_contain_skills": ["SQL"],
    },
    {
        "id": "eng_onsite",
        "posting": """
            Staff Software Engineer – Backend
            BigCo Inc., New York, NY (Onsite)

            We need a Staff Engineer to lead our payments infrastructure.
            Compensation: $200k–$240k base.

            Must have:
            - 8+ years of backend engineering
            - Go or Java expertise
            - Distributed systems design
            - Experience with payment systems or fintech

            Preferred:
            - gRPC and Protocol Buffers
            - Kafka or similar event streaming
        """,
        "expect_seniority": "Lead",  # Staff = Lead level
        "expect_remote": "Onsite",
        "must_contain_skills": ["Go", "Java"],
    },
    {
        "id": "entry_hybrid",
        "posting": """
            Junior Data Analyst – Marketing Analytics
            Startup XYZ | Austin, TX | Hybrid (3 days/week in office)

            Great opportunity for a recent grad to break into analytics!

            Requirements:
            - Excel and basic SQL
            - Curiosity and eagerness to learn
            - Some experience with dashboards (Tableau, Looker, or similar)

            No salary listed.
        """,
        "expect_seniority": "Entry",
        "expect_remote": "Hybrid",
        "must_contain_skills": ["SQL", "Excel"],
    },
]


def _generate_with_retry(contents, config=None, retries=3):
    for attempt in range(retries):
        try:
            result = client.models.generate_content(
                model=MODEL,
                contents=contents,
                config=config or {},
            )
            return result.text.strip()
        except ServerError as e:
            if attempt < retries - 1 and "503" in str(e):
                time.sleep(5 * (attempt + 1))
            else:
                raise


def parse_job(posting):
    raw = _generate_with_retry(
        f"Job posting:\n\n{posting.strip()}",
        config={
            "system_instruction": SYSTEM_PROMPT,
            "response_mime_type": "application/json",
            "response_schema": JOB_SCHEMA,
        },
    )
    return json.loads(raw)


# --- Layer 2: Structural tests ---

@pytest.mark.parametrize("fixture", FIXTURES, ids=[f["id"] for f in FIXTURES])
def test_output_is_valid_json(fixture):
    result = parse_job(fixture["posting"])
    assert isinstance(result, dict)

@pytest.mark.parametrize("fixture", FIXTURES, ids=[f["id"] for f in FIXTURES])
def test_required_fields_present(fixture):
    result = parse_job(fixture["posting"])
    for field in ["role", "company", "location", "seniority", "remote_policy",
                  "required_skills", "nice_to_have_skills", "summary"]:
        assert field in result, f"Missing field: {field}"

@pytest.mark.parametrize("fixture", FIXTURES, ids=[f["id"] for f in FIXTURES])
def test_seniority_is_valid_enum(fixture):
    result = parse_job(fixture["posting"])
    assert result["seniority"] in VALID_SENIORITY, (
        f"Invalid seniority '{result['seniority']}'"
    )

@pytest.mark.parametrize("fixture", FIXTURES, ids=[f["id"] for f in FIXTURES])
def test_remote_policy_is_valid_enum(fixture):
    result = parse_job(fixture["posting"])
    assert result["remote_policy"] in VALID_REMOTE

@pytest.mark.parametrize("fixture", FIXTURES, ids=[f["id"] for f in FIXTURES])
def test_required_skills_is_list(fixture):
    result = parse_job(fixture["posting"])
    assert isinstance(result["required_skills"], list)
    assert len(result["required_skills"]) > 0, "required_skills should not be empty"

@pytest.mark.parametrize("fixture", FIXTURES, ids=[f["id"] for f in FIXTURES])
def test_summary_is_non_empty_string(fixture):
    result = parse_job(fixture["posting"])
    assert isinstance(result["summary"], str)
    assert len(result["summary"]) > 20

@pytest.mark.parametrize("fixture", FIXTURES, ids=[f["id"] for f in FIXTURES])
def test_remote_policy_matches_expected(fixture):
    result = parse_job(fixture["posting"])
    assert result["remote_policy"] == fixture["expect_remote"], (
        f"Expected {fixture['expect_remote']}, got {result['remote_policy']}"
    )

@pytest.mark.parametrize("fixture", FIXTURES, ids=[f["id"] for f in FIXTURES])
def test_key_skills_extracted(fixture):
    result = parse_job(fixture["posting"])
    all_skills = [s.lower() for s in result["required_skills"] + result["nice_to_have_skills"]]
    for skill in fixture["must_contain_skills"]:
        assert any(skill.lower() in s for s in all_skills), (
            f"Expected skill '{skill}' not found in extracted skills: {all_skills}"
        )
