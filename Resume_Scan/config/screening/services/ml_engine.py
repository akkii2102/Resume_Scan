"""
ResumeScan AI — Machine Learning Pre-Scoring Engine
Calculates mathematical similarity baselines and token overlap
using Scikit-Learn (TF-IDF vectorizer + Cosine Similarity).

Handles:
- Text preprocessing (lowercasing, punctuation normalization, whitespace cleanup)
- TF-IDF Vectorization of Job Description and Resume text
- Cosine Similarity computation
- Edge cases: empty text, invalid types (None/numbers), missing vocabulary, short resumes
- Normalized score guarantee: [0.00, 1.00]
"""
import re
import logging
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

logger = logging.getLogger(__name__)


def preprocess_text(text: str) -> str:
    """
    Cleans and normalizes raw text for vectorization.
    Handles non-string types, removes non-printable characters,
    normalizes whitespace and returns clean lowercase text.
    """
    if text is None:
        return ""
    if not isinstance(text, str):
        try:
            text = str(text)
        except Exception:
            return ""

    # Replace newlines, tabs, and carriage returns with spaces
    text = re.sub(r'[\r\n\t]+', ' ', text)
    # Remove non-ASCII characters or strange control codes
    text = re.sub(r'[^\x00-\x7F]+', ' ', text)
    # Condense multiple whitespaces
    text = re.sub(r'\s+', ' ', text)

    return text.strip().lower()


def compute_similarity_score(resume_text: str, job_description: str) -> float:
    """
    Computes mathematical TF-IDF Cosine Similarity between resume text and JD.
    Returns float score normalized between 0.00 and 1.00.
    
    Robust against:
    - Empty or whitespace-only inputs
    - Non-string / invalid inputs
    - Missing vocabulary (e.g. documents containing only stop words or symbols)
    - Short resumes (e.g. 1-2 words)
    """
    clean_jd = preprocess_text(job_description)
    clean_resume = preprocess_text(resume_text)

    # Empty text guard
    if not clean_jd or not clean_resume:
        return 0.0

    # Short resume / minimal content guard
    # If resume has fewer than 2 alphabetic words, return 0.0
    words = re.findall(r'[a-zA-Z]{2,}', clean_resume)
    if not words:
        return 0.0

    try:
        documents = [clean_jd, clean_resume]
        vectorizer = TfidfVectorizer(
            stop_words='english',
            lowercase=True
        )
        tfidf_matrix = vectorizer.fit_transform(documents)

        # Compute cosine similarity between JD (row 0) and Resume (row 1)
        raw_similarity = cosine_similarity(tfidf_matrix[0:1], tfidf_matrix[1:2])[0][0]

        # Clamp strictly between 0.0 and 1.0
        normalized_score = float(max(0.0, min(1.0, round(float(raw_similarity), 4))))
        return normalized_score

    except ValueError as ve:
        # Happens when vocabulary is empty (e.g., all words are in stop_words)
        logger.debug(f"TF-IDF vocabulary exception: {ve}. Returning 0.0 similarity.")
        return 0.0
    except Exception as e:
        logger.warning(f"Unexpected error in TF-IDF cosine similarity computation: {e}")
        return 0.0
