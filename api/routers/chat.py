import importlib.util
import json
import os
import re
import uuid
import logging
from datetime import datetime, timezone
from email.parser import BytesParser
from email.policy import default as email_default_policy
from pathlib import Path
from typing import Dict, Any, Optional, Tuple

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Depends, HTTPException, Query, Request, UploadFile, File, status
from pydantic import BaseModel
from sqlalchemy import desc, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from api.config import settings
from api.database import AsyncSessionLocal, get_db
from api.models import Conversation, Ticket, TicketEvent, PolicyVersion
from api.agents.pipeline import pipeline_app, PipelineState
from api.services.auth import CurrentUser, require_role, resolve_user_from_token
from api.services.embedding import embed_text
from api.services.llm_client import USER_FRIENDLY_CHAT_ERROR
from api.services.scoring import classify_similarity_score, get_scoring_config
from api.services.ticket_gate import compute_sla_deadline

EVIDENCE_UPLOAD_DIR = Path(__file__).resolve().parent.parent / "uploads" / "evidence"
EVIDENCE_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

logger = logging.getLogger("chat_router")
router = APIRouter(tags=["Chat & Intake"])


def _make_conversation_title(text: str) -> str:
    cleaned = re.sub(r"\s+", " ", (text or "").strip())
    if not cleaned:
        return "New Conversation"
    if len(cleaned) <= 58:
        return cleaned
    return cleaned[:55].rstrip() + "..."


@router.get("/conversations")
async def list_my_conversations(
    current_user: CurrentUser = Depends(require_role("employee", "hr_reviewer")),
    db: AsyncSession = Depends(get_db),
):
    """
    Return ONLY the authenticated user's own conversations, newest activity first.
    Strict user-level and company-level isolation using the verified JWT identity.
    """
    rows = (
        await db.execute(
            select(Conversation)
            .where(
                Conversation.company_id == current_user.company_id,
                Conversation.employee_id == current_user.id,
            )
            .order_by(desc(Conversation.updated_at), desc(Conversation.created_at))
        )
    ).scalars().all()

    items = []
    for c in rows:
        transcript = c.transcript if isinstance(c.transcript, list) else []
        first_user = next(
            (m.get("content", "") for m in transcript if isinstance(m, dict) and m.get("role") == "user" and m.get("content")),
            "",
        )
        last_msg = transcript[-1].get("content", "") if transcript and isinstance(transcript[-1], dict) else ""
        items.append(
            {
                "id": c.id,
                "title": c.title or _make_conversation_title(first_user),
                "ticket_id": c.ticket_id,
                "message_count": len(transcript),
                "preview": re.sub(r"\s+", " ", last_msg)[:90],
                "created_at": c.created_at.isoformat() if c.created_at else None,
                "updated_at": c.updated_at.isoformat() if c.updated_at else (c.created_at.isoformat() if c.created_at else None),
            }
        )
    return {"count": len(items), "conversations": items}


@router.post("/conversations", status_code=status.HTTP_201_CREATED)
async def create_conversation(
    current_user: CurrentUser = Depends(require_role("employee", "hr_reviewer")),
    db: AsyncSession = Depends(get_db),
):
    """Create a new empty conversation owned strictly by the authenticated user."""
    conv_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc)
    conv = Conversation(
        id=conv_id,
        company_id=current_user.company_id,
        employee_id=current_user.id,
        title="New Conversation",
        transcript=[],
        created_at=now,
        updated_at=now,
    )
    db.add(conv)
    await db.commit()
    return {
        "id": conv_id,
        "title": conv.title,
        "ticket_id": None,
        "message_count": 0,
        "transcript": [],
        "created_at": now.isoformat(),
        "updated_at": now.isoformat(),
    }


@router.delete("/conversations/{conversation_id}")
async def delete_conversation(
    conversation_id: str,
    current_user: CurrentUser = Depends(require_role("employee", "hr_reviewer")),
    db: AsyncSession = Depends(get_db),
):
    """Delete a conversation ONLY if owned by the authenticated user in the same company."""
    conv = (
        await db.execute(
            select(Conversation).where(
                Conversation.id == conversation_id,
                Conversation.company_id == current_user.company_id,
            )
        )
    ).scalar_one_or_none()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    if conv.employee_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You may only delete your own conversations.",
        )
    await db.delete(conv)
    await db.commit()
    return {"status": "deleted", "conversation_id": conversation_id}


_CONFIRM_TICKET_PHRASES = {
    "yes",
    "yes please",
    "yes, raise ticket",
    "yes raise ticket",
    "raise ticket",
    "raise it",
    "submit",
    "submit ticket",
    "yes, submit",
    "yes submit",
    "confirm",
    "confirm ticket",
    "please submit",
    "submit to hr",
    "raise ticket to hr",
}

_DECLINE_TICKET_PHRASES = {
    "no",
    "no thanks",
    "no, thanks",
    "no, just exploring",
    "just exploring",
    "don't raise",
    "do not raise",
    "cancel",
    "not now",
    "skip",
}


def _sla_hours_for_severity(severity: Optional[str]) -> float:
    sla_hours_map = {
        "severe": settings.SLA_HOURS_SEVERE,
        "moderate": settings.SLA_HOURS_MODERATE,
        "minor": settings.SLA_HOURS_MINOR,
    }
    return sla_hours_map.get((severity or "minor").lower(), settings.SLA_HOURS_MINOR)


async def _create_ticket_from_draft(
    session: AsyncSession,
    conv: Conversation,
    draft: Dict[str, Any],
    employee_id: str,
    company_id: str,
) -> Tuple[str, datetime, float]:
    """Create a formal HR Ticket from a conversation's confirmed draft_ticket."""
    ticket_id = f"TCK-{str(uuid.uuid4())[:8].upper()}"
    severity = draft.get("severity") or "moderate"
    category = draft.get("category") or "Formal Policy Grievance"
    ticket_summary = draft.get("summary") or "Employee conflict resolution inquiry"
    active_pv_id = draft.get("policy_version_id") or "system_default"
    ticket_metadata = draft.get("metadata_payload") or {}
    node_trace = draft.get("node_trace") or []
    cited_refs = draft.get("cited_clause_refs") or []
    suggested_path = draft.get("suggested_path") or "Informal Conversation"
    similar_cases = draft.get("similar_cases") or []
    patterns_detected = draft.get("patterns_detected") or []

    now_dt = datetime.now(timezone.utc)
    ticket_sla_deadline = compute_sla_deadline(severity, now_dt)
    ticket_embedding = embed_text(ticket_summary)

    ticket = Ticket(
        id=ticket_id,
        company_id=company_id,
        employee_id=employee_id,
        status="in_review",
        severity=severity,
        category=category,
        summary=ticket_summary,
        policy_version_id=active_pv_id,
        created_at=now_dt,
        sla_deadline=ticket_sla_deadline,
        embedding=ticket_embedding,
        metadata_payload=ticket_metadata,
    )
    session.add(ticket)

    conv.ticket_id = ticket_id
    conv.draft_ticket = None
    conv.updated_at = now_dt

    for trace_item in node_trace:
        node_name = trace_item.get("node", "agent")
        session.add(
            TicketEvent(
                id=str(uuid.uuid4()),
                company_id=company_id,
                ticket_id=ticket_id,
                event_type=f"pipeline_node_{node_name}",
                actor_type="agent",
                actor_id=trace_item.get("actor_id") or f"{node_name}_agent",
                payload={
                    "node": node_name,
                    "timestamp": trace_item.get("timestamp"),
                    "output": trace_item.get("output", {}),
                },
            )
        )

    session.add(
        TicketEvent(
            id=str(uuid.uuid4()),
            company_id=company_id,
            ticket_id=ticket_id,
            event_type="ticket_assembled_phase3",
            actor_type="agent",
            actor_id="ticket_agent",
            payload={
                "verdict": "eligible",
                "category": category,
                "severity": severity,
                "cited_clause_refs": cited_refs,
                "suggested_path": suggested_path,
                "similar_cases": [c.get("ticket_id") for c in similar_cases if isinstance(c, dict)],
                "patterns": patterns_detected,
                "confirmed_by_employee": True,
            },
        )
    )
    logger.info(f"Created confirmed ticket {ticket_id} ({severity}) for employee {employee_id}")
    return ticket_id, ticket_sla_deadline, _sla_hours_for_severity(severity)


@router.post("/conversations/{conversation_id}/submit-ticket")
async def submit_conversation_ticket(
    conversation_id: str,
    current_user: CurrentUser = Depends(require_role("employee", "hr_reviewer")),
    db: AsyncSession = Depends(get_db),
):
    """
    Explicit employee confirmation gate: submits a formal HR ticket ONLY after
    the user confirms raising the eligible draft ticket from the conversation.
    """
    conv = (
        await db.execute(
            select(Conversation).where(
                Conversation.id == conversation_id,
                Conversation.company_id == current_user.company_id,
            )
        )
    ).scalar_one_or_none()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    if current_user.auth_role == "employee" and conv.employee_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You may only submit tickets for your own conversations.",
        )

    if conv.ticket_id:
        existing_t = (
            await db.execute(
                select(Ticket).where(
                    Ticket.id == conv.ticket_id,
                    Ticket.company_id == current_user.company_id,
                )
            )
        ).scalar_one_or_none()
        return {
            "status": "already_submitted",
            "conversation_id": conv.id,
            "ticket_id": conv.ticket_id,
            "sla_deadline": existing_t.sla_deadline.isoformat() if existing_t and existing_t.sla_deadline else None,
            "sla_hours": _sla_hours_for_severity(existing_t.severity if existing_t else "moderate"),
        }

    draft = conv.draft_ticket if isinstance(conv.draft_ticket, dict) else None
    if not draft:
        raise HTTPException(
            status_code=400,
            detail="No eligible draft ticket is pending confirmation for this conversation.",
        )

    ticket_id, sla_deadline, sla_hours = await _create_ticket_from_draft(
        session=db,
        conv=conv,
        draft=draft,
        employee_id=conv.employee_id,
        company_id=current_user.company_id,
    )
    transcript = list(conv.transcript) if isinstance(conv.transcript, list) else []
    transcript.append({
        "role": "assistant",
        "content": f"Your HR ticket **{ticket_id}** has been submitted to HR for review.",
    })
    conv.transcript = transcript
    await db.commit()

    return {
        "status": "submitted",
        "conversation_id": conv.id,
        "ticket_id": ticket_id,
        "sla_deadline": sla_deadline.isoformat() if sla_deadline else None,
        "sla_hours": sla_hours,
        "severity": draft.get("severity"),
        "category": draft.get("category"),
    }


class HumanReviewRequest(BaseModel):
    employee_id: str
    conversation_id: str
    reason: Optional[str] = "Employee requested human review of automated ineligibility determination."


@router.post("/chat/audit-review")
async def request_human_review(
    req: HumanReviewRequest,
    current_user: CurrentUser = Depends(require_role("employee", "hr_reviewer")),
    db: AsyncSession = Depends(get_db)
):
    """
    Audit log endpoint triggered when an employee requests human review of an ineligible verdict.
    Inserts an append-only row into ticket_events.
    """
    if current_user.auth_role == "employee" and req.employee_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Employees may only request human review for their own account."
        )
    event_id = str(uuid.uuid4())
    audit_event = TicketEvent(
        id=event_id,
        company_id=current_user.company_id,
        ticket_id=None,
        event_type="human_review_requested",
        actor_type="employee",
        actor_id=req.employee_id,
        payload={
            "conversation_id": req.conversation_id,
            "reason": req.reason,
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
    )
    db.add(audit_event)
    await db.commit()

    logger.info(f"Human review audit event logged: {event_id} for employee {req.employee_id}")
    return {
        "status": "success",
        "event_id": event_id,
        "message": "Human review request logged successfully. An HR representative has been notified."
    }


ALLOWED_EVIDENCE_EXTENSIONS = {
    ".pdf", ".png", ".jpg", ".jpeg", ".gif", ".webp",
    ".txt", ".md", ".doc", ".docx", ".csv", ".log",
}

ALLOWED_EVIDENCE_MIME_PREFIXES = (
    "application/pdf",
    "image/png",
    "image/jpeg",
    "image/gif",
    "image/webp",
    "text/plain",
    "text/markdown",
    "text/csv",
    "application/msword",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/octet-stream",
)


def _save_evidence_bytes(
    original_filename: str,
    content: bytes,
    content_type: str,
    company_id: str,
) -> Dict[str, Any]:
    safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", os.path.basename(original_filename or "evidence.bin"))
    ext = os.path.splitext(safe_name)[1].lower()
    if ext not in ALLOWED_EVIDENCE_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"File type '{ext or 'unknown'}' is not allowed. "
                f"Permitted types: {', '.join(sorted(ALLOWED_EVIDENCE_EXTENSIONS))}."
            ),
        )
    normalized_ct = (content_type or "application/octet-stream").split(";")[0].strip().lower()
    if normalized_ct and normalized_ct not in ALLOWED_EVIDENCE_MIME_PREFIXES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Content type '{normalized_ct}' is not permitted for evidence uploads.",
        )

    safe_company = re.sub(r"[^A-Za-z0-9_-]", "", company_id or "") or "default"
    company_dir = (EVIDENCE_UPLOAD_DIR / safe_company).resolve()
    if not company_dir.is_relative_to(EVIDENCE_UPLOAD_DIR.resolve()):
        raise HTTPException(status_code=400, detail="Invalid company upload path.")
    company_dir.mkdir(parents=True, exist_ok=True)

    file_id = str(uuid.uuid4())
    stored_name = f"{file_id}_{safe_name}"
    dest = (company_dir / stored_name).resolve()
    if not dest.is_relative_to(company_dir):
        raise HTTPException(status_code=400, detail="Invalid file destination.")
    dest.write_bytes(content)
    return {
        "id": file_id,
        "filename": stored_name,
        "original_name": safe_name,
        "size_bytes": len(content),
        "content_type": normalized_ct,
        "company_id": safe_company,
    }


def _parse_single_file_multipart(content_type: str, body: bytes) -> Tuple[Optional[str], Optional[bytes], str]:
    header_block = f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode("latin-1")
    msg = BytesParser(policy=email_default_policy).parsebytes(header_block + body)
    if msg.is_multipart():
        for part in msg.iter_parts():
            if part.get_param("name", header="content-disposition") == "file":
                return (
                    part.get_filename(),
                    part.get_payload(decode=True),
                    part.get_content_type() or "application/octet-stream",
                )
    return None, None, "application/octet-stream"


_HAS_MULTIPART = (
    importlib.util.find_spec("python_multipart") is not None
    or importlib.util.find_spec("multipart") is not None
)

if _HAS_MULTIPART:
    @router.post("/chat/upload-evidence")
    async def upload_evidence_file(
        file: UploadFile = File(...),
        current_user: CurrentUser = Depends(require_role("employee", "hr_reviewer")),
    ):
        content = await file.read()
        if len(content) > 15 * 1024 * 1024:
            raise HTTPException(status_code=400, detail="File exceeds 15 MB limit.")
        return _save_evidence_bytes(
            file.filename or "evidence.bin",
            content,
            file.content_type or "application/octet-stream",
            company_id=current_user.company_id,
        )
else:
    @router.post("/chat/upload-evidence")
    async def upload_evidence_file(
        request: Request,
        current_user: CurrentUser = Depends(require_role("employee", "hr_reviewer")),
    ):
        ct = request.headers.get("content-type", "")
        if "multipart/form-data" not in ct.lower():
            raise HTTPException(status_code=400, detail="Expected multipart/form-data.")
        body = await request.body()
        if len(body) > 16 * 1024 * 1024:
            raise HTTPException(status_code=400, detail="File exceeds 15 MB limit.")
        fname, fbytes, ftype = _parse_single_file_multipart(ct, body)
        if not fname or fbytes is None:
            raise HTTPException(status_code=400, detail="Form field 'file' is required.")
        return _save_evidence_bytes(fname, fbytes, ftype, company_id=current_user.company_id)


@router.websocket("/ws/chat")
async def websocket_chat_endpoint(
    websocket: WebSocket,
    token: Optional[str] = Query(default=None),
):
    """
    Real-time streaming WebSocket endpoint for employee intake and eligibility arbitration.
    Requires a valid JWT token (?token=...) for employee or hr_reviewer roles.
    """
    if not token:
        await websocket.close(code=4401, reason="Authentication token required")
        return

    try:
        async with AsyncSessionLocal() as auth_session:
            ws_user = await resolve_user_from_token(token, auth_session)
    except HTTPException:
        await websocket.close(code=4401, reason="Invalid or expired token")
        return

    if ws_user.auth_role not in ("employee", "hr_reviewer"):
        await websocket.close(code=4403, reason="Role not permitted for intake chat")
        return

    await websocket.accept()
    logger.info(f"WebSocket client connected to /ws/chat as {ws_user.id} ({ws_user.auth_role})")

    conversation_id: Optional[str] = None
    turns_count = 0
    message_history = []
    session_ticket_id: Optional[str] = None
    awaiting_clarification: bool = False
    awaiting_evidence_followup: bool = False
    persisted_verdict: str = "needs_info"
    persisted_facts: Dict[str, Any] = {}
    persisted_retrieved_chunks: list = []
    persisted_cited_refs: list = []
    persisted_category: str = "Formal Policy Grievance"
    persisted_severity: str = "minor"
    persisted_severity_rationale: str = ""
    persisted_aggravating_factors: list = []
    persisted_top_score: float = 0.0
    persisted_confidence_cls: str = "Low"
    persisted_evidence: Dict[str, Any] = {
        "dates": "Not specified",
        "witnesses": "None named",
        "written_records": "None mentioned",
        "prior_reports": "Not specified",
        "desired_outcome": "Resolution requested",
        "files": []
    }

    try:
        while True:
            raw_data = await websocket.receive_text()
            try:
                payload = json.loads(raw_data)
            except Exception:
                await websocket.send_json({"type": "error", "data": "Invalid JSON format."})
                continue

            user_message = payload.get("message", "").strip()
            requested_emp_id = payload.get("employee_id", ws_user.id).strip()
            employee_id = ws_user.id if ws_user.auth_role == "employee" else (requested_emp_id or ws_user.id)
            client_conv_id = payload.get("conversation_id")
            uploaded_files = payload.get("files", []) or []

            if not user_message and uploaded_files:
                file_labels = [
                    f.get("original_name") or f.get("filename") or str(f) if isinstance(f, dict) else str(f)
                    for f in uploaded_files
                ]
                user_message = f"Attached supporting file(s): {', '.join(file_labels)}"

            if not user_message:
                continue

            if uploaded_files:
                existing_files = list(persisted_evidence.get("files", []))
                existing_keys = {
                    (f.get("id") or f.get("filename") or str(f)) if isinstance(f, dict) else str(f)
                    for f in existing_files
                }
                for uf in uploaded_files:
                    key = (uf.get("id") or uf.get("filename") or str(uf)) if isinstance(uf, dict) else str(uf)
                    if key not in existing_keys:
                        existing_files.append(uf)
                        existing_keys.add(key)
                persisted_evidence["files"] = existing_files

            # Start a fresh evaluation context if:
            # 1) Client explicitly requested a new conversation (conversation_id is null or new_query=true)
            # 2) Previous topic already concluded (ineligible / needs_info without active clarification / evidence complete)
            is_fresh_topic = (
                bool(payload.get("new_query"))
                or (client_conv_id is None and conversation_id is not None)
                or (
                    conversation_id is not None
                    and not awaiting_clarification
                    and not awaiting_evidence_followup
                )
            )

            if is_fresh_topic:
                conversation_id = None
                turns_count = 0
                message_history = []
                session_ticket_id = None
                awaiting_clarification = False
                awaiting_evidence_followup = False
                persisted_verdict = "needs_info"
                persisted_facts = {}
                persisted_retrieved_chunks = []
                persisted_cited_refs = []
                persisted_category = "Formal Policy Grievance"
                persisted_severity = "minor"
                persisted_severity_rationale = ""
                persisted_aggravating_factors = []
                persisted_top_score = 0.0
                persisted_confidence_cls = "Low"
                persisted_evidence = {
                    "dates": "Not specified",
                    "witnesses": "None named",
                    "written_records": "None mentioned",
                    "prior_reports": "Not specified",
                    "desired_outcome": "Resolution requested",
                    "files": []
                }
                if uploaded_files:
                    persisted_evidence["files"] = list(uploaded_files)

            # Load or initialize conversation session with strict ownership verification
            if client_conv_id and client_conv_id != conversation_id:
                async with AsyncSessionLocal() as conv_check_session:
                    existing_c = (
                        await conv_check_session.execute(
                            select(Conversation).where(Conversation.id == client_conv_id)
                        )
                    ).scalar_one_or_none()
                    if existing_c:
                        if existing_c.company_id != ws_user.company_id or existing_c.employee_id != ws_user.id:
                            await websocket.send_json({
                                "type": "error",
                                "data": "Access denied: you cannot open another user's conversation.",
                            })
                            continue
                        conversation_id = existing_c.id
                        message_history = list(existing_c.transcript) if isinstance(existing_c.transcript, list) else []
                        session_ticket_id = existing_c.ticket_id
                    else:
                        conversation_id = client_conv_id
            elif not conversation_id:
                conversation_id = client_conv_id or str(uuid.uuid4())

            # Check if user is confirming or declining a pending draft ticket on this conversation
            normalized_msg = user_message.strip().lower()
            requested_action = (payload.get("action") or "").strip().lower()
            if conversation_id and not session_ticket_id:
                async with AsyncSessionLocal() as draft_session:
                    draft_conv = (
                        await draft_session.execute(
                            select(Conversation).where(
                                Conversation.id == conversation_id,
                                Conversation.company_id == ws_user.company_id,
                            )
                        )
                    ).scalar_one_or_none()
                    pending_draft = (
                        draft_conv.draft_ticket
                        if draft_conv and isinstance(draft_conv.draft_ticket, dict) and not draft_conv.ticket_id
                        else None
                    )
                    if pending_draft and (requested_action == "confirm_ticket" or normalized_msg in _CONFIRM_TICKET_PHRASES):
                        message_history.append({"role": "user", "content": user_message})
                        new_tid, new_sla_dl, new_sla_hrs = await _create_ticket_from_draft(
                            session=draft_session,
                            conv=draft_conv,
                            draft=pending_draft,
                            employee_id=employee_id,
                            company_id=ws_user.company_id,
                        )
                        session_ticket_id = new_tid
                        confirm_msg = (
                            f"Your formal HR ticket **{new_tid}** has been submitted to HR for review "
                            f"(Severity: **{(pending_draft.get('severity') or 'moderate').upper()}**, "
                            f"Category: **{pending_draft.get('category') or 'Formal Policy Grievance'}**)."
                        )
                        message_history.append({"role": "assistant", "content": confirm_msg})
                        draft_conv.transcript = message_history
                        await draft_session.commit()

                        await websocket.send_json({"type": "stream_start"})
                        await websocket.send_json({"type": "token", "data": confirm_msg})
                        await websocket.send_json({"type": "stream_end"})
                        await websocket.send_json({
                            "type": "verdict",
                            "conversation_id": conversation_id,
                            "is_clarifying": False,
                            "verdict": "eligible",
                            "ticket_id": new_tid,
                            "can_submit_ticket": False,
                            "awaiting_ticket_confirmation": False,
                            "sla_deadline": new_sla_dl.isoformat() if new_sla_dl else None,
                            "sla_hours": new_sla_hrs,
                            "category": pending_draft.get("category"),
                            "severity": pending_draft.get("severity"),
                            "cited_clause_refs": pending_draft.get("cited_clause_refs", []),
                            "retrieved_chunks": persisted_retrieved_chunks,
                            "final_summary": pending_draft.get("summary"),
                            "full_text": confirm_msg,
                        })
                        continue

                    if pending_draft and (requested_action == "decline_ticket" or normalized_msg in _DECLINE_TICKET_PHRASES):
                        message_history.append({"role": "user", "content": user_message})
                        decline_msg = (
                            "Understood — no ticket has been submitted to HR. "
                            "If you change your mind, you can click **Yes, Raise Ticket to HR** below or reply **Yes, raise ticket** anytime."
                        )
                        message_history.append({"role": "assistant", "content": decline_msg})
                        draft_conv.transcript = message_history
                        draft_conv.updated_at = datetime.now(timezone.utc)
                        await draft_session.commit()

                        await websocket.send_json({"type": "stream_start"})
                        await websocket.send_json({"type": "token", "data": decline_msg})
                        await websocket.send_json({"type": "stream_end"})
                        await websocket.send_json({
                            "type": "verdict",
                            "conversation_id": conversation_id,
                            "is_clarifying": False,
                            "verdict": "eligible",
                            "ticket_id": None,
                            "can_submit_ticket": True,
                            "awaiting_ticket_confirmation": True,
                            "sla_deadline": None,
                            "sla_hours": _sla_hours_for_severity(pending_draft.get("severity")),
                            "category": pending_draft.get("category"),
                            "severity": pending_draft.get("severity"),
                            "cited_clause_refs": pending_draft.get("cited_clause_refs", []),
                            "retrieved_chunks": persisted_retrieved_chunks,
                            "final_summary": pending_draft.get("summary"),
                            "full_text": decline_msg,
                        })
                        continue

            # Append user message
            message_history.append({"role": "user", "content": user_message})

            # Send status update
            await websocket.send_json({
                "type": "status",
                "data": "Analyzing report and searching governing policies...",
                "conversation_id": conversation_id
            })

            # Prepare initial state for LangGraph Unified Pipeline (Agents 1 -> 4)
            state_input: PipelineState = {
                "conversation_id": conversation_id,
                "employee_id": employee_id,
                "company_id": ws_user.company_id,
                "messages": message_history,
                "user_latest_message": user_message,
                "extracted_facts": dict(persisted_facts),
                "missing_info": [],
                "retrieved_chunks": list(persisted_retrieved_chunks),
                "verdict": persisted_verdict,
                "cited_clause_refs": list(persisted_cited_refs),
                "explanation": "",
                "turns_count": turns_count,
                "is_clarifying": False,
                "retry_count": 0,
                "similarity_threshold": payload.get("similarity_threshold"),
                "top_similarity_score": persisted_top_score,
                "confidence_classification": persisted_confidence_cls,
                "problem_solver_triggered": False,
                "category": persisted_category,
                "severity": persisted_severity,
                "severity_rationale": persisted_severity_rationale,
                "aggravating_factors": list(persisted_aggravating_factors),
                "evidence": dict(persisted_evidence),
                "evidence_complete": False,
                "evidence_question": "",
                "similar_cases": [],
                "patterns_detected": [],
                "suggested_path": "Informal Conversation",
                "path_label": "RECOMMENDATION ONLY - REQUIRES HR REVIEWER APPROVAL",
                "path_rationale": "",
                "action_items": [],
                "final_ticket_summary": "",
                "ticket_id": session_ticket_id,
                "node_trace": []
            }

            # Run LangGraph pipeline
            logger.info(f"Invoking multi-agent pipeline for employee {employee_id}...")
            final_state = await pipeline_app.ainvoke(state_input)

            verdict = final_state.get("verdict", "needs_info")
            explanation = final_state.get("explanation", "")
            cited_refs = final_state.get("cited_clause_refs", [])
            retrieved = final_state.get("retrieved_chunks", [])
            is_clarifying = final_state.get("is_clarifying", False)
            turns_count = final_state.get("turns_count", turns_count)
            top_score = float(final_state.get("top_similarity_score", persisted_top_score))
            confidence_cls = final_state.get("confidence_classification") or classify_similarity_score(top_score)
            problem_solver_triggered = bool(final_state.get("problem_solver_triggered", verdict == "eligible"))

            # Phase 3 agent outputs
            category = final_state.get("category", "General Grievance")
            severity = final_state.get("severity", "moderate")
            severity_rationale = final_state.get("severity_rationale", "")
            aggravating_factors = final_state.get("aggravating_factors", [])
            evidence = final_state.get("evidence", {})
            evidence_complete = bool(final_state.get("evidence_complete", False))
            if evidence:
                persisted_evidence = dict(evidence)
            persisted_verdict = verdict
            persisted_facts = dict(final_state.get("extracted_facts", persisted_facts))
            persisted_retrieved_chunks = list(retrieved)
            persisted_cited_refs = list(cited_refs)
            persisted_category = category
            persisted_severity = severity
            persisted_severity_rationale = severity_rationale
            persisted_aggravating_factors = list(aggravating_factors)
            persisted_top_score = top_score
            persisted_confidence_cls = confidence_cls
            awaiting_clarification = bool(is_clarifying)
            awaiting_evidence_followup = bool(verdict == "eligible" and not evidence_complete)
            similar_cases = final_state.get("similar_cases", [])
            patterns_detected = final_state.get("patterns_detected", [])
            suggested_path = final_state.get("suggested_path", "")
            path_rationale = final_state.get("path_rationale", "")
            final_summary = final_state.get("final_ticket_summary", "")

            # If evidence follow-up question is active, include in conversation
            evidence_question = final_state.get("evidence_question", "")
            if verdict == "eligible" and evidence_question:
                explanation = f"{explanation}\n\n---\n**Investigation Checklist Follow-up:**\n{evidence_question}"

            if not is_clarifying and verdict == "eligible" and not session_ticket_id:
                explanation = (
                    f"{explanation}\n\n---\n**Confirm HR Ticket Submission:**\n"
                    f"This issue is eligible to be raised as a formal HR ticket. "
                    f"Would you like to submit this ticket to HR now? "
                    f"Click **Yes, Raise Ticket to HR** below or reply **Yes, raise ticket** to submit."
                )

            # Append assistant response to memory
            message_history.append({"role": "assistant", "content": explanation})

            # Stream response message chunks
            await websocket.send_json({
                "type": "stream_start"
            })

            # Simulate natural token stream to UI
            chunk_size = 12
            words = explanation.split(" ")
            for i in range(0, len(words), chunk_size):
                sub_text = " ".join(words[i:i + chunk_size]) + " "
                await websocket.send_json({
                    "type": "token",
                    "data": sub_text
                })

            await websocket.send_json({
                "type": "stream_end"
            })

            ticket_id = session_ticket_id
            ticket_sla_deadline = None
            sla_hours_map = {
                "severe": settings.SLA_HOURS_SEVERE,
                "moderate": settings.SLA_HOURS_MODERATE,
                "minor": settings.SLA_HOURS_MINOR,
            }
            ticket_sla_hours = sla_hours_map.get((severity or "minor").lower(), settings.SLA_HOURS_MINOR)

            # Persistence & Event Logging in PostgreSQL
            async with AsyncSessionLocal() as session:
                async with session.begin():
                    # 1. Update or create Conversation record
                    conv_stmt = select(Conversation).where(
                        Conversation.id == conversation_id,
                        Conversation.company_id == ws_user.company_id,
                    )
                    conv_res = await session.execute(conv_stmt)
                    existing_conv = conv_res.scalar_one_or_none()
                    new_conv = None

                    if existing_conv:
                        if existing_conv.employee_id != employee_id and ws_user.auth_role == "employee":
                            raise HTTPException(status_code=403, detail="Conversation ownership violation.")
                        existing_conv.transcript = message_history
                        existing_conv.updated_at = datetime.now(timezone.utc)
                        if not existing_conv.title or existing_conv.title == "New Conversation":
                            existing_conv.title = _make_conversation_title(user_message)
                    else:
                        now_conv = datetime.now(timezone.utc)
                        new_conv = Conversation(
                            id=conversation_id,
                            company_id=ws_user.company_id,
                            employee_id=employee_id,
                            title=_make_conversation_title(user_message),
                            transcript=message_history,
                            created_at=now_conv,
                            updated_at=now_conv,
                        )
                        session.add(new_conv)

                    # 2. Check if a decision was made (not clarifying)
                    if not is_clarifying:
                        # Get active policy version id for this company only
                        pv_stmt = (
                            select(PolicyVersion.id)
                            .where(
                                PolicyVersion.is_active == True,
                                PolicyVersion.company_id == ws_user.company_id,
                            )
                            .limit(1)
                        )
                        pv_res = await session.execute(pv_stmt)
                        active_pv_id = pv_res.scalar_one_or_none() or "system_default"

                        if verdict == "eligible":
                            ticket_summary = final_summary or user_message[:500]
                            ticket_embedding = embed_text(ticket_summary)
                            ticket_metadata = {
                                "extracted_facts": persisted_facts,
                                "cited_clause_refs": cited_refs,
                                "cited_clause_scores": {
                                    c["clause_ref"]: {
                                        "similarity_score": c.get("similarity_score", top_score),
                                        "classification": c.get("classification")
                                        or classify_similarity_score(c.get("similarity_score", top_score)),
                                    }
                                    for c in retrieved
                                    if c.get("clause_ref") in cited_refs
                                },
                                "top_similarity_score": top_score,
                                "confidence_classification": confidence_cls,
                                "problem_solver_triggered": problem_solver_triggered,
                                "severity_rationale": severity_rationale,
                                "aggravating_factors": aggravating_factors,
                                "evidence": evidence,
                                "evidence_complete": evidence_complete,
                                "patterns_detected": patterns_detected,
                                "suggested_path": suggested_path,
                                "path_label": "RECOMMENDATION ONLY - REQUIRES HR REVIEWER APPROVAL",
                                "path_rationale": path_rationale,
                                "action_items": final_state.get("action_items", []),
                                "similar_cases_count": len(similar_cases)
                            }

                            if not session_ticket_id:
                                # Store assembled draft on conversation; wait for explicit employee confirmation before creating HR ticket
                                draft_payload = {
                                    "severity": severity,
                                    "category": category,
                                    "summary": ticket_summary,
                                    "policy_version_id": active_pv_id,
                                    "metadata_payload": ticket_metadata,
                                    "node_trace": final_state.get("node_trace", []),
                                    "cited_clause_refs": cited_refs,
                                    "suggested_path": suggested_path,
                                    "similar_cases": similar_cases,
                                    "patterns_detected": patterns_detected,
                                }
                                if existing_conv:
                                    existing_conv.draft_ticket = draft_payload
                                elif new_conv:
                                    new_conv.draft_ticket = draft_payload
                                logger.info(f"Assembled eligible draft ticket for conversation {conversation_id}; awaiting employee confirmation.")
                            else:
                                # Update existing ticket with newly gathered evidence & summary
                                t_stmt = select(Ticket).where(Ticket.id == session_ticket_id)
                                t_res = await session.execute(t_stmt)
                                existing_ticket = t_res.scalar_one_or_none()
                                if existing_ticket:
                                    existing_ticket.severity = severity
                                    existing_ticket.category = category
                                    existing_ticket.summary = ticket_summary
                                    existing_ticket.embedding = ticket_embedding
                                    existing_ticket.metadata_payload = ticket_metadata
                                    ticket_sla_deadline = existing_ticket.sla_deadline

                                event = TicketEvent(
                                    id=str(uuid.uuid4()),
                                    company_id=ws_user.company_id,
                                    ticket_id=session_ticket_id,
                                    event_type="ticket_evidence_updated",
                                    actor_type="agent",
                                    actor_id="resolution_evidence_agent",
                                    payload={
                                        "evidence": evidence,
                                        "evidence_complete": final_state.get("evidence_complete", False)
                                    }
                                )
                                session.add(event)
                                logger.info(f"Updated ticket {session_ticket_id} with follow-up evidence for employee {employee_id}")

                        elif verdict == "ineligible":
                            # Rule: insert append-only row into ticket_events with event_type 'ineligibility_logged' (no ticket)
                            event = TicketEvent(
                                id=str(uuid.uuid4()),
                                company_id=ws_user.company_id,
                                ticket_id=None,
                                event_type="ineligibility_logged",
                                actor_type="agent",
                                actor_id="intake_agent",
                                payload={
                                    "conversation_id": conversation_id,
                                    "employee_id": employee_id,
                                    "verdict": "ineligible",
                                    "cited_clause_refs": cited_refs,
                                    "reason": final_state.get("extracted_facts", {}).get("what", user_message)
                                }
                            )
                            session.add(event)
                            logger.info(f"Logged ineligibility event for employee {employee_id}")

            # Send complete verdict payload to client
            await websocket.send_json({
                "type": "verdict",
                "conversation_id": conversation_id,
                "is_clarifying": is_clarifying,
                "verdict": verdict,
                "extracted_facts": persisted_facts,
                "cited_clause_refs": cited_refs,
                "retrieved_chunks": retrieved,
                "top_similarity_score": top_score,
                "confidence_classification": confidence_cls,
                "problem_solver_triggered": problem_solver_triggered,
                "scoring": get_scoring_config(),
                "ticket_id": ticket_id,
                "can_submit_ticket": bool(not is_clarifying and verdict == "eligible" and not ticket_id),
                "awaiting_ticket_confirmation": bool(not is_clarifying and verdict == "eligible" and not ticket_id),
                "sla_deadline": ticket_sla_deadline.isoformat() if ticket_sla_deadline else None,
                "sla_hours": ticket_sla_hours if verdict == "eligible" else None,
                "turns_count": turns_count,
                "full_text": explanation,
                # Phase 3 payload extensions
                "category": category,
                "severity": severity,
                "severity_rationale": severity_rationale,
                "aggravating_factors": aggravating_factors,
                "evidence": evidence,
                "evidence_complete": evidence_complete,
                "similar_cases": similar_cases,
                "patterns_detected": patterns_detected,
                "suggested_path": suggested_path,
                "path_label": "RECOMMENDATION ONLY - REQUIRES HR REVIEWER APPROVAL",
                "path_rationale": path_rationale,
                "action_items": final_state.get("action_items", []),
                "final_summary": final_summary
            })

    except WebSocketDisconnect:
        logger.info(f"WebSocket client disconnected for conversation {conversation_id}")
    except Exception as e:
        logger.error(f"WebSocket handling error: {e}", exc_info=True)
        try:
            await websocket.send_json({
                "type": "error",
                "data": USER_FRIENDLY_CHAT_ERROR
            })
        except Exception:
            pass
