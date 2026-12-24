import os
import shutil
import tempfile
import logging
import importlib.util
from email.parser import BytesParser
from email.policy import default as email_default_policy
from typing import List, Optional, Tuple
from fastapi import APIRouter, Depends, Query, UploadFile, File, Form, HTTPException, Request
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from api.config import settings
from api.database import get_db
from api.models import PolicyVersion, PolicyChunk, Ticket
from api.services.auth import CurrentUser, require_role
from api.services.retrieval import search_policy
from api.services.scoring import classify_similarity_score, get_scoring_config
from api.scripts.ingest_policy import ingest_policy_file

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/policy", tags=["Policy"])


@router.get("/search")
async def search_policy_endpoint(
    q: str = Query(..., description="Query situation to search in active policies"),
    k: int = Query(5, description="Number of policy chunks to retrieve"),
    min_score: Optional[float] = Query(
        None,
        description="Optional minimum similarity threshold (defaults to configured POLICY_MIN_SIMILARITY_THRESHOLD)",
    ),
    current_user: CurrentUser = Depends(require_role("employee", "hr_reviewer", "hr_leadership")),
    db: AsyncSession = Depends(get_db)
):
    """
    Vector search across active policy handbook using 384-dimensional cosine similarity.
    Filters out low-relevance noise below min_score and attaches High/Medium/Low classification.
    """
    if not q.strip():
        return {"query": q, "count": 0, "results": [], "scoring": get_scoring_config()}

    threshold = (
        float(min_score)
        if min_score is not None
        else float(settings.POLICY_MIN_SIMILARITY_THRESHOLD)
    )

    try:
        raw_results = await search_policy(
            query=q,
            k=k,
            db=db,
            company_id=current_user.company_id,
        )
        filtered = [
            {
                **r,
                "classification": r.get("classification")
                or classify_similarity_score(r.get("similarity_score", 0.0)),
            }
            for r in raw_results
            if float(r.get("similarity_score", 0.0)) >= threshold
        ]
        return {
            "query": q,
            "count": len(filtered),
            "filtered_out": len(raw_results) - len(filtered),
            "min_score": threshold,
            "scoring": get_scoring_config(),
            "results": filtered,
        }
    except Exception as e:
        logger.error(f"Error during policy search: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Unable to search policy clauses right now. Please try again.")


@router.get("/versions")
async def list_policy_versions(
    current_user: CurrentUser = Depends(require_role("employee", "hr_reviewer", "hr_leadership")),
    db: AsyncSession = Depends(get_db)
):
    """Lists all ingested policy versions for the authenticated user's company."""
    stmt = (
        select(PolicyVersion)
        .where(PolicyVersion.company_id == current_user.company_id)
        .order_by(PolicyVersion.ingested_at.desc())
    )
    result = await db.execute(stmt)
    versions = result.scalars().all()
    return [
        {
            "id": v.id,
            "label": v.label,
            "source_filename": v.source_filename,
            "ingested_at": v.ingested_at.isoformat() if v.ingested_at else None,
            "is_active": v.is_active
        }
        for v in versions
    ]


def _parse_multipart_stdlib(content_type: str, body: bytes) -> Tuple[Optional[str], Optional[bytes], Optional[str]]:
    """Parses multipart/form-data (filename, file_bytes, label) using Python stdlib when python-multipart is absent."""
    header_block = f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode("latin-1")
    msg = BytesParser(policy=email_default_policy).parsebytes(header_block + body)
    filename: Optional[str] = None
    file_bytes: Optional[bytes] = None
    label: Optional[str] = None

    if msg.is_multipart():
        for part in msg.iter_parts():
            field_name = part.get_param("name", header="content-disposition")
            if field_name == "file":
                filename = part.get_filename()
                file_bytes = part.get_payload(decode=True)
            elif field_name == "label":
                payload = part.get_payload(decode=True)
                if payload is not None:
                    label = payload.decode("utf-8", errors="replace").strip()
    return filename, file_bytes, label


async def _ingest_uploaded_bytes(filename: str, file_bytes: bytes, label: str, company_id: str):
    allowed_exts = [".pdf", ".docx", ".txt", ".md"]
    file_ext = os.path.splitext(filename or "")[1].lower()
    if file_ext not in allowed_exts:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{file_ext}'. Allowed types: {allowed_exts}"
        )

    with tempfile.NamedTemporaryFile(delete=False, suffix=file_ext) as tmp:
        tmp.write(file_bytes)
        tmp_path = tmp.name

    try:
        summary = await ingest_policy_file(tmp_path, label, company_id=company_id)
        return {"status": "success", "summary": summary}
    except Exception as e:
        logger.error(f"Policy ingestion failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Policy ingestion failed. Verify the document format and try again.")
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)


_HAS_MULTIPART = (
    importlib.util.find_spec("python_multipart") is not None
    or importlib.util.find_spec("multipart") is not None
)

if _HAS_MULTIPART:
    @router.post("/upload")
    async def upload_policy_document(
        file: UploadFile = File(...),
        label: str = Form(...),
        current_user: CurrentUser = Depends(require_role("hr_reviewer")),
    ):
        """
        Uploads and ingests a PDF, DOCX, or TXT policy document.
        Deactivates older versions and activates the newly ingested version.
        """
        content = await file.read()
        return await _ingest_uploaded_bytes(
            file.filename or "",
            content,
            label,
            company_id=current_user.company_id,
        )
else:
    @router.post("/upload")
    async def upload_policy_document(
        request: Request,
        current_user: CurrentUser = Depends(require_role("hr_reviewer")),
    ):
        """
        Uploads and ingests a PDF, DOCX, or TXT policy document (stdlib multipart fallback).
        """
        content_type = request.headers.get("content-type", "")
        if "multipart/form-data" not in content_type.lower():
            raise HTTPException(status_code=400, detail="Expected multipart/form-data request.")
        body = await request.body()
        filename, file_bytes, label = _parse_multipart_stdlib(content_type, body)
        if not filename or file_bytes is None or not label:
            raise HTTPException(status_code=400, detail="Both 'file' and 'label' form fields are required.")
        return await _ingest_uploaded_bytes(
            filename,
            file_bytes,
            label,
            company_id=current_user.company_id,
        )


@router.post("/versions/{version_id}/activate")
async def activate_policy_version(
    version_id: str,
    current_user: CurrentUser = Depends(require_role("hr_reviewer")),
    db: AsyncSession = Depends(get_db),
):
    """Activate a specific policy version strictly within the HR user's company."""
    stmt = select(PolicyVersion).where(
        PolicyVersion.id == version_id,
        PolicyVersion.company_id == current_user.company_id,
    )
    pv = (await db.execute(stmt)).scalar_one_or_none()
    if not pv:
        raise HTTPException(status_code=404, detail="Policy version not found for your company.")

    await db.execute(
        update(PolicyVersion)
        .where(PolicyVersion.company_id == current_user.company_id)
        .values(is_active=False)
    )
    pv.is_active = True
    await db.commit()
    return {"status": "activated", "version_id": pv.id, "label": pv.label}


@router.delete("/versions/{version_id}")
async def delete_policy_version(
    version_id: str,
    current_user: CurrentUser = Depends(require_role("hr_reviewer")),
    db: AsyncSession = Depends(get_db),
):
    """Remove a policy document strictly within the HR user's company."""
    stmt = select(PolicyVersion).where(
        PolicyVersion.id == version_id,
        PolicyVersion.company_id == current_user.company_id,
    )
    pv = (await db.execute(stmt)).scalar_one_or_none()
    if not pv:
        raise HTTPException(status_code=404, detail="Policy version not found for your company.")

    in_use = (
        await db.execute(
            select(Ticket.id)
            .where(
                Ticket.policy_version_id == version_id,
                Ticket.company_id == current_user.company_id,
            )
            .limit(1)
        )
    ).scalar_one_or_none()
    if in_use:
        raise HTTPException(
            status_code=409,
            detail="Cannot delete a policy version referenced by existing tickets. Upload or activate another version instead.",
        )

    was_active = bool(pv.is_active)
    await db.delete(pv)
    await db.flush()

    if was_active:
        next_pv = (
            await db.execute(
                select(PolicyVersion)
                .where(PolicyVersion.company_id == current_user.company_id)
                .order_by(PolicyVersion.ingested_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if next_pv:
            next_pv.is_active = True

    await db.commit()
    return {"status": "deleted", "version_id": version_id}
