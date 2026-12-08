# Post-Deployment Faithfulness Hardening Report — AI Summarizer

**Status:** **FIXED & VALIDATED LOCALLY (NOT COMMITTED / PUSHED / DEPLOYED)**  
**Date:** 2026-12-08  
**Baseline Commit (`HEAD`):** `20a9d79a99aadffaef322711c7aa62497ab78dde` (`main`)

---

## 1. Root Causes & Fixes Implemented

### Priority 1 — Restore Numerical Contradiction Detection Alongside Unit Normalization
- **Audit Regression Discovered:** Moving `MEASUREMENT_PATTERN` ahead of `count_noun_pattern` in `extract_structured_numbers()` ([contradiction_service.py](file:///d:/AI%20-%20Summarizer/backend/app/services/contradiction_service.py)) caused unit-bearing quantities inside `MEASUREMENT_PATTERN` (e.g., `120 users`, `140 milliseconds`, `10 gigabytes`, `four hours`) to be classified as `"type": "measurement"`, while `detect_numerical_conflict()` only handled `"currency"`, `c_unit` (`"counted_noun"`), and `"standalone"`. As a result, contradictory values on measurement/counted-noun units silently returned `CLEAN`. Also, bare uppercase `"4.2 M"` (without `$`) needed protection from matching length `"m"` (`meter`).
- **Fixes Applied:**
  1. Added `parse_measurement_unit()` in [faithfulness_service.py](file:///d:/AI%20-%20Summarizer/backend/app/services/faithfulness_service.py) and populated `"unit"` on `"measurement"` items in `extract_structured_numbers()` so `"120 users"` (`"user"`), `"140 milliseconds"`/`"190 ms"` (`"ms"`), `"10 gigabytes"`/`"20 GB"` (`"gb"`), and `"four hours"`/`"six hours"` (`"hr"`) share canonical units cleanly.
  2. Extended `detect_numerical_conflict()` in [contradiction_service.py](file:///d:/AI%20-%20Summarizer/backend/app/services/contradiction_service.py#L425-L445) to compare matching `c_unit` values across both `"counted_noun"` and `"measurement"` items (with a `>= 0.25` non-measurement token overlap guard for measurements), flagging conflicting values with equal/equivalent units while refusing to conflate differing units (`"140 milliseconds"` -> `unit="ms"` vs `"140 seconds"` -> `unit="sec"`).
  3. Restricted single-letter `"m"` (meter) matching in `MEASUREMENT_PATTERN`, `parse_measurement_unit()`, and `normalize_number()` to lowercase `"m"`, preserving `$4.2 M` -> `'4.2m'` (currency) and preventing bare `"4.2 M"` from normalizing as `'4.2meter'`.

### Priority 2 — Correct Imperative vs. Declarative Classification & Fabrication Screening
- **Root Cause:** The initial `_is_imperative_recommendation()` rejected too few declarative patterns (`Focus on reliability drove revenue growth of 15%.`, `Increase in latency hurt uptime by 12%.`, `Continue programs raised churn by 10%.`, `Leverage strategies drove revenue down by 15%.`), and completely omitting imperatives from verification allowed fabricated entities/metrics inside recommendations (e.g., `Use OrionSystems across all regional clusters.`, `Allocate $500 million to OrionSystems immediately.`) to bypass verification. Separately, `-ed` adjectives inside infinitive purpose phrases (`to upsell advanced enterprise services`) needed to be distinguished from finite verbs.
- **Fixes Applied:**
  1. Tightened `_is_imperative_recommendation()` in [faithfulness_service.py](file:///d:/AI%20-%20Summarizer/backend/app/services/faithfulness_service.py#L815-L855): treats subject followers (`of`, `in`, `into`, copulas/auxiliaries) as declarative noun-phrase heads; checks a broadened finite verb set (`_DECLARATIVE_FOLLOWUP_VERBS`) and finite `-ed` verbs (while ignoring pre-nominal modifiers inside `"to <verb> <adj-ed> <noun>"` infinitive purpose clauses). All four declarative test cases now extract and verify as factual claims.
  2. Added `include_imperatives: bool` to `extract_claims()` and `_strip_leading_imperative_entity()` (so `"Use OrionSystems..."` checks `"OrionSystems"` cleanly without gluing `"Use "`).
  3. In `check_faithfulness()` ([faithfulness_service.py](file:///d:/AI%20-%20Summarizer/backend/app/services/faithfulness_service.py#L1490-L1540)), imperative recommendations are screened against `validate_numerics()`, `validate_dates()`, and `validate_entities()`:
     - Any imperative introducing fabricated entities (`OrionSystems`), ungrounded numbers (`$500 million`), or ungrounded dates is **flagged `UNSUPPORTED` (`LOW`)**.
     - Prescriptive imperatives that pass fabrication screening (e.g., `Continue disciplined hiring.`, `Leverage the existing platform.`, grounded `114%` recommendations) are **excluded from factual claim scoring** and are **not represented as verified facts (`SUPPORTED`)**.

### Priority 3 — Bold Factual Sentence Recognition Without Hardcoded Verb Limits
- **Root Cause:** `_is_section_heading()` checked `stripped[-1]` instead of unwrapped punctuation inside `**...**` and initially relied on a closed verb list without punctuation, missing unfamiliar/base verbs in bold SVO clauses (`**OrionSystems sells CloudCorp in Europe**`, `**OrionSystems beats CloudCorp in benchmarks**`).
- **Fixes Applied:** Added `_unwrap_markdown_emphasis()`, `_has_sentence_punctuation()`, and a conservative grammatical/structural clause detector in `_has_sentence_structure()` ([faithfulness_service.py](file:///d:/AI%20-%20Summarizer/backend/app/services/faithfulness_service.py#L690-L760)) combining copula/auxiliary/finite verb signals with an SVO/SVC casing slot heuristic (detecting lowercase 3rd-person `-s`/`-es` predicate verbs and lowercase non-heading verbs bridging subjects to capitalized objects or clause complements), while keeping genuine Title-Case and noun-phrase headings (`**CloudCorp Q1 2026 Snapshot**`, `## Financial Performance Highlights`, `**Platform Reliability and Customer Engineering**`, `**Summary of the project results**`) excluded.

### Priority 4 — Equivalent Evidence Normalization (`ms`/`milliseconds`, `SLA`/`service level agreement`)
- **Fixes Applied:** Normalized canonical measurement units (`ms`/`milliseconds`, `us`/`microseconds`, `sec`/`seconds`, `hr`/`hours`, `GB`/`gigabytes`, `four hours` ↔ `4 hours`) with span-overlap guards in `extract_numbers_from_text()`, bidirectional unambiguous acronym/expansion matching (`_ACRONYM_TO_EXPANSIONS`, `_EXPANSION_TO_ACRONYMS`, `_entity_matches_text()`), and `_normalize_equivalents_for_similarity()`.

---

## 2. Modified & Untracked Files

### Modified Tracked Files
1. [contradiction_service.py](file:///d:/AI%20-%20Summarizer/backend/app/services/contradiction_service.py) — Span-tracked measurements before counted nouns, populated measurement `"unit"`, added unit-matched measurement comparison in `detect_numerical_conflict()`, and reused `_entity_matches_text()` in `detect_entity_conflict()`.
2. [faithfulness_service.py](file:///d:/AI%20-%20Summarizer/backend/app/services/faithfulness_service.py) — Heading/structural SVO detection, imperative vs. declarative separation + imperative fabrication screening, measurement/unit normalization (`parse_measurement_unit`), span guards, and unambiguous acronym equivalence.
3. [test_contradiction.py](file:///d:/AI%20-%20Summarizer/tests/test_contradiction.py) — Added `test_measurement_and_counted_noun_conflicts_with_unit_normalization` (`120 users` vs `150 users`, `140 milliseconds` vs `190 ms`, `10 gigabytes` vs `20 GB`, `four hours` vs `six hours`, `140 milliseconds` vs `140 ms` clean, `140 milliseconds` vs `140 seconds` unit isolation, employee count, `$4.2 M` vs `$4.2 million` / `$6.5 M`, bare `4.2 M` non-measurement).
4. [test_faithfulness.py](file:///d:/AI%20-%20Summarizer/tests/test_faithfulness.py) — Added tests 26–29 covering bold factual sentences (known & unfamiliar verbs, with/without punctuation/metrics/dates, plus heading negative controls), declarative action-verb starters, fabricated entities/numbers inside imperatives vs. safe imperatives, bidirectional acronym/unit positive and negative checks, and mocked executive-bullet `hierarchical_summarize`.

### Untracked Files
1. [POST_DEPLOYMENT_FAITHFULNESS_FIX_REPORT.md](file:///d:/AI%20-%20Summarizer/POST_DEPLOYMENT_FAITHFULNESS_FIX_REPORT.md) (this report)
2. `submission/ai-summarizer-submission.zip` (pre-existing, untouched)

---

## 3. Validation Results

| Check | Command | Exit Code | Result |
|---|---|---|---|
| 1. Focused Faithfulness Tests | `.venv\Scripts\python.exe -m pytest tests/test_faithfulness.py -v` | `0` | **29 passed, 0 failed** (`1.96s`; 1 Starlette `TestClient` deprecation warning) |
| 2. Focused Contradiction Tests | `.venv\Scripts\python.exe -m pytest tests/test_contradiction.py -v` | `0` | **28 passed, 0 failed** (`1.74s`; 1 Starlette `TestClient` deprecation warning) |
| 3. Full Backend Pytest Suite | `.venv\Scripts\python.exe -m pytest tests/ -v` | `0` | **183 passed, 0 failed** (`29.34s`) |
| 4. CI Regression Script | `.venv\Scripts\python.exe tests/test_suite.py --ci` | `0` | **55/55 PASSED, 0 FAILED** |
| 5. Diff Hygiene | `git diff --check` | `0` | Clean (no whitespace errors) |

All added assertions check concrete behavioral outcomes (exact `claims_checked`, `supported_claims`, `unsupported_claims`, categorical `status`, conflict types/values, and failure reasons) rather than mere HTTP 200 status codes.

---

## 4. Limitations & Scope Notes

1. **Imperative recommendation semantics:** Genuine prescriptive recommendations without ungrounded entities, numbers, or dates (e.g., `Continue disciplined hiring.`, `Leverage the existing platform.`) are screened for entity/numeric/date hallucination and excluded from factual claim scoring; their advisory wording itself is **not fact-checked or reported as `SUPPORTED`**.
2. **Plural present-tense declaratives starting with imperative verbs:** Present-tense plural statements whose opening word is an imperative verb and whose verb is non-`-ed` and not in `_DECLARATIVE_FOLLOWUP_VERBS` (without `"of"`/`"in"`/`"into"` after the subject noun) could still look syntactically ambiguous without POS tagging, whereas past/regular declaratives (`Focus on reliability drove...`, `Increase in latency hurt...`, `Continue programs raised...`, `Leverage strategies drove...`) are handled cleanly.
3. **Same-scale unit normalization:** Units normalize within matching scales (`ms` ↔ `milliseconds`, `GB` ↔ `gigabytes`, `sec` ↔ `seconds`, `four hours` ↔ `4 hours`); cross-scale arithmetic conversions (`1.5 seconds` vs `1500 ms`) and paraphrased temporal spans (`"compared to Q1 2025"` vs `YoY`) remain intentionally unmerged.
4. **Local-only state:** Baseline commit `20a9d79a99aadffaef322711c7aa62497ab78dde` is unchanged; no changes were committed, pushed, or deployed to Render.
