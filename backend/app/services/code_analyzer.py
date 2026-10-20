"""
backend/app/services/code_analyzer.py
PyDriller + AST + LLM 기반 코드 분석 파이프라인

4-Channel GitHub Analysis의 Channel A (본인 레포 분석) 담당
- diff 기반 코드 추출 (토큰 효율적)
- 분석 기간: GITHUB_ANALYSIS_YEARS 환경변수 (기본 1년)
- HYBRID 3-Stage Multi-Agent 분석 지원 (Kimi K2.5 비용 최적화)
- shallow clone 소스 fallback: PyDriller diff가 0일 때 clone 소스 기반 분석
"""
import asyncio
import logging
import os
from pathlib import Path
from typing import Any

from app.core.config import settings

# Stage 2 Deep Analysis 병렬 실행 동시성 한도
# production job 1b2ec26b (662s) 근본 원인: Stage 2에서 Kimi K2.5 호출이 파일당
# ~10s × 50+ 파일 = ~500s 소요. 상한을 두지 않으면 rate-limit 위험이 있으므로
# Semaphore로 제한 (기본 8: 속도와 rate-limit 사이 균형).
CODE_DEEP_ANALYSIS_CONCURRENCY = 8
from app.models.analysis import (
    OverviewAnalysisResult,
    DeepAnalysisResult,
    SynthesisAnalysisResult,
)
from app.services.llm_config import KIMI_CODER_MODEL
from app.services.ast_analyzer import analyze_ast as _analyze_ast_standalone
from app.services.ast_analyzer import analyze_directory as _analyze_directory
from app.services.chunk_scorer import rank_chunks_by_relevance
from app.services.code_analysis_prompts import (
    build_overview_prompt,
    build_deep_analysis_prompt,
    build_synthesis_prompt,
)

logger = logging.getLogger(__name__)


class CodeAnalyzer:
    """코드 분석 4-Phase 파이프라인 (Channel A)"""

    async def analyze_with_pydriller(
        self,
        repo_url: str,
        job_id: str,
        author: str | list[str] | None = None,
        since_years: int | None = None,
        file_types: list[str] | None = None,
        extract_diff: bool = True,  # diff 기반 추출 (기본값)
    ) -> dict:
        """Run synchronous Git traversal without blocking activity heartbeats."""
        return await asyncio.to_thread(
            self._analyze_with_pydriller_sync,
            repo_url, job_id, author, since_years, file_types, extract_diff,
        )

    def _analyze_with_pydriller_sync(
        self,
        repo_url: str,
        job_id: str,
        author: str | list[str] | None = None,
        since_years: int | None = None,
        file_types: list[str] | None = None,
        extract_diff: bool = True,  # diff 기반 추출 (기본값)
    ) -> dict:
        """
        PyDriller로 레포 분석 (clone → 커밋 순회 → 메트릭 추출)

        Args:
            repo_url: GitHub 레포 URL
            job_id: Job ID (로깅용)
            author: 후보자 식별자 — str, list[str], 또는 None (JIT-36: 다중 author 지원)
            since_years: 분석 기간 (None이면 GITHUB_ANALYSIS_YEARS 환경변수 사용)
            file_types: 분석 대상 파일 확장자
            extract_diff: True면 diff만, False면 source_code 추출 (기존 호환)

        Returns:
            {
                "commits": [{hash, msg, date, files_changed}],
                "files": [{filename, diff, complexity, nloc, methods, added, deleted}],
                "commit_diffs": [{commit_hash, file_path, diff, additions, deletions}],
                "stats": {total_commits, total_additions, total_deletions, avg_complexity}
            }
        """
        # 환경변수에서 분석 기간 가져오기 (기본 1년)
        if since_years is None:
            since_years = settings.GITHUB_ANALYSIS_YEARS

        # JIT-36: author 정규화 — str → list[str], 빈 리스트 → None
        if isinstance(author, str):
            author_list = [author]
        elif isinstance(author, list):
            author_list = [a for a in author if a]  # falsy 제거
        else:
            author_list = []

        logger.info(f"PyDriller analysis: {repo_url} (authors={author_list or None}, years={since_years}, diff={extract_diff})")

        # PyDriller import (heavy dependency, lazy load)
        from pydriller import Repository
        from datetime import datetime, timedelta, timezone

        since = datetime.now(timezone.utc) - timedelta(days=since_years * 365)
        commits = []
        files = {}
        commit_diffs = []  # diff 기반 데이터
        seen_shas: set[str] = set()  # JIT-36: 중복 SHA 제거
        total_additions = 0
        total_deletions = 0

        # Monthly contribution tracking (last 12 months)
        from collections import defaultdict
        monthly_counts = defaultdict(int)

        try:
            # Heartbeat helper (Activity 컨텍스트에서만 동작)
            def _heartbeat(msg: str):
                try:
                    from temporalio import activity
                    activity.heartbeat(msg)
                except Exception:
                    pass  # Activity 외부 호출 시 무시

            commit_count = 0
            for commit in Repository(
                repo_url,
                since=since,
                only_authors=author_list if author_list else None,
                only_modifications_with_file_types=file_types,
            ).traverse_commits():
                # JIT-36: 중복 SHA 제거 (다중 author 시 동일 커밋 방지)
                if commit.hash in seen_shas:
                    continue
                seen_shas.add(commit.hash)
                # 20개 커밋마다 heartbeat (Temporal 타임아웃 방지)
                commit_count += 1
                if commit_count % 20 == 0:
                    _heartbeat(f"PyDriller: processed {commit_count} commits...")

                commits.append({
                    "hash": commit.hash[:8],
                    "msg": commit.msg[:200],
                    "date": commit.committer_date.isoformat(),
                    "files_changed": len(commit.modified_files),
                })

                # Track monthly contributions
                month_key = commit.committer_date.strftime("%Y-%m")
                monthly_counts[month_key] += 1

                for mod in commit.modified_files:
                    # diff 기반 추출 (토큰 효율적)
                    if extract_diff:
                        diff_content = mod.diff[:2000] if mod.diff else ""
                        commit_diffs.append({
                            "commit_hash": commit.hash[:8],
                            "message": commit.msg[:100],
                            "date": commit.committer_date.isoformat(),
                            "file_path": mod.filename,
                            "diff": diff_content,
                            "additions": mod.added_lines,
                            "deletions": mod.deleted_lines,
                            "complexity": mod.complexity or 0,
                        })

                    # 파일별 집계 (AST 분석용)
                    if mod.filename not in files:
                        files[mod.filename] = {
                            "filename": mod.filename,
                            "complexity": mod.complexity or 0,
                            "nloc": mod.nloc or 0,
                            "methods": len(mod.methods) if mod.methods else 0,
                            "added": 0,
                            "deleted": 0,
                        }
                        # diff 모드가 아닐 때만 source_code 추출 (기존 호환)
                        if not extract_diff:
                            files[mod.filename]["source"] = (
                                mod.source_code[:5000] if mod.source_code else ""
                            )
                        else:
                            # diff 모드: 가장 최근 diff만 저장 (AST 분석용)
                            files[mod.filename]["diff"] = (
                                mod.diff[:3000] if mod.diff else ""
                            )

                    files[mod.filename]["added"] += mod.added_lines
                    files[mod.filename]["deleted"] += mod.deleted_lines
                    total_additions += mod.added_lines
                    total_deletions += mod.deleted_lines

        except Exception as e:
            logger.warning(f"PyDriller failed for {repo_url}: {e}")
            return {
                "commits": [],
                "files": [],
                "commit_diffs": [],
                "stats": {
                    "total_commits": 0,
                    "total_additions": 0,
                    "total_deletions": 0,
                    "avg_complexity": 0,
                },
            }

        file_list = list(files.values())
        avg_complexity = (
            sum(f["complexity"] for f in file_list) / len(file_list)
            if file_list else 0
        )

        # diff 기반 정렬: 복잡도 × 변경량 기준 (secondary key로 안정 정렬 보장)
        commit_diffs.sort(
            key=lambda x: (
                x["complexity"] * (x["additions"] + x["deletions"]),
                x.get("file_path", ""),
            ),
            reverse=True,
        )

        # Build monthly_contributions array (last 12 months, oldest → newest)
        now = datetime.now(timezone.utc)
        monthly_contributions = []
        for i in range(11, -1, -1):
            # Calculate month offset
            target_month = now.month - i
            target_year = now.year
            while target_month <= 0:
                target_month += 12
                target_year -= 1
            month_key = f"{target_year}-{target_month:02d}"
            monthly_contributions.append(monthly_counts.get(month_key, 0))

        return {
            "commits": commits[:100],
            "files": file_list,
            "commit_diffs": commit_diffs[:200],  # 상위 200개 diff
            "monthly_contributions": monthly_contributions,
            "stats": {
                "total_commits": len(commits),
                "total_additions": total_additions,
                "total_deletions": total_deletions,
                "avg_complexity": round(avg_complexity, 2),
                "analysis_period_years": since_years,
            },
        }

    def select_top_files(
        self,
        files: list[dict],
        jd_tech_stack: list[str],
        max_files: int = 20,
    ) -> list[dict]:
        """복잡도 × JD 매칭 기준 상위 파일 선정"""
        scored = []
        for f in files:
            score = f.get("complexity", 0) * (1 + f.get("methods", 0) * 0.1)
            scored.append((score, f))
        scored.sort(key=lambda x: (x[0], x[1].get("filename", "")), reverse=True)
        return [f for _, f in scored[:max_files]]

    def read_source_files_from_clone(
        self,
        clone_dir: str,
        file_types: list[str] | None = None,
        max_files: int = 30,
        token_budget: int = 50_000,
    ) -> list[dict]:
        """shallow clone 디렉토리에서 소스 파일 읽기 (PyDriller fallback)

        PyDriller diff가 0개일 때 clone 소스 기반 분석용.
        PyDriller files 형식과 동일한 구조로 반환.

        Args:
            clone_dir: shallow clone 디렉토리 경로
            file_types: 분석 대상 파일 확장자 (예: [".py", ".js"])
            max_files: 최대 파일 수
            token_budget: 총 토큰 예산 (char//4 추정)

        Returns:
            [{filename, source, complexity, nloc, methods, added, deleted}]
        """
        if not file_types:
            file_types = [".py"]

        ext_set = set(file_types)
        candidates: list[tuple[int, str, str]] = []  # (file_size, rel_path, abs_path)

        for root, dirs, filenames in os.walk(clone_dir):
            # .git, __pycache__, node_modules 등 제외
            dirs[:] = [d for d in dirs if d not in (".git", "__pycache__", "node_modules", ".venv", "venv")]
            for fname in filenames:
                ext = Path(fname).suffix.lower()
                if ext not in ext_set:
                    continue
                abs_path = os.path.join(root, fname)
                rel_path = os.path.relpath(abs_path, clone_dir)
                try:
                    file_size = os.path.getsize(abs_path)
                except OSError:
                    continue
                # 빈 파일이나 너무 큰 파일(>100KB) 제외
                if file_size == 0 or file_size > 100_000:
                    continue
                candidates.append((file_size, rel_path, abs_path))

        # 파일 크기 역순 정렬 (큰 파일 = 더 많은 로직)
        candidates.sort(key=lambda x: x[0], reverse=True)

        files: list[dict] = []
        total_tokens = 0
        for file_size, rel_path, abs_path in candidates[:max_files * 2]:
            est_tokens = file_size // 4
            if total_tokens + est_tokens > token_budget:
                break
            try:
                with open(abs_path, "r", encoding="utf-8", errors="ignore") as fh:
                    source = fh.read()
            except OSError:
                continue
            nloc = sum(1 for line in source.splitlines() if line.strip())
            files.append({
                "filename": rel_path,
                "source": source[:5000],  # 토큰 절약: 상위 5000자
                "complexity": 0,
                "nloc": nloc,
                "methods": 0,
                "added": nloc,
                "deleted": 0,
            })
            total_tokens += est_tokens
            if len(files) >= max_files:
                break

        logger.info(f"Read {len(files)} source files from clone ({total_tokens} est tokens)")
        return files

    async def analyze_ast(
        self,
        files: list[dict],
        primary_language: str | None = None,
    ) -> dict:
        """AST 구조 분석 — ast_analyzer 모듈에 위임"""
        return await _analyze_ast_standalone(files, primary_language)

    def select_top_chunks(
        self,
        chunks: list[dict],
        jd_tech_stack: list[str],
        token_budget: int = 50_000,
        contributor_ratio: float | None = None,
    ) -> list[dict]:
        """JD-Aware 청크 선별 (JIT-22 rank_chunks_by_relevance 위임)"""
        return rank_chunks_by_relevance(
            chunks=chunks,
            jd_tech_stack=jd_tech_stack,
            token_budget=token_budget,
            contributor_ratio=contributor_ratio,
        )

    def analyze_directory(
        self,
        clone_dir: str,
        file_types: list[str] | None = None,
        max_files: int = 50,
    ) -> list[dict]:
        """clone_dir에서 AST 파싱 + 청크 메타데이터 추출 (JIT-21)"""
        return _analyze_directory(
            clone_dir=clone_dir,
            file_types=file_types,
            max_files=max_files,
        )

    @staticmethod
    def calculate_dynamic_token_budget(total_nloc: int) -> int:
        """레포 크기에 비례한 동적 토큰 예산 (20K~50K)"""
        budget = max(20_000, min(50_000, total_nloc * 5))
        return budget

    # JIT-65: rank_files_for_llm, llm_analyze_code 제거 — HYBRID 파이프라인에서 미사용

    # =========================================================================
    # HYBRID 3-Stage Multi-Agent 분석 메서드
    # — 프롬프트 빌더는 code_analysis_prompts 모듈로 분리됨
    # =========================================================================

    async def llm_overview_analysis(
        self,
        files: list[dict],
        commit_diffs: list[dict],
        ast_summary: dict,
        jd_tech_stack: list[str],
        model: str | None = None,
        ranked_chunks: list[dict] | None = None,
    ) -> dict:
        """Stage 1: Overview Agent - 전체 diff 분석, 핵심 파일 선별

        Args:
            files: PyDriller로 추출한 파일 목록
            commit_diffs: 커밋별 diff 데이터
            ast_summary: AST 분석 결과
            jd_tech_stack: JD에서 추출한 기술 스택
            model: 사용할 LLM 모델 (기본: GLM)
            ranked_chunks: JD-Aware 랭킹된 청크 리스트 (JIT-24, optional)

        Returns:
            OverviewAnalysisResult 형식의 딕셔너리
        """
        model = model or KIMI_CODER_MODEL
        prompt = build_overview_prompt(files, commit_diffs, ast_summary, jd_tech_stack, ranked_chunks)

        from app.services.cached_llm import CachedLLMService
        llm = CachedLLMService()

        try:
            result = await llm.run(
                prompt=prompt,
                model=model,
                activity_name="code_overview_analysis",
                result_type=OverviewAnalysisResult,
            )
            if isinstance(result, dict):
                return result
            if hasattr(result, "model_dump"):
                return result.model_dump()
            return {"key_files": [], "tech_overview": str(result), "candidate_strengths": []}
        except Exception as e:
            logger.warning(f"Overview analysis failed: {e}")
            return {
                "key_files": [],
                "tech_overview": f"Analysis failed: {e}",
                "candidate_strengths": [],
                "primary_languages": [],
                "frameworks_detected": [],
            }

    async def llm_deep_file_analysis(
        self,
        file_info: dict,
        commit_history: list[dict],
        jd_tech_stack: list[str],
        model: str | None = None,
        token_budget: int = 8000,
    ) -> dict:
        """Stage 2: Deep Analysis Agent - 단일 파일 심층 분석

        Args:
            file_info: 분석할 파일 정보 (path, diff 등)
            commit_history: 해당 파일의 커밋 이력
            jd_tech_stack: JD에서 추출한 기술 스택
            model: 사용할 LLM 모델 (기본: GLM)
            token_budget: 소스코드 최대 문자 수 (JIT-28: 동적 토큰 예산)

        Returns:
            DeepAnalysisResult 형식의 딕셔너리
        """
        model = model or KIMI_CODER_MODEL
        prompt = build_deep_analysis_prompt(file_info, commit_history, jd_tech_stack, token_budget)

        from app.services.cached_llm import CachedLLMService
        llm = CachedLLMService()

        file_path = file_info.get("path", file_info.get("filename", "unknown"))
        # JIT-28: AST 파이프라인에서 계산된 JD relevance score 패스스루
        input_relevance = file_info.get("relevance_score", {})

        try:
            result = await llm.run(
                prompt=prompt,
                model=model,
                activity_name=f"code_deep_analysis_{file_path[:30]}",
                result_type=DeepAnalysisResult,
            )
            if isinstance(result, dict):
                if input_relevance:
                    result["relevance_score"] = input_relevance
                return result
            if hasattr(result, "model_dump"):
                dumped = result.model_dump()
                if input_relevance:
                    dumped["relevance_score"] = input_relevance
                return dumped
            return {
                "file_path": file_path,
                "patterns_found": [],
                "algorithms_used": [],
                "code_quality_score": 0.5,
                "quality_notes": str(result),
                "question_candidates": [],
                "notable_aspects": [],
                "complexity_assessment": "",
                "relevance_score": input_relevance,
            }
        except Exception as e:
            logger.warning(f"Deep analysis failed for {file_path}: {e}")
            return {
                "file_path": file_path,
                "patterns_found": [],
                "algorithms_used": [],
                "code_quality_score": 0.0,
                "quality_notes": f"Analysis failed: {e}",
                "question_candidates": [],
                "notable_aspects": [],
                "complexity_assessment": "Failed",
                "relevance_score": input_relevance,
            }

    async def llm_deep_file_analyses_parallel(
        self,
        tasks_input: list[dict],
        jd_tech_stack: list[str],
        model: str | None = None,
        token_budget: int = 8000,
        concurrency: int | None = None,
    ) -> list[dict]:
        """Stage 2: 다수 파일 Deep Analysis를 병렬 실행 (bounded Semaphore)

        기존 구현은 activity 층에서 `asyncio.gather(*tasks)`로 모든 파일을 동시에
        기동했는데, 파일이 많을 경우 Kimi K2.5 rate-limit에 걸릴 위험이 있어
        프로덕션에선 실질적으로 순차 처리처럼 동작(=662s)했다. 본 메서드는
        Semaphore로 동시성을 CODE_DEEP_ANALYSIS_CONCURRENCY로 제한하고,
        한 파일 실패가 형제 코루틴을 취소하지 않도록 `return_exceptions=True`를
        사용한다. 입력 순서와 결과 순서는 1:1로 보존된다.

        Args:
            tasks_input: 각 항목은 {"file_info": dict, "commit_history": list[dict]}.
                입력 리스트 순서대로 결과가 반환된다.
            jd_tech_stack: JD에서 추출한 기술 스택
            model: LLM 모델 (None이면 KIMI_CODER_MODEL)
            token_budget: 파일별 토큰 예산 (legacy diff 경로: 8000)
            concurrency: 병렬 한도 (None이면 CODE_DEEP_ANALYSIS_CONCURRENCY)

        Returns:
            각 파일의 DeepAnalysisResult 딕셔너리 리스트 (입력 순서 보존).
            실패한 파일은 `llm_deep_file_analysis`의 fallback 딕셔너리 형태.
        """
        limit = concurrency if concurrency is not None else CODE_DEEP_ANALYSIS_CONCURRENCY
        # 최소 1 이상 (0/음수 방어)
        limit = max(1, int(limit))
        semaphore = asyncio.Semaphore(limit)

        async def _one(file_info: dict, commit_history: list[dict]) -> dict:
            async with semaphore:
                try:
                    return await self.llm_deep_file_analysis(
                        file_info=file_info,
                        commit_history=commit_history,
                        jd_tech_stack=jd_tech_stack,
                        model=model,
                        token_budget=token_budget,
                    )
                except Exception as e:
                    # llm_deep_file_analysis 내부에서 이미 try/except로 fallback을
                    # 반환하지만, 혹시라도 예외가 새어나오면 여기서 보정한다.
                    file_path = file_info.get("path", file_info.get("filename", "unknown"))
                    logger.warning(f"Deep analysis crashed for {file_path}: {e}")
                    return {
                        "file_path": file_path,
                        "patterns_found": [],
                        "algorithms_used": [],
                        "code_quality_score": 0.0,
                        "quality_notes": f"Analysis crashed: {e}",
                        "question_candidates": [],
                        "notable_aspects": [],
                        "complexity_assessment": "Failed",
                        "relevance_score": file_info.get("relevance_score", {}),
                    }

        coros = [
            _one(item["file_info"], item.get("commit_history", []))
            for item in tasks_input
        ]

        # return_exceptions=True: `_one`이 이미 예외를 fallback으로 치환하므로
        # 여기 도달할 예외는 사실상 없지만 방어적으로 유지한다. 예외가 올 경우
        # fallback dict으로 변환해 반환 형태 일관성을 유지한다.
        raw = await asyncio.gather(*coros, return_exceptions=True)
        results: list[dict] = []
        for idx, r in enumerate(raw):
            if isinstance(r, Exception):
                fi = tasks_input[idx]["file_info"]
                file_path = fi.get("path", fi.get("filename", "unknown"))
                logger.warning(f"Deep analysis gather exception for {file_path}: {r}")
                results.append({
                    "file_path": file_path,
                    "patterns_found": [],
                    "algorithms_used": [],
                    "code_quality_score": 0.0,
                    "quality_notes": f"Analysis failed: {r}",
                    "question_candidates": [],
                    "notable_aspects": [],
                    "complexity_assessment": "Failed",
                    "relevance_score": fi.get("relevance_score", {}),
                })
            else:
                results.append(r)
        return results

    async def llm_synthesize_analysis(
        self,
        overview: dict,
        deep_analyses: list[dict],
        repo_info: dict,
        jd_tech_stack: list[str],
        model: str | None = None,
    ) -> dict:
        """Stage 3: Synthesis Agent - 분석 결과 종합

        Args:
            overview: Stage 1 Overview 분석 결과
            deep_analyses: Stage 2 Deep Analysis 결과 리스트
            repo_info: 레포지토리 정보
            jd_tech_stack: JD에서 추출한 기술 스택
            model: 사용할 LLM 모델 (기본: GLM)

        Returns:
            SynthesisAnalysisResult 형식의 딕셔너리
        """
        model = model or KIMI_CODER_MODEL
        prompt = build_synthesis_prompt(overview, deep_analyses, repo_info, jd_tech_stack)

        from app.services.cached_llm import CachedLLMService
        llm = CachedLLMService()

        try:
            result = await llm.run(
                prompt=prompt,
                model=model,
                activity_name="code_synthesis_analysis",
                result_type=SynthesisAnalysisResult,
            )
            if isinstance(result, dict):
                return result
            if hasattr(result, "model_dump"):
                return result.model_dump()
            return {
                "notable_implementations": [],
                "tech_stack": [],
                "patterns": [],
                "algorithms": [],
                "quality_score": 0.0,
                "quality_summary": str(result),
                "candidate_assessment": "",
                "top_interview_questions": [],
            }
        except Exception as e:
            logger.warning(f"Synthesis analysis failed: {e}")
            return {
                "notable_implementations": [],
                "tech_stack": [],
                "patterns": [],
                "algorithms": [],
                "quality_score": 0.0,
                "quality_summary": f"Synthesis failed: {e}",
                "candidate_assessment": "",
                "top_interview_questions": [],
            }
