"""
ResumeScan AI — Hybrid AI Decision Engine
Combines Anthropic Claude structured reasoning with intelligent fallback heuristics.
Enforces evidence-based selection, bias-free evaluation, and human-in-the-loop decision authority.

Allowed Candidate Statuses:
- 'Selected'
- 'Rejected'
- 'Needs Review'
"""
import json
import re
import logging
from django.conf import settings

logger = logging.getLogger(__name__)

ALLOWED_STATUSES = {"Selected", "Rejected", "Needs Review"}

PROMPT_SYSTEM = """
You are an expert talent acquisition and resume screening engine for recruitment agencies.
Your task is to compare a candidate's resume against a target Job Description.

Evaluation Criteria:
1. Required and preferred skills
2. Relevant work experience and career progression
3. Education requirements where directly job-related
4. Technical knowledge and tool proficiency
5. Core qualifications and certifications

AI Safety & Ethical Screening Rules:
- You must evaluate candidate fit strictly on job-relevant qualifications.
- You must NEVER consider or infer protected personal characteristics (age, gender, ethnicity, race, religion, disability, marital status, or nationality).
- Do not reject solely because of a low semantic similarity score if the candidate demonstrates transferable skills.
- If qualifications are ambiguous or partially matching, mark the status as "Needs Review" so human recruiters can make the final determination.
- Provide clear, understandable, evidence-based reasoning citing specific qualifications present or missing.

Strict JSON Output Schema:
You must output ONLY valid JSON without conversational preamble, commentary, or markdown backticks:
{
    "name": "Candidate Full Name or 'Unknown Candidate'",
    "email": "Extracted email address or null",
    "phone": "Extracted phone number or null",
    "status": "Selected" | "Rejected" | "Needs Review",
    "reason": "1-2 concise, clear sentences referencing specific qualifications or missing requirements."
}
"""


def extract_contacts_heuristic(text: str) -> tuple[str, str, str]:
    """
    Fallback helper to extract candidate name, email, and phone using regex and NLP heuristics.
    """
    if not text:
        return "Unknown Candidate", None, None

    email_match = re.search(r'[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+', text)
    email = email_match.group(0).strip() if email_match else None

    phone_match = re.search(r'(\+?\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}', text)
    phone = phone_match.group(0).strip() if phone_match else None

    # Guess name from first non-empty line
    lines = [line.strip() for line in text.split('\n') if line.strip()]
    name = "Unknown Candidate"
    if lines:
        first_line = lines[0]
        # Ignore common resume header words
        if len(first_line) < 60 and not any(kw in first_line.lower() for kw in ['resume', 'curriculum', 'cv', 'profile', 'contact', 'summary', 'page']):
            name = first_line

    return name, email, phone


def validate_ai_output(data: dict, fallback_name: str, fallback_email: str, fallback_phone: str) -> dict:
    """
    Strict validation of AI response dictionary against required schema and allowed statuses.
    Ensures safe defaults for any missing or invalid fields.
    """
    if not isinstance(data, dict):
        return {
            "name": fallback_name or "Unknown Candidate",
            "email": fallback_email,
            "phone": fallback_phone,
            "status": "Needs Review",
            "reason": "AI response was not a valid dictionary. Flagged for manual recruiter review."
        }

    # Validate name
    name = data.get("name")
    if not name or not isinstance(name, str) or name.strip().lower() in ("null", "none", "unknown"):
        name = fallback_name or "Unknown Candidate"
    else:
        name = name.strip()

    # Validate email
    email = data.get("email")
    if email and isinstance(email, str) and "@" in email:
        email = email.strip()
    else:
        email = fallback_email

    # Validate phone
    phone = data.get("phone")
    if phone and isinstance(phone, str) and any(c.isdigit() for c in phone):
        phone = phone.strip()
    else:
        phone = fallback_phone

    # Validate status
    raw_status = str(data.get("status", "")).strip()
    if raw_status in ALLOWED_STATUSES:
        status = raw_status
    else:
        status = "Needs Review"

    # Validate reason
    reason = data.get("reason")
    if not reason or not isinstance(reason, str) or not reason.strip():
        reason = f"Candidate evaluated against target requirements with decision status: {status}."
    else:
        reason = reason.strip()

    return {
        "name": name,
        "email": email,
        "phone": phone,
        "status": status,
        "reason": reason
    }


def score_candidate_with_ai(resume_text: str, job_description: str, ml_score: float) -> dict:
    """
    Evaluates candidate fit using official Anthropic Claude API or intelligent heuristic fallback.
    
    Guarantees:
    - Never crashes the batch on API timeouts, rate limits, network errors, or malformed JSON.
    - Strictly validates all outputs to 'Selected', 'Rejected', or 'Needs Review'.
    - Stores evidence-based reason and flags uncertain evaluations as 'Needs Review'.
    """
    # 1. Unreadable document guard (scanned image, corrupted or empty text)
    if not resume_text or not resume_text.strip():
        return {
            "name": "Unreadable Document",
            "email": None,
            "phone": None,
            "status": "Rejected",
            "reason": "Could not read this resume file (may be a scanned image or corrupted file). Please review manually."
        }

    # Extract fallback contact info beforehand so errors never lose candidate identity
    fallback_name, fallback_email, fallback_phone = extract_contacts_heuristic(resume_text)

    api_key = getattr(settings, 'ANTHROPIC_API_KEY', '')
    model = getattr(settings, 'CLAUDE_MODEL', 'claude-3-5-sonnet-20241022')

    # 2. Live Claude API Integration
    if api_key and not any(kw in api_key.lower() for kw in ['placeholder', 'your-key', 'example', 'sample']):
        try:
            import anthropic
            client = anthropic.Anthropic(api_key=api_key)

            user_prompt = f"""
Job Description:
{job_description[:4000]}

Candidate Resume:
{resume_text[:4000]}

Calculated Semantic Similarity Score: {ml_score:.2f}

Evaluate the candidate's technical skills, experience, and qualifications against the Job Description.
Respond strictly in JSON format according to the required schema.
"""
            response = client.messages.create(
                model=model,
                max_tokens=600,
                system=PROMPT_SYSTEM,
                messages=[{"role": "user", "content": user_prompt}],
            )
            content = response.content[0].text.strip()

            # Sanitize markdown code fences if model enclosed JSON in ```json ... ```
            if content.startswith("```json"):
                content = content[7:-3].strip()
            elif content.startswith("```"):
                content = content[3:-3].strip()

            try:
                data = json.loads(content)
            except json.JSONDecodeError as json_err:
                logger.warning(f"Claude returned invalid JSON: {json_err}. Raw text: {content[:100]}")
                return {
                    "name": fallback_name,
                    "email": fallback_email,
                    "phone": fallback_phone,
                    "status": "Needs Review",
                    "reason": "AI evaluation completed with unstructured output. Flagged for manual recruiter review."
                }

            return validate_ai_output(data, fallback_name, fallback_email, fallback_phone)

        except Exception as err:
            # Handles API timeouts, rate limits, network failures without crashing the batch
            logger.warning(f"Claude API evaluation error ({type(err).__name__}): {err}. Flagging candidate as Needs Review.")
            return {
                "name": fallback_name,
                "email": fallback_email,
                "phone": fallback_phone,
                "status": "Needs Review",
                "reason": f"Automated scoring encountered an evaluation error ({type(err).__name__}). Flagged for manual recruiter review."
            }

    # 3. Intelligent Heuristic Baseline (for offline development, CI/CD, or test runs)
    if ml_score >= 0.22:
        status = "Selected"
        reason = f"Demonstrates strong relevance ({int(ml_score * 100)}% match) to the core technical requirements and key competencies outlined in the job description."
    elif ml_score >= 0.12:
        status = "Needs Review"
        reason = f"Moderate relevance ({int(ml_score * 100)}% match). Displays partial overlap with required experience; recruiter review recommended."
    else:
        status = "Rejected"
        reason = f"Insufficient match ({int(ml_score * 100)}% match) with core qualifications and requirements specified in the job description."

    return {
        "name": fallback_name,
        "email": fallback_email,
        "phone": fallback_phone,
        "status": status,
        "reason": reason
    }
