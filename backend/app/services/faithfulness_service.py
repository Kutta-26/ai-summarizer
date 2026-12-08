import re
import json
from typing import Optional, Dict, Any, List, Tuple
from app.core.logging_config import get_logger
from app.services.redundancy_service import (
    normalize_text_for_comparison,
    tokenize_words,
    compute_sequence_similarity,
    compute_token_overlap
)

logger = get_logger("faithfulness")

# ============================================================
# PATTERNS FOR CLAIM & FACTUAL ENTITY EXTRACTION
# ============================================================

# Number and metric patterns
PERCENTAGE_PATTERN = re.compile(r"\b\d+(?:\.\d+)?(?:\s*%|\s+percent\b)", re.IGNORECASE)
CURRENCY_PATTERN = re.compile(
    r"[\$€£¥]\s*\d+(?:,\d{3})*(?:\.\d+)?(?:\s*(?:billion|million|thousand|trillion|k|m|b))?"
    r"|\b\d+(?:,\d{3})*(?:\.\d+)?\s*(?:billion|million|thousand|trillion|USD|EUR|GBP|dollars?|cents?)\b",
    re.IGNORECASE
)
MEASUREMENT_PATTERN = re.compile(
    r"\b\d+(?:\.\d+)?\s*(?:GB|MB|KB|TB|ms|sec|seconds?|minutes?|hours?|days?|weeks?|months?|years?|kg|km|m|cm|mm|pages?|users?|requests?|tokens?|queries|records|rows|bps|kbps|mbps)\b",
    re.IGNORECASE
)
YEAR_PATTERN = re.compile(r"\b(?:19|20)\d{2}\b")
QUARTER_PATTERN = re.compile(r"\bQ[1-4]\s*(?:20\d{2}|19\d{2})?\b", re.IGNORECASE)
DATE_PATTERN = re.compile(
    r"\b(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\s+\d{1,2}(?:st|nd|rd|th)?(?:\s*,?\s*\d{4})?\b",
    re.IGNORECASE
)
NUMERIC_VALUE_PATTERN = re.compile(r"\b\d+(?:,\d{3})*(?:\.\d+)?\b")

# Common boilerplate / non-factual sentence filters
BOILERPLATE_PATTERNS = [
    re.compile(r"^(in summary|in conclusion|to summarize|overall|the following (?:table|points|bullets|summary)|below is|this document (?:outlines|describes|presents|summarizes))\b", re.IGNORECASE),
    re.compile(r"^(section \d+|part \d+|chapter \d+|summary:)\s*$", re.IGNORECASE),
]

# Common English stop words and sentence starters not to treat as entities
COMMON_WORDS = {
    "the", "a", "an", "this", "that", "these", "those", "it", "its", "they",
    "their", "them", "we", "our", "us", "you", "your", "he", "she", "his",
    "her", "in", "on", "at", "by", "for", "with", "about", "against",
    "between", "into", "through", "throughout", "during", "before", "after",
    "above", "below", "to", "from", "up", "down", "and", "but", "or", "nor",
    "so", "if", "because", "as", "until", "unless", "while", "whereas", "of",
    "furthermore", "moreover", "however", "therefore", "thus", "hence",
    "consequently", "additionally", "similarly", "likewise", "meanwhile",
    "nonetheless", "nevertheless", "otherwise", "instead", "besides", "indeed",
    "overall", "first", "second", "third", "finally", "specifically",
    "particularly", "especially", "essentially", "basically", "primarily",
    "mainly", "largely", "mostly", "generally", "typically", "usually",
    "notably", "importantly", "significantly", "initially", "originally",
    "previously", "subsequently", "eventually", "ultimately", "although",
    "though", "despite", "unlike", "beyond", "within", "without", "across",
    "among", "toward", "towards", "when", "where", "which", "what", "who",
    "whom", "whose", "whether", "since", "many", "several", "most", "some",
    "few", "all", "both", "each", "every", "either", "neither", "none",
    "any", "other", "another", "such", "certain", "various", "multiple",
    "numerous", "key", "main", "primary", "secondary", "important",
    "critical", "high", "low", "new", "old", "major", "minor", "current",
    "recent", "modern", "existing", "initial", "final", "total", "average",
    "strong", "weak", "higher", "lower", "greater", "smaller", "better",
    "worse", "system", "systems", "document", "documents", "section",
    "sections", "table", "chart", "report", "analysis", "data", "results",
    "summary", "overview", "conclusion", "findings", "metrics", "revenue",
    "sales", "profit", "growth", "cost", "costs", "price", "latency",
    "performance", "efficiency", "productivity", "adoption", "architecture",
    "infrastructure", "deployment", "platform", "service", "services",
    "feature", "features", "process", "method", "approach", "strategy",
    "solution", "model", "models", "team", "teams", "company", "companies",
    "organization", "organizations", "enterprise", "user", "users",
    "customer", "customers", "client", "clients", "project", "projects",
    "product", "products", "market", "industry", "business", "research",
    "study", "studies", "risk", "risks", "benefit", "benefits", "impact",
    "outcome", "outcomes", "change", "changes", "update", "updates",
    "issue", "issues", "problem", "problems", "trend", "trends",
    "quantum", "microservices", "comprehensive", "operating"
}

SENTENCE_STARTER_WORDS = {
    "looking", "according", "following", "using", "utilizing", "leveraging",
    "building", "creating", "developing", "expanding", "moving", "working",
    "starting", "continuing", "considering", "examining", "analyzing",
    "evaluating", "comparing", "highlighting", "noting", "showing",
    "demonstrating", "indicating", "suggesting", "explaining", "describing",
    "outlining", "presenting", "summarizing", "addressing", "supporting",
    "enabling", "requiring", "allowing", "ensuring", "maintaining",
    "improving", "increasing", "reducing", "combining", "integrating",
    "monitoring", "tracking", "measuring", "testing", "reviewing",
    "understanding", "identifying", "managing", "implementing", "adopting",
    "based", "compared", "combined", "given", "designed", "built",
    "focused", "centered", "driven", "powered", "supported", "deployed",
    "introduced", "updated", "reported", "noted", "observed", "found",
    "shown", "highlighted", "there", "here", "today", "currently",
    "recently", "already", "still", "also", "only", "even", "just",
    "now", "then", "perhaps", "maybe"
}

_SENTENCE_INITIAL_NON_ENTITY_SUFFIXES = (
    "ing", "ly", "ed", "tion", "sion", "ment", "ness", "ity",
    "ance", "ence", "ous", "ive", "able", "ible", "ful", "less"
)

# Ordinary discourse/function words that should not be treated as proper-noun entities
# when they appear as a single plain Title-Case word at the start of a sentence.
_SENTENCE_INITIAL_DISCOURSE_WORDS = {
    "together", "altogether", "collectively", "broadly", "conversely",
    "simultaneously", "historically", "traditionally", "reportedly",
    "accordingly", "additionally", "furthermore", "moreover", "meanwhile",
    "otherwise", "instead", "besides", "indeed", "nonetheless", "nevertheless",
    "around", "behind", "beneath", "beside", "except", "inside", "outside",
    "under", "upon", "despite", "unlike", "whereas", "while", "until",
    "unless", "whether", "since", "because", "although", "though",
    "next", "later", "earlier", "first", "second", "third", "finally",
    "overall", "recently", "currently", "today", "now", "then", "here", "there",
    "perhaps", "maybe", "both", "each", "every", "either", "neither",
    "many", "several", "most", "some", "few", "all", "none", "any", "such",
    "other", "another", "certain", "various", "multiple", "numerous",
}


# ============================================================
# NORMALIZATION HELPERS
# ============================================================

def normalize_number(num_str: str) -> str:
    """
    Normalizes a numerical string (stripping currency, lowercasing, converting word multipliers).
    Examples:
      '$4.2 million' -> '4.2m'
      '25%' -> '25%'
      '25 percent' -> '25%'
      '1,000' -> '1000'
    """
    if not num_str:
        return ""
    s = num_str.lower().strip()
    s = s.replace(",", "").replace("$", "").replace("€", "").replace("£", "").replace("¥", "").strip()
    s = re.sub(r"\s*percent\b", "%", s)
    s = re.sub(r"\bmillion\b", "m", s)
    s = re.sub(r"\bbillion\b", "b", s)
    s = re.sub(r"\bthousand\b", "k", s)
    s = re.sub(r"\btrillion\b", "t", s)
    s = re.sub(r"\s+", "", s)
    return s


def _is_percentage_token(num_str: str) -> bool:
    """Returns True if the numeric expression represents a percentage."""
    return "%" in normalize_number(num_str)


def match_number_in_text(num: str, text: str) -> bool:
    """
    Checks if a number/percentage/currency quantity is supported by a text passage.
    Prevents standalone numbers (e.g. '25') from falsely matching percentages ('25%').
    """
    norm_num = normalize_number(num)
    is_pct = _is_percentage_token(num)
    extracted = extract_numbers_from_text(text)
    for ext in extracted:
        if _is_percentage_token(ext) != is_pct:
            continue
        if normalize_number(ext) == norm_num:
            return True

    # Check exact substring with boundary (do not match standalone number against a percentage)
    clean_num = num.replace("$", "").replace("€", "").replace("£", "").replace("¥", "").strip()
    if is_pct:
        pct_digits = norm_num.rstrip("%")
        pattern = r"(?<![\w\.])" + re.escape(pct_digits) + r"(?:\s*%|\s+percent\b)"
    else:
        pattern = r"(?<![\w\.])" + re.escape(clean_num) + r"(?![\w\.%])(?!\s*(?:%|percent\b))"
    if re.search(pattern, text, re.IGNORECASE):
        return True

    return False


def normalize_date(date_str: str) -> str:
    """Normalizes a date/year string for comparison."""
    if not date_str:
        return ""
    return re.sub(r"\s+", " ", date_str.lower().strip())


def match_date_in_text(date_str: str, text: str) -> bool:
    """Checks if a date/quarter/year is supported by a text passage."""
    norm_d = normalize_date(date_str)
    extracted = extract_dates_from_text(text)
    for ext in extracted:
        norm_ext = normalize_date(ext)
        if norm_ext == norm_d or norm_d in norm_ext or norm_ext in norm_d:
            return True

    pattern = r"(?<!\w)" + re.escape(date_str.strip()) + r"(?!\w)"
    if re.search(pattern, text, re.IGNORECASE):
        return True

    return False


# ============================================================
# LEVEL 1: CLAIM EXTRACTION
# ============================================================

def clean_sentence_for_claim(text: str) -> str:
    """
    Strips leading markdown list markers, numbering, table pipes, and excess whitespace
    while preserving leading numbers, years, and percentages that belong to the claim.
    """
    cleaned = text.replace("\u202f", " ").replace("\u00a0", " ").replace("\u2011", "-").strip()
    if cleaned.startswith("|") and cleaned.endswith("|"):
        cells = [c.strip() for c in cleaned.split("|") if c.strip() and not set(c.strip()).issubset({"-", ":"})]
        cleaned = " — ".join(cells)
    cleaned = re.sub(r"^(?:\s*(?:#+\s+|[-*•]\s+|\d+[.)]\s+))+", "", cleaned).strip()
    cleaned = cleaned.replace("**", "").strip()
    return cleaned


def is_factual_claim(sentence: str) -> bool:
    """
    Determines if a sentence is a substantive factual claim worth verifying.
    Excludes pure headers, boilerplate intros, or trivial greetings.
    """
    if not sentence or len(sentence.strip()) < 10:
        return False
    clean = sentence.strip()
    for bp in BOILERPLATE_PATTERNS:
        if bp.search(clean):
            return False
    words = clean.split()
    if len(words) < 3:
        return False
    return True


def extract_numbers_from_text(text: str) -> List[str]:
    """
    Extracts all distinct numbers, percentages, currencies, and measurements from text.
    Tracks matched character spans so standalone numbers do not duplicate or get masked by percentages.
    """
    numbers = []
    covered_spans: List[Tuple[int, int]] = []

    def _overlaps(start: int, end: int) -> bool:
        return any(not (end <= s or start >= e) for s, e in covered_spans)

    # 1. Percentages
    for m in PERCENTAGE_PATTERN.finditer(text):
        val = m.group(0).strip()
        covered_spans.append((m.start(), m.end()))
        if val not in numbers:
            numbers.append(val)
    # 2. Currency
    for m in CURRENCY_PATTERN.finditer(text):
        val = m.group(0).strip()
        covered_spans.append((m.start(), m.end()))
        if val not in numbers:
            numbers.append(val)
    # 3. Measurements with units
    for m in MEASUREMENT_PATTERN.finditer(text):
        val = m.group(0).strip()
        covered_spans.append((m.start(), m.end()))
        if val not in numbers:
            numbers.append(val)
    # 4. Standalone numbers (integers / decimals)
    for m in NUMERIC_VALUE_PATTERN.finditer(text):
        if _overlaps(m.start(), m.end()):
            continue
        n = m.group(0).strip()
        if len(n) == 4 and (n.startswith("19") or n.startswith("20")):
            continue
        if n not in numbers:
            numbers.append(n)
    return numbers


def extract_dates_from_text(text: str) -> List[str]:
    """
    Extracts dates, years, and quarters from text.
    """
    dates = []
    for d in DATE_PATTERN.findall(text):
        if d not in dates:
            dates.append(d)
    for q in QUARTER_PATTERN.findall(text):
        if q not in dates:
            dates.append(q)
    for y in YEAR_PATTERN.findall(text):
        if y not in dates and not any(y in d for d in dates):
            dates.append(y)
    return dates


def _is_sentence_initial_position(text: str, start_idx: int) -> bool:
    """Returns True if start_idx is at the beginning of a sentence, line, or bullet."""
    prefix = text[:start_idx]
    stripped = prefix.rstrip()
    if not stripped:
        return True
    last_char = stripped[-1]
    if last_char in ".!?\n:":
        return True
    # Bullet or markdown list marker immediately preceding the token
    if re.search(r"(?:^|\n)\s*(?:[-*•]|\d+[.)])\s*$", prefix):
        return True
    return False


def _is_plain_title_case(word: str) -> bool:
    """Returns True for ordinary capitalized words (e.g. 'Looking'), False for CamelCase/acronyms/alphanumeric."""
    if not word or not word[0].isupper():
        return False
    if any(ch.isdigit() for ch in word):
        return False
    return len(word) > 1 and word[1:].islower()


def extract_entities_from_text(text: str) -> List[str]:
    """
    Lightweight, deterministic named-entity and proper-noun extractor.
    Extracts capitalized sequences and specific identifiers without heavy NLP dependencies,
    while filtering out ordinary sentence-initial words (e.g. 'Looking', 'Expanding').
    """
    non_entity_vocab = COMMON_WORDS | SENTENCE_STARTER_WORDS
    pattern = re.compile(r"\b[A-Z][a-zA-Z0-9]*(?:\s+[A-Z][a-zA-Z0-9]*)*\b")

    # Track single words that appear capitalized in non-sentence-initial positions
    mid_sentence_capitalized = set()
    raw_matches = list(pattern.finditer(text))
    for match in raw_matches:
        if not _is_sentence_initial_position(text, match.start()):
            for w in match.group(0).split():
                mid_sentence_capitalized.add(w.lower())

    entities = []
    for match in raw_matches:
        at_sentence_start = _is_sentence_initial_position(text, match.start())
        words = match.group(0).strip().split()

        # Strip leading non-entity words (e.g. "In Q3", "The CloudCorp", "Looking at Google")
        while words and words[0].lower() in non_entity_vocab:
            words.pop(0)
            at_sentence_start = False

        if not words:
            continue

        candidate = " ".join(words)
        if len(words) == 1:
            word_lower = candidate.lower()
            if word_lower in non_entity_vocab or len(candidate) < 3:
                continue
            if re.match(r"^(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec|Quarter|Q[1-4])$", candidate, re.IGNORECASE):
                continue
            if (
                at_sentence_start
                and _is_plain_title_case(candidate)
                and word_lower not in mid_sentence_capitalized
                and (
                    word_lower in _SENTENCE_INITIAL_DISCOURSE_WORDS
                    or word_lower.endswith(_SENTENCE_INITIAL_NON_ENTITY_SUFFIXES)
                )
            ):
                continue
        else:
            if all(w.lower() in non_entity_vocab for w in words):
                continue
            # If it's a date or quarter, skip from entities
            if re.search(r"\b(?:19|20)\d{2}\b", candidate) or re.search(r"\bQ[1-4]\b", candidate):
                continue
        if candidate not in entities:
            entities.append(candidate)
    return entities


def _is_section_heading(raw_line: str) -> bool:
    """
    Returns True if raw_line is a pure Markdown/structural section heading rather than a factual claim.
    Preserves bold-wrapped factual sentences that contain sentence-ending punctuation or quantitative metrics.
    """
    stripped = raw_line.strip()
    if not stripped:
        return False
    # Never skip list items or markdown table rows
    if re.match(r"^(?:[-*•]|\d+[.)])\s+", stripped):
        return False
    if stripped.startswith("|") and stripped.endswith("|"):
        return False
    # Never skip lines ending with sentence punctuation or containing quantitative metrics
    if stripped[-1] in ".!?":
        return False
    if (
        PERCENTAGE_PATTERN.search(stripped)
        or CURRENCY_PATTERN.search(stripped)
        or MEASUREMENT_PATTERN.search(stripped)
    ):
        return False

    # 1. Markdown ATX heading (e.g. "## CloudCorp Q1 2026 Snapshot")
    if re.match(r"^#{1,6}\s+\S+", stripped):
        return True
    # 2. Standalone bold heading line (e.g. "**CloudCorp Q1 2026 Snapshot**", "**Key Takeaways:**")
    if re.match(r"^\*\*[^*\n]+\*\*:?$", stripped) and len(stripped.split()) <= 10:
        return True
    # 3. Short plain colon-terminated subheading (e.g. "Key Takeaways:")
    if stripped.endswith(":") and len(stripped.split()) <= 6:
        return True
    return False


def extract_claims(summary_text: str) -> List[Dict[str, Any]]:
    """
    Extracts structured factual claims from summary text.
    Decomposes paragraphs, lists, and table rows into discrete claims,
    excluding pure section headings and boilerplate lines.
    """
    if not summary_text or not summary_text.strip():
        return []

    claims = []
    raw_lines = summary_text.splitlines()
    sentences = []

    for line in raw_lines:
        line_clean = line.strip()
        if not line_clean:
            continue
        if _is_section_heading(line_clean):
            continue
        if line_clean.startswith("|") and line_clean.endswith("|"):
            cleaned_row = clean_sentence_for_claim(line_clean)
            if is_factual_claim(cleaned_row):
                sentences.append(cleaned_row)
            continue
        parts = re.split(r"(?<=[.!?])\s+", line_clean)
        for part in parts:
            cleaned_part = clean_sentence_for_claim(part)
            if is_factual_claim(cleaned_part):
                sentences.append(cleaned_part)

    for sent in sentences:
        numbers = extract_numbers_from_text(sent)
        dates = extract_dates_from_text(sent)
        entities = extract_entities_from_text(sent)

        if numbers:
            claim_type = "quantitative"
        elif dates:
            claim_type = "date_specific"
        elif entities:
            claim_type = "entity_statement"
        else:
            claim_type = "factual"

        claims.append({
            "claim": sent,
            "type": claim_type,
            "numbers": numbers,
            "dates": dates,
            "entities": entities
        })

    return claims


# ============================================================
# LEVEL 2: SOURCE EVIDENCE MATCHING
# ============================================================

def segment_source_into_evidence_units(source_text: str) -> List[str]:
    """
    Segments source document into fine-grained sentence/clause units for candidate retrieval.
    """
    if not source_text or not source_text.strip():
        return []
    units = []
    for paragraph in source_text.splitlines():
        paragraph = paragraph.strip()
        if not paragraph:
            continue
        sents = re.split(r"(?<=[.!?])\s+", paragraph)
        for s in sents:
            s_clean = s.strip()
            if len(s_clean) >= 15:
                units.append(s_clean)
    return units if units else [source_text.strip()]


def _extract_content_tokens(text: str) -> set:
    """Extracts meaningful non-numeric, non-stopword lexical tokens for topic alignment."""
    non_content = COMMON_WORDS | SENTENCE_STARTER_WORDS
    tokens = set()
    for tok in re.findall(r"[a-zA-Z]{3,}", text.lower()):
        if tok not in non_content:
            tokens.add(tok)
    return tokens


def find_candidate_evidence(
    claim: Dict[str, Any],
    evidence_units: List[str]
) -> List[Tuple[str, float]]:
    """
    Searches source evidence units for the most relevant candidate passages supporting the claim.
    Combines token Jaccard overlap, asymmetric containment, and sequence similarity.
    Returns ranked list of (passage, similarity_score).
    """
    claim_text = claim["claim"]
    claim_numbers = set(normalize_number(n) for n in claim.get("numbers", []))
    claim_dates = set(normalize_date(d) for d in claim.get("dates", []))
    claim_entities = set(e.lower() for e in claim.get("entities", []))
    claim_content_tokens = _extract_content_tokens(claim_text)

    scored_units = []

    for unit in evidence_units:
        seq_sim = compute_sequence_similarity(claim_text, unit)
        jaccard, cont_claim, cont_unit = compute_token_overlap(claim_text, unit)

        base_sim = (0.45 * seq_sim) + (0.35 * jaccard) + (0.20 * cont_claim)
        combined_sim = base_sim

        unit_content_tokens = _extract_content_tokens(unit)
        has_topic_overlap = (
            not claim_content_tokens
            or len(claim_content_tokens.intersection(unit_content_tokens)) >= 1
        )

        # Only grant numerical/date/entity bonuses when there is contextual AND lexical topic overlap,
        # preventing unrelated passages with identical percentages/numbers from matching.
        if base_sim >= 0.15 and has_topic_overlap:
            # Numerical overlap bonus (match percentage vs percentage, non-percentage vs non-percentage)
            unit_nums_raw = extract_numbers_from_text(unit)
            unit_pcts = set(normalize_number(n) for n in unit_nums_raw if _is_percentage_token(n))
            unit_other = set(normalize_number(n) for n in unit_nums_raw if not _is_percentage_token(n))
            claim_nums_raw = claim.get("numbers", [])
            if claim_nums_raw:
                matched_count = sum(
                    1 for n in claim_nums_raw
                    if (
                        normalize_number(n) in unit_pcts
                        if _is_percentage_token(n)
                        else normalize_number(n) in unit_other
                    )
                )
                if matched_count:
                    combined_sim += 0.25 * (matched_count / len(claim_nums_raw))

            # Date overlap bonus
            unit_dates = set(normalize_date(d) for d in extract_dates_from_text(unit))
            if claim_dates:
                matching_dates = claim_dates.intersection(unit_dates)
                if matching_dates:
                    combined_sim += 0.20 * (len(matching_dates) / len(claim_dates))

            # Entity overlap bonus
            unit_entities = set(e.lower() for e in extract_entities_from_text(unit))
            if claim_entities:
                matching_entities = claim_entities.intersection(unit_entities)
                if matching_entities:
                    combined_sim += 0.15 * (len(matching_entities) / len(claim_entities))

        normalized_score = min(1.0, combined_sim)
        if normalized_score > 0.15:
            scored_units.append((unit, normalized_score))

    scored_units.sort(key=lambda x: x[1], reverse=True)
    return scored_units[:5]


# ============================================================
# LEVELS 3, 4, 5: NUMERICAL, DATE & ENTITY VALIDATION
# ============================================================

def _contextual_similarity(claim_text: str, passage_text: str) -> float:
    """Computes lexical/structural similarity excluding numeric/date bonus bias."""
    seq_sim = compute_sequence_similarity(claim_text, passage_text)
    jaccard, cont_claim, _ = compute_token_overlap(claim_text, passage_text)
    return (0.45 * seq_sim) + (0.35 * jaccard) + (0.20 * cont_claim)


def validate_numerics(
    claim_numbers: List[str],
    candidate_evidence: List[Tuple[str, float]],
    source_text: str,
    claim_text: str = ""
) -> Tuple[bool, Optional[str], Optional[str]]:
    """
    Strict numerical validation.
    Checks whether numbers in the claim are supported by contextually aligned source evidence,
    while preventing unrelated percentages/numbers elsewhere in the source from masking mismatches.
    Returns: (is_supported, reason, evidence_match)
    """
    if not claim_numbers:
        return True, None, None

    # Rank candidate evidence by pure contextual similarity when claim_text is available
    if claim_text and candidate_evidence:
        ctx_ranked = sorted(
            ((cand_text, _contextual_similarity(claim_text, cand_text)) for cand_text, _ in candidate_evidence),
            key=lambda x: x[1],
            reverse=True,
        )
    else:
        ctx_ranked = list(candidate_evidence)

    top_cand_text, top_ctx_sim = ctx_ranked[0] if ctx_ranked else (None, 0.0)

    for num in claim_numbers:
        is_pct = _is_percentage_token(num)

        # 1. If the best contextually aligned passage directly contains this number, it is supported
        if top_cand_text and match_number_in_text(num, top_cand_text):
            continue

        # 2. Check if another candidate passage supports this number, and how strong its context is
        best_num_ctx_sim = 0.0
        for cand_text, ctx_sim in ctx_ranked:
            if match_number_in_text(num, cand_text):
                best_num_ctx_sim = ctx_sim
                break

        # If the top contextually aligned passage is much stronger and contains a conflicting
        # number of the same kind (e.g. percentage vs percentage), do not let an unrelated passage validate it.
        if top_cand_text and top_ctx_sim >= 0.45 and (top_ctx_sim - best_num_ctx_sim) >= 0.15:
            for cn in extract_numbers_from_text(top_cand_text):
                if _is_percentage_token(cn) == is_pct and normalize_number(cn) != normalize_number(num):
                    return (
                        False,
                        f"Unsupported/inconsistent numerical claim: summary states '{num}', but source evidence states '{cn}'.",
                        top_cand_text
                    )

        # 3. Otherwise, accept if supported in candidate evidence or elsewhere in source text
        if best_num_ctx_sim > 0.0 or match_number_in_text(num, source_text):
            continue

        # 4. If not in source, check if reasonably aligned candidate evidence has a differing number of the same kind
        diff_number_found = None
        diff_evidence = None
        for cand_text, cand_sim in candidate_evidence:
            if cand_sim < 0.25:
                continue
            cand_numbers = extract_numbers_from_text(cand_text)
            for cn in cand_numbers:
                if _is_percentage_token(cn) == is_pct and normalize_number(cn) != normalize_number(num):
                    diff_number_found = cn
                    diff_evidence = cand_text
                    break
            if diff_number_found:
                break

        if diff_number_found:
            return (
                False,
                f"Unsupported/inconsistent numerical claim: summary states '{num}', but source evidence states '{diff_number_found}'.",
                diff_evidence
            )
        else:
            return (
                False,
                f"Unsupported numerical claim: number '{num}' is not supported by source material.",
                candidate_evidence[0][0] if candidate_evidence else None
            )

    return True, None, None


def validate_dates(
    claim_dates: List[str],
    candidate_evidence: List[Tuple[str, float]],
    source_text: str
) -> Tuple[bool, Optional[str], Optional[str]]:
    """
    Strict date and year validation.
    Checks whether dates in the claim are supported by the source evidence.
    """
    if not claim_dates:
        return True, None, None

    for date_item in claim_dates:
        if match_date_in_text(date_item, source_text):
            continue

        diff_date_found = None
        for cand_text, _ in candidate_evidence:
            cand_dates = extract_dates_from_text(cand_text)
            for cd in cand_dates:
                if normalize_date(cd) != normalize_date(date_item):
                    diff_date_found = cd
                    break
            if diff_date_found:
                break

        if diff_date_found:
            return (
                False,
                f"Unsupported date claim: summary mentions '{date_item}', but source evidence states '{diff_date_found}'.",
                candidate_evidence[0][0] if candidate_evidence else None
            )
        else:
            return (
                False,
                f"Unsupported date claim: '{date_item}' is not supported by source material.",
                candidate_evidence[0][0] if candidate_evidence else None
            )

    return True, None, None


def validate_entities(
    claim_entities: List[str],
    candidate_evidence: List[Tuple[str, float]],
    source_text: str
) -> Tuple[bool, Optional[str], Optional[str]]:
    """
    Validates important named entities and proper nouns.
    Ensures that named technologies, companies, or persons asserted in the claim exist in the source.
    """
    if not claim_entities:
        return True, None, None

    non_entity_vocab = COMMON_WORDS | SENTENCE_STARTER_WORDS
    for entity in claim_entities:
        entity_clean = entity.strip()
        if entity_clean.lower() in non_entity_vocab:
            continue
        pattern = r"(?<!\w)" + re.escape(entity_clean) + r"(?!\w)"
        if re.search(pattern, source_text, re.IGNORECASE):
            continue

        return (
            False,
            f"Unsupported entity: '{entity_clean}' does not appear in source material.",
            candidate_evidence[0][0] if candidate_evidence else None
        )

    return True, None, None


# ============================================================
# LEVEL 6: OPTIONAL BOUNDED LLM VERIFICATION
# ============================================================

def verify_claims_with_llm_batch(
    unresolved_claims: List[Dict[str, Any]],
    source_context: str
) -> List[Dict[str, Any]]:
    """
    Batches unresolved claims into a single bounded Groq LLM call.
    Uses strict prompt rules prohibiting external knowledge and hallucination.
    Falls back safely if LLM call fails, times out, or returns malformed response.
    """
    if not unresolved_claims:
        return []

    try:
        from app.services.groq_service import _call_groq_chat

        claims_prompt_list = []
        for idx, item in enumerate(unresolved_claims, start=1):
            claim_text = item["claim"]
            cand_evidence = item.get("evidence", "No direct sentence match.")
            claims_prompt_list.append(
                f"Claim {idx}:\nText: \"{claim_text}\"\nRelevant Evidence Excerpt: \"{cand_evidence}\"\n"
            )

        claims_formatted = "\n".join(claims_prompt_list)

        prompt = f"""
You are a strict faithfulness verification judge.
Determine if each generated summary claim is supported by the provided source evidence.

CRITICAL RULES:
1. Use ONLY the provided source evidence.
2. Do NOT use external or background knowledge.
3. If evidence is insufficient, return "UNCERTAIN".
4. If the claim introduces facts, entities, numbers, or dates not in the evidence, return "UNSUPPORTED".
5. If the claim is fully supported by the evidence, return "SUPPORTED".
6. If parts are supported but key details are omitted or unverified, return "PARTIALLY_SUPPORTED".
7. Preserve numerical and date precision.

CLAIMS TO VERIFY:
{claims_formatted}

SOURCE CONTEXT:
{source_context[:3000]}

Respond ONLY with a valid JSON array of objects formatted exactly as:
[
  {{
    "claim_index": 1,
    "status": "SUPPORTED" | "PARTIALLY_SUPPORTED" | "UNSUPPORTED" | "UNCERTAIN",
    "confidence": <float between 0.0 and 1.0>,
    "reason": "<concise explanation>"
  }}
]
"""

        messages = [
            {
                "role": "system",
                "content": "You are a professional faithfulness verifier. Output valid JSON array only."
            },
            {
                "role": "user",
                "content": prompt
            }
        ]

        content = _call_groq_chat(
            messages=messages,
            temperature=0.1,
            operation="faithfulness verification"
        )

        match = re.search(r"\[.*\]", content, re.DOTALL)
        if match:
            results = json.loads(match.group(0))
            if isinstance(results, list):
                mapped_results = []
                for idx, item in enumerate(unresolved_claims, start=1):
                    llm_item = next((r for r in results if r.get("claim_index") == idx), None)
                    if llm_item and llm_item.get("status") in {"SUPPORTED", "PARTIALLY_SUPPORTED", "UNSUPPORTED", "UNCERTAIN"}:
                        mapped_results.append({
                            **item,
                            "status": llm_item["status"],
                            "confidence": float(llm_item.get("confidence", 0.90)),
                            "reason": llm_item.get("reason", "Verified by LLM against source evidence.")
                        })
                    else:
                        mapped_results.append(item)
                return mapped_results

    except Exception as e:
        logger.warning(f"LLM verification call failed or bypassed, using deterministic fallback: {str(e)}")

    return unresolved_claims


# ============================================================
# DETERMINISTIC VERIFICATION ENGINE
# ============================================================

def verify_single_claim(
    claim: Dict[str, Any],
    candidate_evidence: List[Tuple[str, float]],
    source_text: str
) -> Dict[str, Any]:
    """
    Deterministically verifies an individual claim against candidate evidence and source document.
    """
    claim_text = claim["claim"]
    best_evidence = candidate_evidence[0][0] if candidate_evidence else None
    best_sim = candidate_evidence[0][1] if candidate_evidence else 0.0

    # 1. Numerical check
    num_ok, num_reason, num_ev = validate_numerics(
        claim.get("numbers", []),
        candidate_evidence,
        source_text,
        claim_text=claim_text,
    )
    if not num_ok:
        return {
            "claim": claim_text,
            "status": "UNSUPPORTED",
            "evidence": num_ev or best_evidence,
            "confidence": 0.98,
            "claim_type": claim["type"],
            "reason": num_reason
        }

    # 2. Date check
    date_ok, date_reason, date_ev = validate_dates(claim.get("dates", []), candidate_evidence, source_text)
    if not date_ok:
        return {
            "claim": claim_text,
            "status": "UNSUPPORTED",
            "evidence": date_ev or best_evidence,
            "confidence": 0.98,
            "claim_type": claim["type"],
            "reason": date_reason
        }

    # 3. Entity check
    ent_ok, ent_reason, ent_ev = validate_entities(claim.get("entities", []), candidate_evidence, source_text)
    if not ent_ok:
        return {
            "claim": claim_text,
            "status": "UNSUPPORTED",
            "evidence": ent_ev or best_evidence,
            "confidence": 0.95,
            "claim_type": claim["type"],
            "reason": ent_reason
        }

    # 4. Textual alignment & token overlap check
    if best_sim >= 0.50:
        return {
            "claim": claim_text,
            "status": "SUPPORTED",
            "evidence": best_evidence,
            "confidence": round(min(1.0, 0.70 + (best_sim * 0.30)), 2),
            "claim_type": claim["type"],
            "reason": "Directly supported by matching source passage."
        }
    elif best_sim >= 0.32:
        return {
            "claim": claim_text,
            "status": "PARTIALLY_SUPPORTED",
            "evidence": best_evidence,
            "confidence": round(best_sim, 2),
            "claim_type": claim["type"],
            "reason": "Partially supported by source context; wording differs."
        }
    elif best_sim >= 0.20:
        return {
            "claim": claim_text,
            "status": "UNCERTAIN",
            "evidence": best_evidence,
            "confidence": 0.50,
            "claim_type": claim["type"],
            "reason": "Weak contextual overlap; cannot confidently confirm or refute from source."
        }
    else:
        return {
            "claim": claim_text,
            "status": "UNSUPPORTED",
            "evidence": None,
            "confidence": 0.90,
            "claim_type": claim["type"],
            "reason": "Unsupported claim: no matching evidence found in source document."
        }


# ============================================================
# SCORING & ORCHESTRATION
# ============================================================

def calculate_faithfulness_score(verified_claims: List[Dict[str, Any]]) -> Tuple[float, str]:
    """
    Calculates explainable faithfulness score strictly bounded in [0.0, 1.0].
    Formula:
        score = (supported + 0.5 * partially_supported + 0.25 * uncertain) / total_claims
    Returns: (score, status: 'HIGH' | 'MODERATE' | 'LOW')
    """
    if not verified_claims:
        return 1.0, "HIGH"

    total = len(verified_claims)
    supported = sum(1 for c in verified_claims if c["status"] == "SUPPORTED")
    partially = sum(1 for c in verified_claims if c["status"] == "PARTIALLY_SUPPORTED")
    uncertain = sum(1 for c in verified_claims if c["status"] == "UNCERTAIN")

    weighted_points = supported + (0.50 * partially) + (0.25 * uncertain)
    raw_score = weighted_points / total
    bounded_score = max(0.0, min(1.0, round(raw_score, 2)))

    if bounded_score >= 0.80:
        status = "HIGH"
    elif bounded_score >= 0.50:
        status = "MODERATE"
    else:
        status = "LOW"

    return bounded_score, status


def check_faithfulness(
    source_text: str,
    summary_text: str,
    use_llm: bool = False
) -> Dict[str, Any]:
    """
    Main entry point for Faithfulness Checking.
    Evaluates whether the generated summary is supported by the source document.

    Pipeline:
    1. Validate inputs (empty source / summary guards).
    2. Extract substantive claims with numerical, date, and entity metadata.
    3. Retrieve candidate source evidence using deterministic overlap.
    4. Deterministically validate numbers, dates, entities, and textual overlap.
    5. Optionally resolve ambiguous/uncertain claims via batched LLM verification.
    6. Calculate explainable, bounded faithfulness score and classification.

    Returns structured dictionary conforming to FaithfulnessResult schema.
    """
    if not source_text or not source_text.strip():
        return {
            "faithfulness_score": 0.0,
            "status": "LOW",
            "claims_checked": 0,
            "supported_claims": 0,
            "partially_supported_claims": 0,
            "unsupported_claims": 0,
            "uncertain_claims": 0,
            "claims": []
        }

    if not summary_text or not summary_text.strip():
        return {
            "faithfulness_score": 1.0,
            "status": "HIGH",
            "claims_checked": 0,
            "supported_claims": 0,
            "partially_supported_claims": 0,
            "unsupported_claims": 0,
            "uncertain_claims": 0,
            "claims": []
        }

    extracted_claims = extract_claims(summary_text)

    if not extracted_claims:
        return {
            "faithfulness_score": 1.0,
            "status": "HIGH",
            "claims_checked": 0,
            "supported_claims": 0,
            "partially_supported_claims": 0,
            "unsupported_claims": 0,
            "uncertain_claims": 0,
            "claims": []
        }

    evidence_units = segment_source_into_evidence_units(source_text)

    verified_claims = []
    unresolved_claims_indices = []

    for idx, claim in enumerate(extracted_claims):
        candidate_evidence = find_candidate_evidence(claim, evidence_units)
        verified = verify_single_claim(claim, candidate_evidence, source_text)
        verified_claims.append(verified)

        if use_llm and verified["status"] in {"UNCERTAIN", "PARTIALLY_SUPPORTED"}:
            unresolved_claims_indices.append(idx)

    if use_llm and unresolved_claims_indices:
        unresolved_subset = [verified_claims[i] for i in unresolved_claims_indices]
        llm_resolved = verify_claims_with_llm_batch(unresolved_subset, source_text[:3000])
        for orig_idx, resolved_item in zip(unresolved_claims_indices, llm_resolved):
            verified_claims[orig_idx] = resolved_item

    score, status = calculate_faithfulness_score(verified_claims)

    supported_count = sum(1 for c in verified_claims if c["status"] == "SUPPORTED")
    partially_count = sum(1 for c in verified_claims if c["status"] == "PARTIALLY_SUPPORTED")
    unsupported_count = sum(1 for c in verified_claims if c["status"] == "UNSUPPORTED")
    uncertain_count = sum(1 for c in verified_claims if c["status"] == "UNCERTAIN")

    logger.info(
        f"Faithfulness check complete: score={score:.2f} ({status}), "
        f"checked={len(verified_claims)}, supported={supported_count}, unsupported={unsupported_count}"
    )

    return {
        "faithfulness_score": score,
        "status": status,
        "claims_checked": len(verified_claims),
        "supported_claims": supported_count,
        "partially_supported_claims": partially_count,
        "unsupported_claims": unsupported_count,
        "uncertain_claims": uncertain_count,
        "claims": verified_claims
    }
