"""
backend/app/workflows/activities/quality_review.py
품질 검토 Activity
"""
import asyncio
import json
import logging

from temporalio import activity

from app.core.observability import observe_activity

logger = logging.getLogger(__name__)


@activity.defn
@observe_activity(name="review_questions", phase="quality_review")
async def review_questions(questions: list[dict], output_language: str = "ko", analysis: dict | None = None) -> dict:
    """
    질문 품질 검토

    검토 항목:
    1. 중복 검사
    2. 난이도 균형
    3. 카테고리 분포
    """
    from app.services.cached_llm import CachedLLMService
    from app.workflows.utils import run_llm_with_prompt_config_heartbeat

    llm = CachedLLMService()
    issues = []
    questions_to_revise = []

    activity.heartbeat("Reviewing question quality...")

    # 1. 카테고리 분포 확인
    category_counts = {}
    for q in questions:
        cat = q.get("category", "unknown")
        category_counts[cat] = category_counts.get(cat, 0) + 1

    expected_categories = {"role_fit", "technical_depth", "execution_ownership", "communication", "risk_flags"}
    for cat in expected_categories:
        count = category_counts.get(cat, 0)
        if count < 3:
            issues.append({
                "type": "category_underrepresented",
                "category": cat,
                "count": count,
            })

    # 2. 난이도 분포 확인
    difficulty_counts = {}
    for q in questions:
        diff = q.get("difficulty", "Medium")
        difficulty_counts[diff] = difficulty_counts.get(diff, 0) + 1

    total = len(questions)
    if total > 0:
        easy_ratio = difficulty_counts.get("Easy", 0) / total
        hard_ratio = difficulty_counts.get("Hard", 0) / total
        if easy_ratio > 0.6:
            issues.append({"type": "too_many_easy", "ratio": easy_ratio})
        if hard_ratio > 0.6:
            issues.append({"type": "too_many_hard", "ratio": hard_ratio})

    # 3. LLM 기반 중복/품질 검토
    all_question_reviews: list[dict] = []
    if len(questions) > 0:
        from app.prompts import get_prompt_with_config
        question_fields = ("question_text", "category", "difficulty", "source", "evidence_summary", "context_bridge", "skills_assessed", "code_reference")
        profile = ((analysis or {}).get("document_analysis") or {}).get("profile") or {}
        profile_fields = ("skills", "experience_years", "work_history", "projects", "education", "summary")
        evidence = {
            "profile": {key: profile[key] for key in profile_fields if key in profile},
            "repositories": [],
            "context_is_partial": True,
        }
        for repo in (((analysis or {}).get("code_analysis") or {}).get("repositories") or [])[:10]:
            if not isinstance(repo, dict):
                continue
            notables = []
            for item in (repo.get("notable_implementations") or [])[:3]:
                if not isinstance(item, dict):
                    continue
                fact = {key: item[key] for key in ("title", "description", "file_path", "line_start", "line_end") if key in item}
                snippet = item.get("code_snippet")
                if isinstance(snippet, str):
                    fact["code_snippet"] = snippet[:1200]
                    fact["snippet_truncated"] = len(snippet) > 1200
                notables.append(fact)
            repo_analysis = repo.get("analysis")
            evidence["repositories"].append({
                "repo_name": repo.get("repo_name"),
                "tech_stack": repo_analysis.get("tech_stack", []) if isinstance(repo_analysis, dict) else [],
                "notable_implementations": notables,
            })
        formatted_questions = json.dumps({
            "index_convention": "question_index is zero-based; assess against source_evidence, not assumptions in the question",
            "questions": [{"question_index": index, **{key: question[key] for key in question_fields if key in question}} for index, question in enumerate(questions[:25])],
            "source_evidence": evidence,
        }, ensure_ascii=False, separators=(",", ":"), default=str)
        prompt_config = await asyncio.to_thread(get_prompt_with_config, "quality_review.yaml", "review", questions=formatted_questions, output_language=output_language)
        # LLM 호출 중 주기적 heartbeat 전송 (타임아웃 방지)
        review_result = await run_llm_with_prompt_config_heartbeat(llm, prompt_config, interval=30.0)
        if isinstance(review_result, dict):
            if review_result.get("duplicates"):
                issues.append({"type": "duplicates", "details": review_result["duplicates"]})
            # LLM이 식별한 개별 질문 문제 + 전체 품질 메트릭 보존
            all_question_reviews = []
            for qr in review_result.get("question_reviews", []):
                if isinstance(qr, dict):
                    all_question_reviews.append(qr)
                    evidence_score = qr.get("evidence_score")
                    if (
                        qr.get("verdict") in ("revise", "reject")
                        or qr.get("issue")
                        or (qr.get("issues") and qr.get("verdict") != "pass")
                        or (isinstance(evidence_score, (int, float)) and evidence_score < 70)
                    ):
                        questions_to_revise.append(qr)
            # 환각 위험 질문 검출
            for hr in review_result.get("hallucination_risks", []):
                if isinstance(hr, dict):
                    issues.append({"type": "hallucination_risk", "details": hr})

    # 심각도 기반 판정: 중복/환각은 HIGH, 분포 불균형은 LOW
    high_severity_count = sum(
        1 for i in issues if i.get("type") in ("duplicates", "hallucination_risk")
    )
    verdict = "NEEDS_REVISION" if high_severity_count > 0 or len(questions_to_revise) > 0 else (
        "APPROVED" if len(issues) < 3 else "NEEDS_REVISION"
    )

    return {
        "verdict": verdict,
        "issues": issues,
        "questions_to_revise": questions_to_revise,
        "question_reviews": all_question_reviews,
        "category_distribution": category_counts,
        "difficulty_distribution": difficulty_counts,
    }
