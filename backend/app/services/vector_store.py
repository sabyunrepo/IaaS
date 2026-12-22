"""
backend/app/services/vector_store.py
pgvector 기반 벡터 스토어 (프로필/코드 저장 및 검색)
"""
import logging
import uuid
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import async_session
from app.models.database import EmbeddingDB

logger = logging.getLogger(__name__)

# Embedding dimension from config (OpenAI text-embedding-3-small = 1536)
EMBEDDING_DIM = 1536


EMBEDDING_BATCH_SIZE = 8


async def _get_embeddings(contents: list[str]) -> list[list[float]]:
    """Embed small batches and keep vectors aligned with the input order."""
    from litellm import aembedding
    from app.core.config import settings

    embeddings = []
    try:
        for start in range(0, len(contents), EMBEDDING_BATCH_SIZE):
            batch = contents[start:start + EMBEDDING_BATCH_SIZE]
            response = await aembedding(
                model="text-embedding-3-small",
                input=[content[:8000] for content in batch],
                api_key=settings.OPENAI_API_KEY,
            )
            rows = sorted(response.data, key=lambda row: row["index"])
            if [row["index"] for row in rows] != list(range(len(batch))):
                raise ValueError("Embedding response is incomplete or has duplicate indexes")
            embeddings.extend(row["embedding"] for row in rows)
        return embeddings
    except Exception as e:
        logger.error(f"Embedding generation failed: {e}")
        raise


async def _get_embedding(content: str) -> list[float]:
    """Single-query compatibility wrapper."""
    return (await _get_embeddings([content]))[0]


class VectorStore:
    """Job 별 벡터 스토어 (pgvector)"""

    def __init__(self, job_id: str):
        self.job_id = job_id

    async def store_profile(self, profile: dict) -> None:
        """후보자 프로필 벡터 저장 — 각 스킬/경험을 개별 임베딩으로 저장"""
        logger.info(f"[{self.job_id}] Storing profile vectors")

        entries = []
        # Skills
        for skill in profile.get("skills", []):
            name = skill if isinstance(skill, str) else skill.get("name", str(skill))
            desc = skill if isinstance(skill, str) else skill.get("description", name)
            entries.append(("skill:" + name, str(desc)))

        # Experience summary
        if summary := profile.get("summary", profile.get("experience_summary")):
            entries.append(("summary", str(summary)))

        # Education
        for edu in profile.get("education", []):
            entries.append(("education", str(edu)))

        if not entries:
            # Store entire profile as single embedding
            entries.append(("profile", str(profile)[:4000]))

        embeddings = await _get_embeddings([content_text for _, content_text in entries])
        async with async_session() as session:
            for (content_key, content_text), embedding in zip(entries, embeddings, strict=True):
                row = EmbeddingDB(
                    id=uuid.uuid4(),
                    job_id=uuid.UUID(self.job_id),
                    kind="profile",
                    content_key=content_key,
                    content_text=content_text[:4000],
                    extra_data={"source": "profile"},
                    embedding=embedding,
                )
                session.add(row)
            await session.commit()

        logger.info(f"[{self.job_id}] Stored {len(entries)} profile vectors")

    async def store_code(self, implementation: dict) -> None:
        """코드 구현 벡터 저장 — 각 파일/함수를 개별 임베딩으로 저장"""
        logger.info(f"[{self.job_id}] Storing code vectors")

        entries = []
        # Repositories
        for repo in implementation.get("repositories", []):
            repo_name = repo.get("name", "unknown")
            for file_info in repo.get("key_files", repo.get("files", [])):
                path = file_info if isinstance(file_info, str) else file_info.get("path", str(file_info))
                desc = file_info if isinstance(file_info, str) else file_info.get("description", path)
                entries.append((f"code:{repo_name}/{path}", str(desc)))

        # Contributions
        for contrib in implementation.get("contributions", []):
            entries.append(("contribution", str(contrib)[:4000]))

        if not entries:
            entries.append(("code", str(implementation)[:4000]))

        embeddings = await _get_embeddings([content_text for _, content_text in entries])
        async with async_session() as session:
            for (content_key, content_text), embedding in zip(entries, embeddings, strict=True):
                row = EmbeddingDB(
                    id=uuid.uuid4(),
                    job_id=uuid.UUID(self.job_id),
                    kind="code",
                    content_key=content_key,
                    content_text=content_text[:4000],
                    extra_data={"source": "code_analysis"},
                    embedding=embedding,
                )
                session.add(row)
            await session.commit()

        logger.info(f"[{self.job_id}] Stored {len(entries)} code vectors")

    async def store_static_analysis(self, static_analysis: dict) -> None:
        """정적 분석 요약 → 임베딩 저장 (시맨틱 검색 활용)"""
        logger.info(f"[{self.job_id}] Storing static analysis vectors")

        summary_parts = []
        # Language breakdown
        langs = static_analysis.get("language_breakdown", {})
        if langs:
            summary_parts.append(f"Languages: {', '.join(f'{k} ({v} lines)' for k, v in langs.items())}")

        # Security
        score = static_analysis.get("security_score", 100)
        findings = static_analysis.get("security_findings", [])
        summary_parts.append(f"Security score: {score}/100, {len(findings)} findings")
        for f in findings[:5]:
            summary_parts.append(f"  - {f.get('severity', 'WARNING')}: {f.get('rule_id', '')} in {f.get('file_path', '')}")

        # Complexity
        avg_cc = static_analysis.get("overall_avg_cc", 0)
        max_cc = static_analysis.get("overall_max_cc", 0)
        summary_parts.append(f"Complexity: avg CC={avg_cc:.1f}, max CC={max_cc}")

        # Complexity hotspots
        for fm in static_analysis.get("function_metrics", [])[:5]:
            if fm.get("cyclomatic_complexity", 0) >= 10:
                summary_parts.append(
                    f"  - {fm.get('function_name', '')} in {fm.get('file_path', '')}: CC={fm['cyclomatic_complexity']}"
                )

        # Documentation & tests
        doc_ratio = static_analysis.get("documentation_ratio", 0)
        test_ratio = static_analysis.get("test_to_code_ratio", 0)
        summary_parts.append(f"Documentation ratio: {doc_ratio:.0%}, Test ratio: {test_ratio:.0%}")

        # Maintainability
        mi = static_analysis.get("maintainability_index")
        if mi is not None:
            summary_parts.append(f"Maintainability Index: {mi:.1f}/100")

        summary_text = "\n".join(summary_parts)

        async with async_session() as session:
            embedding = await _get_embedding(summary_text)
            row = EmbeddingDB(
                id=uuid.uuid4(),
                job_id=uuid.UUID(self.job_id),
                kind="static_analysis",
                content_key="static_analysis_summary",
                content_text=summary_text[:4000],
                extra_data={
                    "source": "static_analysis",
                    "security_score": score,
                    "avg_cc": avg_cc,
                },
                embedding=embedding,
            )
            session.add(row)
            await session.commit()

        logger.info(f"[{self.job_id}] Stored static analysis vector")

    async def search_code(self, query: str, limit: int = 5) -> list[dict]:
        """코드 벡터 유사도 검색"""
        return await self._search(query, "code", limit)

    async def search_profile(self, query: str, limit: int = 5) -> list[dict]:
        """프로필 벡터 유사도 검색"""
        return await self._search(query, "profile", limit)

    async def _search(self, query: str, kind: str, limit: int) -> list[dict]:
        """pgvector cosine similarity search."""
        logger.info(f"[{self.job_id}] Searching {kind} vectors: {query[:50]}")
        query_embedding = await _get_embedding(query)

        async with async_session() as session:
            # Use pgvector cosine distance operator <=>
            stmt = text("""
                SELECT id, content_key, content_text, metadata,
                       1 - (embedding <=> :query_vec) AS similarity
                FROM embeddings
                WHERE job_id = :job_id AND kind = :kind
                ORDER BY embedding <=> :query_vec
                LIMIT :limit
            """)
            result = await session.execute(stmt, {
                "query_vec": str(query_embedding),
                "job_id": self.job_id,
                "kind": kind,
                "limit": limit,
            })
            rows = result.fetchall()

        return [
            {
                "id": str(row.id),
                "content_key": row.content_key,
                "content_text": row.content_text,
                "metadata": row.metadata,
                "similarity": float(row.similarity),
            }
            for row in rows
        ]


def get_vector_store(job_id: str) -> VectorStore:
    return VectorStore(job_id)
