"""
backend/app/workflows/activities/jd_analysis.py
채용공고(JD) 분석 Activity
"""
import asyncio
from temporalio import activity

from app.core.observability import observe_activity
from app.core.logging import get_logger, JobContextMiddleware
from app.services.activity_logger import ActivityLogger

logger = get_logger(__name__)


@activity.defn
@observe_activity(name="analyze_jd", phase="analysis")
async def analyze_jd(jd_text: str, job_id: str | None = None, output_language: str = "ko") -> dict:
    """
    채용공고(JD) 분석

    1. 요구사항 추출
    2. 스킬 추출
    3. 회사 문화 추출
    """
    from app.services.cached_llm import CachedLLMService
    from app.workflows.utils import run_llm_with_prompt_config_heartbeat

    # Initialize activity logger
    alog = ActivityLogger(job_id, "jd_analysis", "analyzing") if job_id else None

    if alog:
        await alog.start("Starting JD analysis", {
            "jd_text_length": len(jd_text),
        })

    llm = CachedLLMService()

    from app.prompts import get_prompt_with_config

    # JD 번역 (output_language가 한국어가 아닐 때만)
    translated_jd = jd_text
    if output_language != "ko" and jd_text.strip():
        activity.heartbeat("Translating JD to target language...")
        if alog:
            await alog.progress("Translating JD text", {"target_language": output_language})
        try:
            translate_config = await asyncio.to_thread(get_prompt_with_config,
                "jd_analysis.yaml", "translate",
                jd_text=jd_text,
                target_language=output_language,
            )
            translated_jd = await run_llm_with_prompt_config_heartbeat(
                llm, translate_config, interval=30.0
            )
            # LLM이 dict를 반환하면 원문 사용
            if not isinstance(translated_jd, str) or not translated_jd.strip():
                translated_jd = jd_text
                logger.warning("JD translation returned non-string, using original")
        except Exception as e:
            logger.warning(f"JD translation failed, using original: {e}")
            translated_jd = jd_text

    # 번역본으로 분석 진행
    prompt_config = await asyncio.to_thread(get_prompt_with_config,
        "jd_analysis.yaml", "analyze",
        jd_text=translated_jd,
        output_language=output_language,
    )

    activity.heartbeat("Starting JD analysis LLM call...")

    if alog:
        await alog.progress("Extracting requirements with LLM", {})

    # LLM 호출 중 주기적 heartbeat 전송 (타임아웃 방지)
    result = await run_llm_with_prompt_config_heartbeat(llm, prompt_config, interval=30.0)

    activity.heartbeat("JD analysis LLM call completed")

    jd_result = {}
    kg_entity_count = 0

    if isinstance(result, dict):
        jd_result = {
            "job_title": result.get("job_title"),
            "company_name": result.get("company_name"),
            "requirements": result.get("requirements") or [],
            "responsibilities": result.get("responsibilities") or [],
            "company_culture": result.get("company_culture") or [],
            "tech_stack": result.get("tech_stack") or [],
            "skill_matches": [],
            "overall_match_score": 0,
            "gaps": [],
            "strengths": [],
            "translated_jd_text": translated_jd if translated_jd != jd_text else None,
        }
    else:
        jd_result = {
            "job_title": None,
            "company_name": None,
            "requirements": [],
            "responsibilities": [],
            "company_culture": [],
            "tech_stack": [],
            "skill_matches": [],
            "overall_match_score": 0,
            "gaps": [],
            "strengths": [],
            "translated_jd_text": translated_jd if translated_jd != jd_text else None,
        }

    # Extract and store KG entities (non-blocking)
    if job_id and jd_result.get("job_title"):
        activity.heartbeat("Extracting KG entities from JD analysis...")
        try:
            from app.services.knowledge_graph import get_knowledge_graph
            kg = get_knowledge_graph(job_id)
            extraction_result = await kg.extract_and_store_jd_entities(jd_result)
            kg_entity_count = len(extraction_result.entities)
            # Structlog 구조화 로깅: key=value 형식
            with JobContextMiddleware(job_id=job_id, activity="analyze_jd"):
                logger.info(
                    "kg_entities_extracted",
                    entity_count=kg_entity_count,
                    job_title=jd_result.get("job_title"),
                )
        except Exception as e:
            logger.warning(
                "kg_extraction_failed",
                error=str(e),
                job_id=job_id,
            )

    # Log final result
    if alog:
        await alog.result("JD analysis completed", {
            "job_title": jd_result.get("job_title"),
            "company_name": jd_result.get("company_name"),
            "requirements_count": len(jd_result.get("requirements", [])),
            "responsibilities_count": len(jd_result.get("responsibilities", [])),
            "tech_stack": jd_result.get("tech_stack", []),
            "kg_entity_count": kg_entity_count,
        })

    return {
        **jd_result,
        "kg_entity_count": kg_entity_count,
    }
