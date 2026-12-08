import sys
from pathlib import Path
from unittest.mock import patch

backend_dir = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(backend_dir))

from app.services.faithfulness_service import (
    extract_claims,
    extract_numbers_from_text,
    extract_dates_from_text,
    extract_entities_from_text,
    find_candidate_evidence,
    validate_numerics,
    validate_dates,
    validate_entities,
    verify_single_claim,
    calculate_faithfulness_score,
    check_faithfulness,
    verify_claims_with_llm_batch
)
from app.schemas.summarize import HierarchicalSummaryResponse, FaithfulnessResult, FaithfulnessClaim
from app.services.groq_service import hierarchical_summarize


# 1. Empty source
def test_empty_source():
    res = check_faithfulness(source_text="", summary_text="Revenue reached $10 million in 2025.")
    assert res["faithfulness_score"] == 0.0
    assert res["status"] == "LOW"
    assert res["claims_checked"] == 0
    assert res["claims"] == []


# 2. Empty summary
def test_empty_summary():
    source = "The company reported gross revenue of $10 million in Q4 2025."
    res = check_faithfulness(source_text=source, summary_text="")
    assert res["faithfulness_score"] == 1.0
    assert res["status"] == "HIGH"
    assert res["claims_checked"] == 0
    assert res["claims"] == []


# 3. Fully faithful summary
def test_fully_faithful_summary():
    source = (
        "In Q3 2025, CloudCorp reported that operating revenue grew by 25% year-over-year "
        "to $4.2 million. The engineering team deployed the Kubernetes cluster across 3 availability zones."
    )
    summary = (
        "Operating revenue grew by 25% to $4.2 million in Q3 2025. "
        "CloudCorp deployed the Kubernetes cluster across 3 availability zones."
    )
    res = check_faithfulness(source_text=source, summary_text=summary)
    assert res["faithfulness_score"] >= 0.80
    assert res["status"] == "HIGH"
    assert res["supported_claims"] >= 2
    assert res["unsupported_claims"] == 0
    for claim in res["claims"]:
        assert claim["status"] == "SUPPORTED"
        assert claim["evidence"] is not None


# 4. Partially faithful summary
def test_partially_faithful_summary():
    source = "Revenue increased by 25% to $4.2 million in 2025. The company launched 4 new services."
    summary = (
        "Revenue increased by 25% to $4.2 million in 2025. "
        "The company expanded its global presence to 95 countries."  # Unsupported claim
    )
    res = check_faithfulness(source_text=source, summary_text=summary)
    assert 0.0 < res["faithfulness_score"] < 1.0
    assert res["claims_checked"] == 2
    assert res["supported_claims"] == 1
    assert res["unsupported_claims"] == 1


# 5. Unsupported claim
def test_unsupported_claim():
    source = "Quantum computing relies on superposition and entanglement to perform complex operations."
    summary = "The company experienced an unprecedented 80% loss due to supply chain failure."
    res = check_faithfulness(source_text=source, summary_text=summary)
    assert res["unsupported_claims"] >= 1
    assert res["supported_claims"] == 0
    assert res["faithfulness_score"] <= 0.40
    assert res["status"] == "LOW"


# 6. Incorrect number
def test_incorrect_number():
    source = "The quarterly gross revenue was $4.2 million."
    summary = "The quarterly gross revenue reached $5.2 million."
    res = check_faithfulness(source_text=source, summary_text=summary)
    assert res["unsupported_claims"] == 1
    assert res["supported_claims"] == 0
    claim_record = res["claims"][0]
    assert claim_record["status"] == "UNSUPPORTED"
    assert "numerical claim" in claim_record["reason"].lower() or "5.2" in claim_record["reason"]


# 7. Incorrect percentage
def test_incorrect_percentage():
    source = "Sales conversion increased by 25% following the UI redesign."
    summary = "Sales conversion increased by 35% following the UI redesign."
    res = check_faithfulness(source_text=source, summary_text=summary)
    assert res["unsupported_claims"] == 1
    assert res["supported_claims"] == 0
    claim_record = res["claims"][0]
    assert claim_record["status"] == "UNSUPPORTED"
    assert "numerical claim" in claim_record["reason"].lower() or "35%" in claim_record["reason"]


# 8. Incorrect date
def test_incorrect_date():
    source = "The platform successfully migrated to PostgreSQL in Q1 2025."
    summary = "The platform successfully migrated to PostgreSQL in Q1 2026."
    res = check_faithfulness(source_text=source, summary_text=summary)
    assert res["unsupported_claims"] == 1
    claim_record = res["claims"][0]
    assert claim_record["status"] == "UNSUPPORTED"
    assert "date" in claim_record["reason"].lower() or "2026" in claim_record["reason"]


# 9. Unsupported entity
def test_unsupported_entity():
    source = "Apple and Microsoft announced a partnership on developer accessibility standards."
    summary = "Netflix acquired OrionSystems to accelerate streaming infrastructure."
    res = check_faithfulness(source_text=source, summary_text=summary)
    assert res["unsupported_claims"] >= 1
    assert any("entity" in c.get("reason", "").lower() or c["status"] == "UNSUPPORTED" for c in res["claims"])


# 10. Multiple claims
def test_multiple_claims():
    source = """
    AlphaCorp launched ProductX in 2024.
    Revenue grew by 15% to $3 million.
    The customer support team resolved 99.4% of tickets within 2 hours.
    """
    summary = """
    AlphaCorp launched ProductX in 2024.
    Revenue grew by 15% to $3 million.
    The customer support team resolved 99.4% of tickets within 2 hours.
    """
    res = check_faithfulness(source_text=source, summary_text=summary)
    assert res["claims_checked"] == 3
    assert res["supported_claims"] == 3
    assert res["unsupported_claims"] == 0
    assert res["faithfulness_score"] == 1.0


# 11. Score bounded between 0 and 1
def test_score_bounded_between_0_and_1():
    test_cases = [
        ("", ""),
        ("Some source text here.", "Completely unrelated statement."),
        ("Revenue grew 10%.", "Revenue grew 10%."),
        ("A" * 500, "B" * 100),
        ("In 2020 we did X.", "In 2020 we did X. In 2021 we did Y. In 2022 we did Z.")
    ]
    for src, summ in test_cases:
        res = check_faithfulness(source_text=src, summary_text=summ)
        assert 0.0 <= res["faithfulness_score"] <= 1.0
        assert res["status"] in {"HIGH", "MODERATE", "LOW"}


# 12. No factual claims
def test_no_factual_claims():
    source = "Comprehensive system documentation discussing system overview."
    summary = "In summary.\nOverall."
    res = check_faithfulness(source_text=source, summary_text=summary)
    assert res["claims_checked"] == 0
    assert res["faithfulness_score"] == 1.0
    assert res["status"] == "HIGH"


# 13. Deterministic verification
def test_deterministic_verification():
    source = "Latency dropped by 45ms across all European data centers."
    summary = "Latency dropped by 45ms across all European data centers."
    # With use_llm=False, check that it executes 100% deterministically
    res = check_faithfulness(source_text=source, summary_text=summary, use_llm=False)
    assert res["supported_claims"] == 1
    assert res["faithfulness_score"] == 1.0


# 14. LLM fallback
def test_llm_fallback_on_error():
    source = "Microservices architecture uses distributed event streams for state synchronization."
    unresolved_claims = [{
        "claim": "The architecture utilizes event streams.",
        "type": "factual",
        "evidence": "Microservices architecture uses distributed event streams for state synchronization."
    }]

    with patch("app.services.groq_service._call_groq_chat", side_effect=RuntimeError("Groq timeout or network failure")):
        resolved = verify_claims_with_llm_batch(unresolved_claims, source)
        assert len(resolved) == 1
        # Confirms graceful degradation without raising an exception
        assert resolved[0]["claim"] == unresolved_claims[0]["claim"]


# 15. Malformed LLM response
def test_malformed_llm_response():
    source = "Document context content."
    unresolved_claims = [{
        "claim": "Some claim.",
        "type": "factual",
        "evidence": "Evidence passage."
    }]

    with patch("app.services.groq_service._call_groq_chat", return_value="Invalid non-JSON response string from LLM"):
        resolved = verify_claims_with_llm_batch(unresolved_claims, source)
        assert len(resolved) == 1
        assert resolved[0]["claim"] == unresolved_claims[0]["claim"]


# 16. Existing hierarchical summarization integration
def test_hierarchical_integration():
    source = (
        "# Section 1: Overview\n"
        "Revenue increased 20% in 2024.\n\n"
        "# Section 2: Technical Milestones\n"
        "The team migrated to Docker containers."
    )

    with patch("app.services.groq_service._call_groq_chat", return_value="Revenue increased 20% in 2024 and the team migrated to Docker containers."):
        result = hierarchical_summarize(
            text=source,
            chunk_size=1000,
            length="short",
            format="paragraph"
        )
        assert "final_summary" in result
        assert "section_summaries" in result
        assert "faithfulness" in result
        faithfulness = result["faithfulness"]
        assert faithfulness is not None
        assert 0.0 <= faithfulness["faithfulness_score"] <= 1.0
        assert faithfulness["status"] in {"HIGH", "MODERATE", "LOW"}


# 17. Backward compatibility
def test_backward_compatibility():
    # Confirm HierarchicalSummaryResponse can be constructed with or without faithfulness
    legacy_data = {
        "final_summary": "Synthesized summary.",
        "section_summaries": [
            {
                "section_index": 1,
                "summary": "Section 1 summary.",
                "importance_score": 0.8,
                "is_redundant": False
            }
        ],
        "total_sections": 1,
        "redundant_sections_count": 0
    }
    response_legacy = HierarchicalSummaryResponse(**legacy_data)
    assert response_legacy.faithfulness is None

    # With faithfulness
    modern_data = {
        **legacy_data,
        "faithfulness": {
            "faithfulness_score": 0.95,
            "status": "HIGH",
            "claims_checked": 2,
            "supported_claims": 2,
            "partially_supported_claims": 0,
            "unsupported_claims": 0,
            "uncertain_claims": 0,
            "claims": [
                {
                    "claim": "Section 1 summary.",
                    "status": "SUPPORTED",
                    "evidence": "Source text.",
                    "confidence": 0.98,
                    "claim_type": "factual",
                    "reason": "Supported"
                }
            ]
        }
    }
    response_modern = HierarchicalSummaryResponse(**modern_data)
    assert response_modern.faithfulness is not None
    assert response_modern.faithfulness.faithfulness_score == 0.95
    assert response_modern.faithfulness.status == "HIGH"


# 18. Regression: Leading numbers/percentages in bullet claims preserved
def test_leading_number_bullet_claims_preserved():
    source = "In 2025, 12 regional data centers were deployed with 24% operating margins."
    summary = "- 99 regional data centers were deployed in 2025.\n- 85% operating margins were achieved."
    res = check_faithfulness(source_text=source, summary_text=summary)
    assert res["unsupported_claims"] == 2
    assert res["supported_claims"] == 0
    assert res["status"] == "LOW"
    extracted = [c["claim"] for c in res["claims"]]
    assert "99 regional data centers were deployed in 2025." in extracted
    assert "85% operating margins were achieved." in extracted


# 19. Regression: Sentence-initial ordinary words (e.g. 'Looking') not flagged as unsupported entities
def test_sentence_initial_ordinary_words_not_flagged_as_entities():
    source = (
        "Operating revenue grew by 25% in 2025. "
        "The engineering team deployed Kubernetes across 3 availability zones."
    )
    summary = (
        "Looking ahead, operating revenue grew by 25% in 2025. "
        "Expanding infrastructure, the engineering team deployed Kubernetes across 3 availability zones."
    )
    res = check_faithfulness(source_text=source, summary_text=summary)
    assert res["unsupported_claims"] == 0
    assert res["supported_claims"] == 2
    assert res["status"] == "HIGH"
    for claim in res["claims"]:
        assert "Looking" not in (claim.get("reason") or "")
        assert "Expanding" not in (claim.get("reason") or "")


# 20. Regression: Leading connector before real entity still extracts real entity
def test_sentence_initial_connector_before_fabricated_entity_still_caught():
    source = "CloudCorp deployed Kubernetes clusters across 3 regions."
    summary = "Although OrionSystems deployed Kubernetes clusters across 3 regions."
    res = check_faithfulness(source_text=source, summary_text=summary)
    assert res["unsupported_claims"] == 1
    assert "OrionSystems" in res["claims"][0]["reason"]


# 21. Regression: Unrelated percentages are not matched across different topics or units
def test_unrelated_percentages_not_matched():
    # Case A: Summary uses percentage from an unrelated sentence while contradicting the aligned metric
    source_a = "Revenue grew by 25% in Q1. Customer churn was 12% in Q1."
    summary_a = "Revenue grew by 12% in Q1."
    res_a = check_faithfulness(source_text=source_a, summary_text=summary_a)
    assert res_a["unsupported_claims"] == 1
    assert res_a["claims"][0]["status"] == "UNSUPPORTED"
    assert "25%" in res_a["claims"][0]["reason"]

    # Case B: Unrelated sentences sharing the same percentage do not receive numerical evidence match
    source_b = "Database latency dropped by 20% after query tuning."
    summary_b = "Marketing budget increased by 20% for seasonal campaigns."
    res_b = check_faithfulness(source_text=source_b, summary_text=summary_b)
    assert res_b["supported_claims"] == 0
    assert res_b["claims"][0]["status"] in {"UNSUPPORTED", "UNCERTAIN"}

    # Case C: Standalone integer count does not match a percentage
    source_c = "System availability improved by 25% last quarter."
    summary_c = "The team provisioned 25 new servers last quarter."
    res_c = check_faithfulness(source_text=source_c, summary_text=summary_c)
    assert res_c["unsupported_claims"] == 1
    assert res_c["claims"][0]["status"] == "UNSUPPORTED"
    # Should not falsely blame an unrelated percentage as the conflicting count
    assert "25%" not in res_c["claims"][0]["reason"]


# 22. Regression: Standalone /check-faithfulness API behavior preserved
def test_check_faithfulness_api_preserves_behavior_with_sentence_initial_words():
    from fastapi.testclient import TestClient
    from main import app

    api_client = TestClient(app)
    resp = api_client.post(
        "/check-faithfulness",
        data={
            "source_text": "Revenue grew by 25% in Q1 2025.",
            "summary_text": "Looking at performance, revenue grew by 25% in Q1 2025.",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "HIGH"
    assert data["unsupported_claims"] == 0


# 23. Regression: LLM-generated section headings (e.g. Snapshot) excluded without hiding factual bold claims
def test_generated_section_headings_excluded_but_bold_claims_verified():
    source = "CloudCorp reported that operating revenue grew by 25% to $4.2 million in Q1 2026."
    summary = (
        "**CloudCorp Q1 2026 Snapshot**\n\n"
        "## Financial Performance Highlights\n\n"
        "CloudCorp reported that operating revenue grew by 25% to $4.2 million in Q1 2026."
    )
    res = check_faithfulness(source_text=source, summary_text=summary)
    assert res["claims_checked"] == 1
    assert res["supported_claims"] == 1
    assert res["unsupported_claims"] == 0
    assert res["status"] == "HIGH"

    # Bold factual statements with metrics or fabricated entities must still be verified
    bold_fabricated = "**OrionSystems acquired CloudCorp for $50 million.**"
    res_fab = check_faithfulness(source_text=source, summary_text=bold_fabricated)
    assert res_fab["unsupported_claims"] == 1
    assert res_fab["claims"][0]["status"] == "UNSUPPORTED"


# 24. Regression: Sentence-initial 'Together' not flagged as unsupported entity; fabricated entities caught
def test_sentence_initial_together_not_flagged_as_entity():
    source = (
        "Operating revenue grew by 25% to $4.2 million in Q1 2026. "
        "Kubernetes deployment cut p95 latency to 42ms across 3 availability zones."
    )
    summary = (
        "Together, operating revenue grew by 25% to $4.2 million in Q1 2026 and "
        "Kubernetes deployment cut p95 latency to 42ms across 3 availability zones."
    )
    res = check_faithfulness(source_text=source, summary_text=summary)
    assert res["unsupported_claims"] == 0
    assert res["supported_claims"] == 1
    assert res["status"] == "HIGH"
    assert "Together" not in (res["claims"][0].get("reason") or "")

    # Multi-word entity starting with 'Together' or standalone fabricated entities are still caught
    fab_summary = "Together Health partnered with OrionSystems to deploy the platform."
    res_fab = check_faithfulness(source_text=source, summary_text=fab_summary)
    assert res_fab["unsupported_claims"] == 1
    assert res_fab["claims"][0]["status"] == "UNSUPPORTED"
    assert "entity" in res_fab["claims"][0]["reason"].lower()


# 25. Regression: Hierarchical summarization handles heading + 'Together' without false positives
def test_hierarchical_heading_and_together_regression():
    source = (
        "# Section 1: Revenue\n"
        + ("CloudCorp operating revenue grew by 25% to $4.2 million in Q1 2026. " * 12)
        + "\n\n# Section 2: Infrastructure\n"
        + ("The team deployed Kubernetes across 3 availability zones, reducing p95 latency to 42ms. " * 12)
    )
    faithful_llm_output = (
        "**CloudCorp Q1 2026 Snapshot**\n\n"
        "CloudCorp operating revenue grew by 25% to $4.2 million in Q1 2026. "
        "Together, the team deployed Kubernetes across 3 availability zones, reducing p95 latency to 42ms."
    )
    with patch("app.services.groq_service._call_groq_chat", return_value=faithful_llm_output):
        result = hierarchical_summarize(text=source, chunk_size=1200, length="short", format="paragraph")
        faith = result["faithfulness"]
        assert faith["unsupported_claims"] == 0
        assert faith["supported_claims"] == 2
        assert faith["status"] == "HIGH"

    unfaithful_llm_output = (
        "**CloudCorp Q1 2026 Snapshot**\n\n"
        "OrionSystems acquired CloudCorp for $50 million in Q1 2026."
    )
    with patch("app.services.groq_service._call_groq_chat", return_value=unfaithful_llm_output):
        result_bad = hierarchical_summarize(text=source, chunk_size=1200, length="short", format="paragraph")
        faith_bad = result_bad["faithfulness"]
        assert faith_bad["unsupported_claims"] == 1
        assert faith_bad["status"] == "LOW"


# 26. Regression: Bold factual sentences (with/without metrics, dates, punctuation) checked; genuine headings excluded
def test_bold_factual_sentences_verified_with_and_without_metrics_dates_punctuation():
    from fastapi.testclient import TestClient
    from main import app

    source = (
        "CloudCorp expanded regional infrastructure in Europe and deployed Kubernetes "
        "across three availability zones during Q1 2026."
    )

    # Exact live reproduction without metrics or dates (punctuation inside bold)
    res_punct = check_faithfulness(source_text=source, summary_text="**OrionSystems acquired CloudCorp in Europe.**")
    assert res_punct["claims_checked"] == 1
    assert res_punct["unsupported_claims"] == 1
    assert res_punct["status"] == "LOW"
    assert "OrionSystems" in res_punct["claims"][0]["reason"]

    # Also verify via /check-faithfulness API endpoint
    api_client = TestClient(app)
    api_resp = api_client.post(
        "/check-faithfulness",
        data={
            "source_text": source,
            "summary_text": "**OrionSystems acquired CloudCorp in Europe.**",
            "use_llm": "false",
        },
    )
    assert api_resp.status_code == 200
    assert api_resp.json()["claims_checked"] == 1
    assert api_resp.json()["status"] == "LOW"

    # Bold factual sentence WITHOUT punctuation, metrics, or dates
    res_no_punct = check_faithfulness(source_text=source, summary_text="**OrionSystems acquired CloudCorp in Europe**")
    assert res_no_punct["claims_checked"] == 1
    assert res_no_punct["unsupported_claims"] == 1
    assert res_no_punct["status"] == "LOW"
    assert "OrionSystems" in res_no_punct["claims"][0]["reason"]

    # Bold factual sentence WITH Title-Case finite verb and no punctuation
    res_title_verb = check_faithfulness(source_text=source, summary_text="**OrionSystems Acquired CloudCorp in Europe**")
    assert res_title_verb["claims_checked"] == 1
    assert res_title_verb["unsupported_claims"] == 1
    assert res_title_verb["status"] == "LOW"

    # Bold factual sentence WITH date and no punctuation/metric
    res_date = check_faithfulness(source_text=source, summary_text="**OrionSystems acquired CloudCorp in Q1 2026**")
    assert res_date["claims_checked"] == 1
    assert res_date["unsupported_claims"] == 1
    assert res_date["status"] == "LOW"

    # Bold factual grounded sentence WITHOUT punctuation or metrics
    res_true = check_faithfulness(
        source_text=source,
        summary_text="**CloudCorp deployed Kubernetes across three availability zones**",
    )
    assert res_true["claims_checked"] == 1
    assert res_true["supported_claims"] == 1
    assert res_true["unsupported_claims"] == 0
    assert res_true["status"] == "HIGH"

    # Bold factual sentence WITH unfamiliar verbs and NO punctuation, metrics, or dates
    for unfamiliar_bold in (
        "**OrionSystems sells CloudCorp in Europe**",
        "**OrionSystems beats CloudCorp in benchmarks**",
        "**OrionSystems frobnicates telemetry globally**",
        "**Customers prefer OrionSystems over competitors**",
    ):
        res_unfam = check_faithfulness(source_text=source, summary_text=unfamiliar_bold)
        assert res_unfam["claims_checked"] == 1
        assert res_unfam["unsupported_claims"] == 1
        assert res_unfam["status"] == "LOW"

    res_unfam_uncertain = check_faithfulness(
        source_text=source,
        summary_text="**Customers prefer CloudCorp over competitors**",
    )
    assert res_unfam_uncertain["claims_checked"] == 1
    assert res_unfam_uncertain["supported_claims"] == 0
    assert res_unfam_uncertain["status"] == "LOW"

    # Bold metric claim without punctuation
    res_metric_no_punct = check_faithfulness(
        source_text=source,
        summary_text="**Operating revenue reached $9.5 million**",
    )
    assert res_metric_no_punct["claims_checked"] == 1
    assert res_metric_no_punct["unsupported_claims"] == 1
    assert res_metric_no_punct["status"] == "LOW"

    # Negative controls: genuine Markdown & bold section headings still excluded
    headings_summary = (
        "**CloudCorp Q1 2026 Snapshot**\n\n"
        "## Financial Performance Highlights\n\n"
        "**Platform Reliability and Customer Engineering**\n\n"
        "**Proposed Architecture Changes**\n\n"
        "**Key Risks & Mitigations**\n\n"
        "**Summary of the project results**\n\n"
        "**Key Takeaways:**\n\n"
        "CloudCorp deployed Kubernetes across three availability zones during Q1 2026."
    )
    res_headings = check_faithfulness(source_text=source, summary_text=headings_summary)
    assert res_headings["claims_checked"] == 1
    assert res_headings["supported_claims"] == 1
    assert res_headings["unsupported_claims"] == 0
    assert res_headings["status"] == "HIGH"


# 27. Regression: Executive-bullet subheadings & imperative recommendations excluded while factual bullets remain checked
def test_executive_bullet_subheadings_and_imperatives_vs_factual_bullets():
    source = (
        "CloudCorp reported $4.2 million in operating revenue during Q1 2026, a 25% year-over-year increase. "
        "Operating margin improved to 18% through infrastructure optimization, and net dollar retention held at 114%. "
        "The engineering team migrated core telemetry pipelines to managed Kubernetes clusters across three availability zones."
    )
    exec_bullets = (
        "**CloudCorp Q1 2026 Executive Summary**\n\n"
        "- **Revenue & Growth**\n"
        "  - Operating revenue reached $4.2 million, a 25% year-over-year increase.\n"
        "- **Profitability & Efficiency**\n"
        "  - Operating margin improved to 18% through infrastructure optimization.\n"
        "- **Platform Reliability**\n"
        "  - Core telemetry pipelines migrated to managed Kubernetes clusters across three availability zones.\n"
        "- **Strategic Focus & Next Steps**\n"
        "  - Continue disciplined hiring and maintain predictable recurring billings.\n"
        "- **Actionable Conclusions**\n"
        "  - Leverage the 114% retention momentum to upsell advanced enterprise services.\n"
        "  - Allocate resources to accelerate failover automation across regions.\n"
        "  - Use quarterly reliability scorecards to reinforce enterprise customer trust.\n"
    )
    res = check_faithfulness(source_text=source, summary_text=exec_bullets, use_llm=False)
    assert res["claims_checked"] == 3
    assert res["supported_claims"] == 3
    assert res["unsupported_claims"] == 0
    assert res["status"] == "HIGH"

    # Declarative sentences whose first word is also an action verb MUST remain factual claims
    declarative_action_starters = [
        "Focus on reliability drove revenue growth of 15%.",
        "Increase in latency hurt uptime by 12%.",
        "Continue programs raised churn by 10%.",
        "Leverage strategies drove revenue down by 15%.",
    ]
    for decl in declarative_action_starters:
        extracted_decl = extract_claims(decl)
        assert len(extracted_decl) == 1, f"Declarative claim unexpectedly skipped: {decl}"
        res_decl = check_faithfulness(source_text=source, summary_text=decl, use_llm=False)
        assert res_decl["claims_checked"] == 1
        assert res_decl["unsupported_claims"] == 1
        assert res_decl["status"] == "LOW"

    # Prescriptive imperatives containing fabricated entities or numbers MUST still be flagged (never silently ignored)
    for fab_imp in (
        "Use OrionSystems across all regional clusters.",
        "Allocate $500 million to OrionSystems immediately.",
    ):
        res_fab_imp = check_faithfulness(source_text=source, summary_text=fab_imp, use_llm=False)
        assert res_fab_imp["claims_checked"] == 1
        assert res_fab_imp["unsupported_claims"] == 1
        assert res_fab_imp["status"] == "LOW"
        assert "OrionSystems" in res_fab_imp["claims"][0]["reason"] or "$500 million" in res_fab_imp["claims"][0]["reason"]

    # Grounded/harmless imperative recommendations remain excluded from factual claim scoring
    for safe_imp in (
        "Continue disciplined hiring.",
        "Leverage the existing platform.",
        "Use CloudCorp across all regional clusters.",
    ):
        assert extract_claims(safe_imp) == []
        res_safe_imp = check_faithfulness(source_text=source, summary_text=safe_imp, use_llm=False)
        assert res_safe_imp["claims_checked"] == 0


    # Retain negative/safety control for factual bullets with 'Use of...' / 'Focus on...'
    bad_bullets = (
        "- **Revenue & Growth**\n"
        "  - Use of OrionSystems increased outage rates by 40%.\n"
        "  - Focus on OrionSystems reduced platform uptime to 80%.\n"
        "  - **OrionSystems acquired CloudCorp in Europe.**\n"
        "  - Operating revenue reached $9.9 million.\n"
    )
    res_bad = check_faithfulness(source_text=source, summary_text=bad_bullets, use_llm=False)
    assert res_bad["claims_checked"] == 4
    assert res_bad["unsupported_claims"] == 4
    assert res_bad["status"] == "LOW"


# 28. Regression: Unambiguous unit & acronym equivalence normalization (with strict negative controls)
def test_unit_and_acronym_equivalence_normalization_positive_and_negative():
    from app.services.contradiction_service import check_contradictions

    source = (
        "Average API latency fell from 140 milliseconds to 85 milliseconds across 10 gigabytes of telemetry logs. "
        "Customer support teams resolved 92% of priority tickets within four hours under the updated service level agreement. "
        "Operating revenue grew by 25% year-over-year as key performance indicator tracking expanded."
    )

    # Positive unit equivalents: ms <-> milliseconds, GB <-> gigabytes, 4 hours <-> four hours
    summ_units = (
        "Average API latency fell from 140 ms to 85 ms across 10 GB of telemetry logs. "
        "Customer support teams resolved 92% of priority tickets within 4 hours under the updated service level agreement."
    )
    res_units = check_faithfulness(source_text=source, summary_text=summ_units, use_llm=False)
    assert res_units["claims_checked"] == 2
    assert res_units["supported_claims"] == 2
    assert res_units["unsupported_claims"] == 0
    assert res_units["status"] == "HIGH"

    # Contradiction service also treats '140 ms' and '140 milliseconds' cleanly
    contra_ok = check_contradictions(source_text=source, summary_text=summ_units, use_llm=False)
    assert not contra_ok["has_contradiction"]
    assert contra_ok["status"] == "CLEAN"

    # Positive bidirectional acronym equivalents: SLA <-> service level agreement, KPI, YoY
    summ_acronyms = (
        "Customer support teams resolved 92% of priority tickets within 4 hours under the updated SLA. "
        "Operating revenue grew by 25% YoY as KPI tracking expanded."
    )
    res_acr = check_faithfulness(source_text=source, summary_text=summ_acronyms, use_llm=False)
    assert res_acr["claims_checked"] == 2
    assert res_acr["supported_claims"] == 2
    assert res_acr["unsupported_claims"] == 0
    assert res_acr["status"] == "HIGH"

    # Reverse direction: source has 'SLA', summary expands 'service level agreement'
    res_rev = check_faithfulness(
        source_text="Support teams resolved 92% of priority tickets under the SLA.",
        summary_text="Support teams resolved 92% of priority tickets under the service level agreement.",
        use_llm=False,
    )
    assert res_rev["supported_claims"] == 1
    assert res_rev["status"] == "HIGH"

    # Negative control 1: different value with same normalized unit must fail
    res_bad_val = check_faithfulness(
        source_text=source,
        summary_text="Average API latency fell from 190 ms to 85 ms.",
        use_llm=False,
    )
    assert res_bad_val["unsupported_claims"] == 1
    assert res_bad_val["status"] == "LOW"

    # Negative control 2: genuinely different unit (seconds/km/m vs milliseconds) must fail
    for wrong_unit in ("140 seconds", "140 km", "140 m"):
        res_bad_unit = check_faithfulness(
            source_text=source,
            summary_text=f"Average API latency fell from {wrong_unit} to 85 ms.",
            use_llm=False,
        )
        assert res_bad_unit["unsupported_claims"] == 1
        assert res_bad_unit["status"] == "LOW"

    # Negative control 3: unrelated or mismatched acronym ('KPI' or 'SOC2' vs 'service level agreement') must fail
    for bad_acr in ("KPI", "SOC2"):
        res_bad_acr = check_faithfulness(
            source_text="Support teams resolved 92% of priority tickets under the updated service level agreement.",
            summary_text=f"Support teams resolved 92% of priority tickets under the updated {bad_acr}.",
            use_llm=False,
        )
        assert res_bad_acr["unsupported_claims"] == 1
        assert res_bad_acr["status"] == "LOW"
        assert bad_acr in res_bad_acr["claims"][0]["reason"]

    # Currency '$4.2 M' equivalence vs '$4.2 million' without colliding with '4.2 meters'
    res_curr = check_faithfulness(
        source_text="Operating revenue reached $4.2 million in Q1 2026.",
        summary_text="Operating revenue reached $4.2 M in Q1 2026.",
        use_llm=False,
    )
    assert res_curr["supported_claims"] == 1
    assert res_curr["status"] == "HIGH"

    res_meter_mismatch = check_faithfulness(
        source_text="Pipeline length reached 4.2 meters.",
        summary_text="Operating revenue reached $4.2 M.",
        use_llm=False,
    )
    assert res_meter_mismatch["unsupported_claims"] == 1
    assert res_meter_mismatch["status"] == "LOW"


# 29. Regression: Hierarchical executive-bullet summary handles subheadings, imperatives, and equivalents cleanly
def test_hierarchical_executive_bullets_with_equivalents_regression():
    source = (
        "# Section 1: Financial Performance\n"
        + ("CloudCorp operating revenue reached $4.2 million in Q1 2026, up 25% year-over-year, while operating margin improved to 18% and net dollar retention held at 114%. " * 10)
        + "\n\n# Section 2: Platform Reliability\n"
        + ("Average API latency fell from 140 milliseconds to 85 milliseconds and customer support resolved 92% of priority tickets within four hours under the updated service level agreement. " * 10)
    )
    faithful_exec_bullets = (
        "**CloudCorp Q1 2026 Snapshot**\n\n"
        "- **Revenue & Growth**\n"
        "  - Operating revenue reached $4.2 million in Q1 2026, up 25% YoY, while operating margin improved to 18%.\n"
        "- **Platform Reliability & Support**\n"
        "  - Average API latency fell from 140 ms to 85 ms.\n"
        "  - Customer support resolved 92% of priority tickets within 4 hours under the updated SLA.\n"
        "- **Actionable Conclusions**\n"
        "  - Continue disciplined hiring and maintain predictable recurring billings.\n"
        "  - Leverage the 114% retention momentum to upsell enterprise customers.\n"
        "  - Allocate resources to accelerate failover automation.\n"
        "  - Use quarterly reliability scorecards to reinforce customer trust."
    )
    with patch("app.services.groq_service._call_groq_chat", return_value=faithful_exec_bullets):
        res = hierarchical_summarize(text=source, chunk_size=1200, length="medium", format="bullets", executive=True)
        faith = res["faithfulness"]
        assert faith["claims_checked"] == 3
        assert faith["supported_claims"] == 3
        assert faith["unsupported_claims"] == 0
        assert faith["status"] == "HIGH"

    bad_exec_bullets = (
        "**CloudCorp Q1 2026 Snapshot**\n\n"
        "- **Acquisitions**\n"
        "  - **OrionSystems acquired CloudCorp in Europe.**"
    )
    with patch("app.services.groq_service._call_groq_chat", return_value=bad_exec_bullets):
        res_bad = hierarchical_summarize(text=source, chunk_size=1200, length="medium", format="bullets", executive=True)
        faith_bad = res_bad["faithfulness"]
        assert faith_bad["unsupported_claims"] == 1
        assert faith_bad["status"] == "LOW"


if __name__ == "__main__":
    print("Running Faithfulness Service Unit Tests (17 scenarios)...")
    test_empty_source()
    print("[PASS] 1. test_empty_source")
    test_empty_summary()
    print("[PASS] 2. test_empty_summary")
    test_fully_faithful_summary()
    print("[PASS] 3. test_fully_faithful_summary")
    test_partially_faithful_summary()
    print("[PASS] 4. test_partially_faithful_summary")
    test_unsupported_claim()
    print("[PASS] 5. test_unsupported_claim")
    test_incorrect_number()
    print("[PASS] 6. test_incorrect_number")
    test_incorrect_percentage()
    print("[PASS] 7. test_incorrect_percentage")
    test_incorrect_date()
    print("[PASS] 8. test_incorrect_date")
    test_unsupported_entity()
    print("[PASS] 9. test_unsupported_entity")
    test_multiple_claims()
    print("[PASS] 10. test_multiple_claims")
    test_score_bounded_between_0_and_1()
    print("[PASS] 11. test_score_bounded_between_0_and_1")
    test_no_factual_claims()
    print("[PASS] 12. test_no_factual_claims")
    test_deterministic_verification()
    print("[PASS] 13. test_deterministic_verification")
    test_llm_fallback_on_error()
    print("[PASS] 14. test_llm_fallback_on_error")
    test_malformed_llm_response()
    print("[PASS] 15. test_malformed_llm_response")
    test_hierarchical_integration()
    print("[PASS] 16. test_hierarchical_integration")
    test_backward_compatibility()
    print("[PASS] 17. test_backward_compatibility")
    print("=" * 55)
    print("ALL 17 FAITHFULNESS UNIT TESTS PASSED!")
    print("=" * 55)
