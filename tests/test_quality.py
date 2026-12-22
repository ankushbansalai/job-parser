"""
Layer 2+3: structural and LLM-as-judge quality tests.
Requires GEMINI_API_KEY env var.

API calls are cached per fixture (3 total) to stay within free-tier rate limits.
"""
import json
import os
import time
import pytest
from google import genai
from google.genai.errors import ServerError, ClientError

from config import MODEL, SYSTEM_PROMPT, JOB_SCHEMA

VALID_SENIORITY = ["Entry", "Mid", "Senior", "Lead", "Principal", "Executive"]
VALID_REMOTE = ["Remote", "Hybrid", "Onsite", "Unspecified"]

api_key = os.environ.get("GEMINI_API_KEY")
if not api_key:
    pytest.skip("GEMINI_API_KEY not set", allow_module_level=True)

client = genai.Client(api_key=api_key)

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
        "expect_seniority": "Lead",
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

# Module-level cache: fixture_id -> parsed result dict
# Populated lazily on first access; each fixture calls the API exactly once.
_cache: dict[str, dict] = {}


def _generate_with_retry(contents, config=None, retries=4):
    for attempt in range(retries):
        try:
            result = client.models.generate_content(
                model=MODEL,
                contents=contents,
                config=config or {},
            )
            return result.text.strip()
        except (ServerError, ClientError) as e:
            code = str(e)
            is_retryable = "503" in code or "429" in code
            if attempt < retries - 1 and is_retryable:
                # 429: wait the suggested ~8s + buffer; 503: exponential
                delay = 10 if "429" in code else 5 * (attempt + 1)
                time.sleep(delay)
            else:
                raise


def get_parsed(fixture: dict) -> dict:
    fid = fixture["id"]
    if fid not in _cache:
        if _cache:
            time.sleep(5)  # small buffer between fixture calls
        raw = _generate_with_retry(
            f"Job posting:\n\n{fixture['posting'].strip()}",
            config={
                "system_instruction": SYSTEM_PROMPT,
                "response_mime_type": "application/json",
                "response_schema": JOB_SCHEMA,
            },
        )
        _cache[fid] = json.loads(raw)
    return _cache[fid]


# --- Layer 2: Structural tests (all read from cache — 3 API calls total) ---

@pytest.mark.parametrize("fixture", FIXTURES, ids=[f["id"] for f in FIXTURES])
def test_output_is_valid_json(fixture):
    assert isinstance(get_parsed(fixture), dict)

@pytest.mark.parametrize("fixture", FIXTURES, ids=[f["id"] for f in FIXTURES])
def test_required_fields_present(fixture):
    result = get_parsed(fixture)
    for field in ["role", "company", "location", "seniority", "remote_policy",
                  "required_skills", "nice_to_have_skills", "summary"]:
        assert field in result, f"Missing field: {field}"

@pytest.mark.parametrize("fixture", FIXTURES, ids=[f["id"] for f in FIXTURES])
def test_seniority_is_valid_enum(fixture):
    result = get_parsed(fixture)
    assert result["seniority"] in VALID_SENIORITY, (
        f"Invalid seniority '{result['seniority']}'"
    )

@pytest.mark.parametrize("fixture", FIXTURES, ids=[f["id"] for f in FIXTURES])
def test_remote_policy_is_valid_enum(fixture):
    assert get_parsed(fixture)["remote_policy"] in VALID_REMOTE

@pytest.mark.parametrize("fixture", FIXTURES, ids=[f["id"] for f in FIXTURES])
def test_required_skills_is_list(fixture):
    result = get_parsed(fixture)
    assert isinstance(result["required_skills"], list)
    assert len(result["required_skills"]) > 0, "required_skills should not be empty"

@pytest.mark.parametrize("fixture", FIXTURES, ids=[f["id"] for f in FIXTURES])
def test_summary_is_non_empty_string(fixture):
    result = get_parsed(fixture)
    assert isinstance(result["summary"], str)
    assert len(result["summary"]) > 20

@pytest.mark.parametrize("fixture", FIXTURES, ids=[f["id"] for f in FIXTURES])
def test_remote_policy_matches_expected(fixture):
    result = get_parsed(fixture)
    assert result["remote_policy"] == fixture["expect_remote"], (
        f"Expected {fixture['expect_remote']}, got {result['remote_policy']}"
    )

@pytest.mark.parametrize("fixture", FIXTURES, ids=[f["id"] for f in FIXTURES])
def test_key_skills_extracted(fixture):
    result = get_parsed(fixture)
    all_skills = [s.lower() for s in result["required_skills"] + result["nice_to_have_skills"]]
    for skill in fixture["must_contain_skills"]:
        assert any(skill.lower() in s for s in all_skills), (
            f"Expected skill '{skill}' not found in extracted skills: {all_skills}"
        )
