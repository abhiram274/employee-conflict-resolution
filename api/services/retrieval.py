import logging
import re
from typing import List, Dict, Any, Optional
from sqlalchemy import select, desc, text
from sqlalchemy.ext.asyncio import AsyncSession
from api.database import AsyncSessionLocal
from api.models import PolicyChunk, PolicyVersion
from api.services.embedding import embed_text
from api.services.scoring import classify_similarity_score

logger = logging.getLogger(__name__)

_LEXICAL_STOP_WORDS = {
    "the", "and", "for", "with", "that", "this", "from", "have", "has", "was",
    "were", "are", "but", "not", "you", "your", "our", "they", "their", "about",
    "into", "over", "after", "before", "during", "made", "told", "will", "won",
    "get", "been", "can", "who", "what", "when", "where", "my", "me", "in", "on",
    "at", "to", "of", "a", "an", "is", "or", "by", "as", "be", "it", "its",
}


def _lexical_tokenize(value: str) -> set[str]:
    return {
        tok
        for tok in re.findall(r"[a-z]{3,}", (value or "").lower())
        if tok not in _LEXICAL_STOP_WORDS
    }


def _apply_hybrid_rerank(query: str, rows: List[Dict[str, Any]], k: int) -> List[Dict[str, Any]]:
    """
    Combine dense pgvector cosine similarity with lightweight lexical overlap
    (including 5-char stem matching) so clear policy complaints in fallback mode
    aren't missed due to colloquial-vs-legal phrasing gaps while out-of-policy
    queries remain below threshold.
    """
    q_tokens = _lexical_tokenize(query)
    if not q_tokens:
        return rows[:k]

    reranked: List[Dict[str, Any]] = []
    for row in rows:
        c_tokens = _lexical_tokenize(f"{row.get('title', '')} {row.get('content', '')}")
        hits = 0.0
        for qt in q_tokens:
            if qt in c_tokens:
                hits += 1.0
            elif len(qt) >= 5 and any(
                (ct.startswith(qt[:5]) or qt.startswith(ct[:5]))
                for ct in c_tokens
                if len(ct) >= 5
            ):
                hits += 0.75
        lex_ratio = hits / max(len(q_tokens), 1)
        dense_score = float(row.get("similarity_score", 0.0))
        hybrid_score = round(min(1.0, dense_score + 0.35 * lex_ratio), 4)
        updated = dict(row)
        updated["dense_similarity_score"] = dense_score
        updated["similarity_score"] = hybrid_score
        updated["classification"] = classify_similarity_score(hybrid_score)
        reranked.append(updated)

    reranked.sort(key=lambda x: x["similarity_score"], reverse=True)
    return reranked[:k]


async def search_policy(
    query: str,
    k: int = 5,
    db: Optional[AsyncSession] = None,
    company_id: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    Executes a vector cosine similarity search against the active policy version.
    Returns the top-k policy chunks with:
    id, clause_ref, title, content, token_count, and similarity_score.
    """
    if not query or not query.strip():
        return []

    # 1. Generate query embedding (384 dimensions)
    query_vector = embed_text(query)

    async def _execute_search(session: AsyncSession) -> List[Dict[str, Any]]:
        # Ensure high recall across all IVFFlat clusters
        try:
            await session.execute(text("SET ivfflat.probes = 10;"))
        except Exception:
            pass

        # Cosine distance in pgvector: <=>
        # Cosine similarity = 1 - cosine_distance
        cosine_distance_expr = PolicyChunk.embedding.cosine_distance(query_vector)
        similarity_expr = (1 - cosine_distance_expr).label("similarity_score")

        stmt = (
            select(
                PolicyChunk.id,
                PolicyChunk.clause_ref,
                PolicyChunk.title,
                PolicyChunk.content,
                PolicyChunk.token_count,
                similarity_expr
            )
            .join(PolicyVersion, PolicyChunk.policy_version_id == PolicyVersion.id)
            .where(PolicyVersion.is_active == True)
        )
        if company_id:
            stmt = stmt.where(PolicyVersion.company_id == company_id)
        stmt = stmt.order_by(cosine_distance_expr.asc()).limit(max(k, 20))

        result = await session.execute(stmt)
        rows = result.all()

        results = []
        for row in rows:
            score = round(float(row.similarity_score), 4)
            results.append({
                "id": str(row.id),
                "clause_ref": str(row.clause_ref),
                "title": str(row.title),
                "content": str(row.content),
                "token_count": int(row.token_count),
                "similarity_score": score,
                "classification": classify_similarity_score(score),
            })
        return _apply_hybrid_rerank(query, results, k)

    if db is not None:
        try:
            return await _execute_search(db)
        except Exception as e:
            logger.warning(f"Database vector search failed: {e}. Falling back to baseline handbook.")
            return _fallback_policy_search(query, k)
    else:
        try:
            async with AsyncSessionLocal() as session:
                return await _execute_search(session)
        except Exception as e:
            logger.warning(f"Database vector search failed: {e}. Falling back to baseline handbook.")
            return _fallback_policy_search(query, k)


def _fallback_policy_search(query: str, k: int = 5) -> List[Dict[str, Any]]:
    """In-memory fallback semantic search using local SentenceTransformer when DB is offline."""
    from api.scripts.create_sample_policy import SAMPLE_POLICY_TEXT
    import numpy as np

    query_vec = np.array(embed_text(query))
    lines = SAMPLE_POLICY_TEXT.strip().split("\n")
    chunks = []
    current_clause = ""
    current_title = ""
    current_content = []

    for line in lines:
        line = line.strip()
        if not line:
            continue
        if any(line.startswith(f"{i}.") for i in range(1, 10)):
            if current_clause and current_content:
                chunks.append((current_clause, current_title, " ".join(current_content)))
            parts = line.split(" ", 1)
            current_clause = parts[0]
            current_title = parts[1] if len(parts) > 1 else ""
            current_content = []
        else:
            current_content.append(line)

    if current_clause and current_content:
        chunks.append((current_clause, current_title, " ".join(current_content)))

    scored = []
    for clause, title, content in chunks:
        c_vec = np.array(embed_text(f"{title}: {content}"))
        sim = float(np.dot(query_vec, c_vec) / (np.linalg.norm(query_vec) * np.linalg.norm(c_vec) + 1e-9))
        score = round(sim, 4)
        scored.append({
            "id": f"fallback-{clause}",
            "clause_ref": clause,
            "title": title,
            "content": content,
            "token_count": len(content.split()),
            "similarity_score": score,
            "classification": classify_similarity_score(score),
        })

    scored.sort(key=lambda x: x["similarity_score"], reverse=True)
    return _apply_hybrid_rerank(query, scored, k)


async def search_similar_tickets(
    summary: str,
    k: int = 3,
    threshold: float = 0.40,
    db: Optional[AsyncSession] = None,
    company_id: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    Agent 4 (Ticket & History):
    Cosine similarity search on ticket summaries using pgvector.
    Searches both open and closed tickets in PostgreSQL.
    Returns the top-k similar tickets above the similarity threshold.
    """
    if not summary or not summary.strip():
        return []

    from api.models import Ticket, Employee

    summary_vector = embed_text(summary)

    async def _execute_ticket_search(session: AsyncSession) -> List[Dict[str, Any]]:
        try:
            cosine_dist = Ticket.embedding.cosine_distance(summary_vector)
            similarity = (1 - cosine_dist).label("similarity_score")

            stmt = (
                select(
                    Ticket.id,
                    Ticket.employee_id,
                    Ticket.category,
                    Ticket.severity,
                    Ticket.status,
                    Ticket.summary,
                    Employee.department,
                    Employee.name.label("employee_name"),
                    similarity
                )
                .join(Employee, Ticket.employee_id == Employee.id)
                .where(Ticket.embedding != None)
                .where(similarity >= threshold)
            )
            if company_id:
                stmt = stmt.where(Ticket.company_id == company_id)
            stmt = stmt.order_by(cosine_dist.asc()).limit(k)

            res = await session.execute(stmt)
            rows = res.all()

            results = []
            for r in rows:
                score = round(float(r.similarity_score), 4)
                results.append({
                    "ticket_id": str(r.id),
                    "employee_id": str(r.employee_id),
                    "employee_name": str(r.employee_name),
                    "department": str(r.department),
                    "category": str(r.category),
                    "severity": str(r.severity),
                    "status": str(r.status),
                    "summary": str(r.summary),
                    "similarity_score": score,
                    "classification": classify_similarity_score(score),
                })
            return results
        except Exception as e:
            return _fallback_ticket_search(summary, k, threshold)

    if db is not None:
        try:
            return await _execute_ticket_search(db)
        except Exception:
            return _fallback_ticket_search(summary, k, threshold)
    else:
        try:
            async with AsyncSessionLocal() as session:
                return await _execute_ticket_search(session)
        except Exception:
            return _fallback_ticket_search(summary, k, threshold)


def _fallback_ticket_search(summary: str, k: int = 3, threshold: float = 0.35) -> List[Dict[str, Any]]:
    """In-memory fallback ticket similarity search using synthetic seed tickets when DB is offline."""
    from api.scripts.seed_synthetic_data import HISTORICAL_TICKETS
    import numpy as np

    summary_vec = np.array(embed_text(summary))
    scored = []

    for t in HISTORICAL_TICKETS:
        t_vec = np.array(embed_text(t["summary"]))
        sim = float(np.dot(summary_vec, t_vec) / (np.linalg.norm(summary_vec) * np.linalg.norm(t_vec) + 1e-9))
        if sim >= threshold:
            score = round(sim, 4)
            scored.append({
                "ticket_id": t["id"],
                "employee_id": t["employee_id"],
                "employee_name": f"Employee ({t['dept']})",
                "department": t["dept"],
                "category": t["category"],
                "severity": t["severity"],
                "status": t["status"],
                "summary": t["summary"],
                "similarity_score": score,
                "classification": classify_similarity_score(score),
            })

    scored.sort(key=lambda x: x["similarity_score"], reverse=True)
    return scored[:k]
