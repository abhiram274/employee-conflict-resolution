import asyncio
import copy
import json
import re
import uuid
import logging
from datetime import datetime, timezone
from typing import TypedDict, List, Dict, Any, Optional

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import StateGraph, END

from api.config import settings
from api.prompts import (
    EXTRACT_FACTS_SYSTEM_PROMPT,
    CLARIFY_SYSTEM_PROMPT,
    DECIDE_SYSTEM_PROMPT,
    RESPOND_SYSTEM_PROMPT,
    COMPLIANCE_SEVERITY_SYSTEM_PROMPT,
    RESOLUTION_EVIDENCE_SYSTEM_PROMPT,
    TICKET_HISTORY_SYSTEM_PROMPT,
)
from sqlalchemy import select
from api.services.retrieval import search_policy, search_similar_tickets
from api.services.llm_client import invoke_llm_json_with_retry, invoke_llm_with_retry
from api.services.scoring import (
    classify_similarity_score,
    meets_problem_solver_threshold,
)
from api.database import AsyncSessionLocal
from api.models import Employee, TicketEvent

logger = logging.getLogger("pipeline_orchestrator")


# -------------------------------------------------------------
# Pipeline State Definition (Unified Across All 4 Agents)
# -------------------------------------------------------------
class PipelineState(TypedDict):
    # Session & Identity
    conversation_id: str
    employee_id: str
    company_id: Optional[str]
    messages: List[Dict[str, str]]
    user_latest_message: str

    # Agent 1: Intake & Eligibility
    extracted_facts: Dict[str, Any]
    missing_info: List[str]
    retrieved_chunks: List[Dict[str, Any]]
    verdict: str  # "eligible" | "ineligible" | "needs_info"
    cited_clause_refs: List[str]
    explanation: str
    turns_count: int
    is_clarifying: bool
    retry_count: int
    similarity_threshold: Optional[float]
    top_similarity_score: float
    confidence_classification: str
    problem_solver_triggered: bool

    # Agent 2: Compliance & Severity
    category: str
    severity: str  # "minor" | "moderate" | "severe"
    severity_rationale: str
    aggravating_factors: List[str]

    # Agent 3: Resolution & Evidence
    evidence: Dict[str, Any]  # dates, witnesses, written_records, prior_reports, desired_outcome, files
    evidence_complete: bool
    evidence_question: str

    # Agent 4: Ticket & History
    similar_cases: List[Dict[str, Any]]
    patterns_detected: List[str]
    suggested_path: str
    path_label: str
    path_rationale: str
    action_items: List[str]
    final_ticket_summary: str
    ticket_id: Optional[str]
    node_trace: List[Dict[str, Any]]


def is_valid_key(key: Optional[str]) -> bool:
    if not key:
        return False
    k = key.strip()
    return bool(k and not k.startswith("your_") and len(k) > 10)


def get_llm():
    """Initializes and returns the configured hosted LLM client."""
    provider = settings.LLM_PROVIDER.lower()
    if provider == "gemini" and is_valid_key(settings.GEMINI_API_KEY):
        from langchain_google_genai import ChatGoogleGenerativeAI
        return ChatGoogleGenerativeAI(
            model=settings.GEMINI_MODEL,
            google_api_key=settings.GEMINI_API_KEY,
            temperature=0.1
        )
    elif (provider == "openai" or is_valid_key(settings.OPENAI_API_KEY)) and is_valid_key(settings.OPENAI_API_KEY):
        from langchain_openai import ChatOpenAI
        return ChatOpenAI(
            model=settings.OPENAI_MODEL,
            api_key=settings.OPENAI_API_KEY,
            base_url=settings.OPENAI_BASE_URL,
            temperature=0.1
        )
    return None


def clean_json_text(text: str) -> str:
    """Strips markdown code blocks and whitespace from LLM output."""
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


def _extract_facts_from_text(combined_text: str) -> Dict[str, Any]:
    """
    Deterministic NLP/pattern-based structured fact extractor used when no external LLM key is active.
    Extracts real what, who, when, where values from the employee's actual words.
    """
    text = combined_text.strip()
    lower = text.lower()

    who_matches = []
    role_pattern = re.compile(
        r"\b(?:my\s+|the\s+|a\s+|an\s+)?(engineering\s+director|engineering\s+manager|team\s+lead|group\s+product\s+lead|project\s+lead|manager|supervisor|director|vp|vice\s+president|hr|coworker|co-worker|colleague|teammate|boss|operator|contractor)\b",
        re.IGNORECASE,
    )
    for m in role_pattern.finditer(text):
        val = m.group(0).strip()
        if val.lower() not in [w.lower() for w in who_matches]:
            who_matches.append(val)
    who = ", ".join(who_matches[:2]) if who_matches else "Unspecified workplace party"

    when_patterns = [
        r"\b(?:january|february|march|april|may|june|july|august|september|october|november|december)\s+\d{1,2}(?:,\s*\d{4})?\b",
        r"\b\d{4}-\d{2}-\d{2}\b",
        r"\b(?:yesterday|today|this\s+morning|last\s+night|last\s+week|this\s+week|next\s+month|last\s+month|recently|ongoing|daily|every\s+day|repeatedly)\b",
        r"\b(?:for\s+the\s+past|over\s+the\s+past|past|for)\s+\d+\s+(?:day|days|week|weeks|month|months)\b",
        r"\b\d+\s+(?:day|days|week|weeks|hours)\s+(?:before|ago)\b",
    ]
    when_found = []
    for pat in when_patterns:
        for m in re.finditer(pat, text, re.IGNORECASE):
            val = m.group(0).strip()
            if val.lower() not in [w.lower() for w in when_found]:
                when_found.append(val)
    when = ", ".join(when_found[:2]) if when_found else "Not specified"

    where_patterns = [
        r"\b(?:slack|microsoft\s+teams|teams\s+channel|email|zoom|google\s+meet|1[:\-]1\s+meeting|standup\s+meeting|sprint\s+review|planning\s+meeting|public\s+meetings?|open\s+office|parking\s+garage|offsite\s+conference|manufacturing\s+floor|remote|hybrid|in-person|office)\b"
    ]
    where_found = []
    for pat in where_patterns:
        for m in re.finditer(pat, text, re.IGNORECASE):
            val = m.group(0).strip()
            if val.lower() not in [w.lower() for w in where_found]:
                where_found.append(val)
    where = ", ".join(where_found[:2]) if where_found else "Workplace"

    missing_critical: List[str] = []
    words = text.split()
    if len(words) < 7:
        missing_critical.append("what specifically happened and who was involved")
    elif not who_matches and not any(k in lower for k in ["company", "policy", "hr", "pay", "overtime", "leave", "pto", "reimburse", "laptop", "it"]):
        missing_critical.append("who was involved (role or reporting relationship)")

    return {
        "what": text,
        "who": who,
        "when": when,
        "where": where,
        "missing_critical_info": missing_critical,
    }


async def record_audit_event(
    node_name: str,
    output_data: Dict[str, Any],
    ticket_id: Optional[str],
    actor_id: str,
    state: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    """
    Writes an append-only row to ticket_events at EVERY node boundary.
    Never updates existing rows. Also appends to in-state node_trace so
    newly created tickets can persist the full pre-creation node trace cleanly.
    """
    ts = datetime.now(timezone.utc).isoformat()
    safe_output = copy.deepcopy({k: v for k, v in (output_data or {}).items() if k != "node_trace"})
    trace = list((state or {}).get("node_trace") or [])
    trace_entry = {
        "node": node_name,
        "actor_id": actor_id or "system_agent",
        "timestamp": ts,
        "output": safe_output,
    }
    trace.append(trace_entry)

    async def _write():
        async with AsyncSessionLocal() as session:
            event = TicketEvent(
                id=str(uuid.uuid4()),
                company_id=(state or {}).get("company_id") or "COMP-ACME",
                ticket_id=ticket_id,
                event_type=f"pipeline_node_{node_name}",
                actor_type="agent",
                actor_id=actor_id or "system_agent",
                payload={
                    "node": node_name,
                    "timestamp": ts,
                    "output": safe_output
                }
            )
            session.add(event)
            await session.commit()

    try:
        await asyncio.wait_for(_write(), timeout=3.0)
    except Exception as e:
        logger.warning(f"Could not record audit event for node {node_name}: {e}")
    return trace


# =============================================================
# AGENT 1: INTAKE & ELIGIBILITY NODES
# =============================================================

async def node_extract(state: PipelineState) -> Dict[str, Any]:
    """
    Extracts structured facts (what, who, when, where) from conversation.
    Prioritizes the latest user query while preserving only relevant clarification context.
    """
    llm = get_llm()
    messages = state.get("messages", [])
    latest_user_msg = (state.get("user_latest_message") or "").strip()
    if not latest_user_msg:
        latest_user_msg = next(
            (m["content"].strip() for m in reversed(messages) if m["role"] == "user" and m.get("content")),
            "",
        )

    turns_count = state.get("turns_count", 0)
    # Only merge prior user turns when actively continuing a clarifying round
    if turns_count > 0 and len(messages) > 1:
        transcript = "\n".join([f"{m['role'].capitalize()}: {m['content']}" for m in messages])
    else:
        transcript = f"User: {latest_user_msg}"

    extracted = None
    if llm:
        prompt_msgs = [
            SystemMessage(content=EXTRACT_FACTS_SYSTEM_PROMPT),
            HumanMessage(
                content=(
                    f"LATEST USER QUERY (PRIORITIZE THIS):\n{latest_user_msg}\n\n"
                    f"Relevant Conversation Context:\n{transcript}"
                )
            ),
        ]
        extracted = await invoke_llm_json_with_retry(
            llm,
            prompt_msgs,
            context_label="pipeline.extract",
        )

    if extracted is None:
        latest_facts = _extract_facts_from_text(latest_user_msg)
        if turns_count > 0:
            user_msgs = [m["content"].strip() for m in messages if m["role"] == "user" and m.get("content")]
            combined_user_msg = " ".join(user_msgs).strip() or latest_user_msg
            combined_facts = _extract_facts_from_text(combined_user_msg)
            # Prioritize latest query's extracted values; only backfill missing fields from clarification history
            extracted = {
                "what": combined_facts["what"],
                "who": (
                    latest_facts["who"]
                    if latest_facts["who"] != "Unspecified workplace party"
                    else combined_facts["who"]
                ),
                "when": (
                    latest_facts["when"]
                    if latest_facts["when"] != "Not specified"
                    else combined_facts["when"]
                ),
                "where": (
                    latest_facts["where"]
                    if latest_facts["where"] != "Workplace"
                    else combined_facts["where"]
                ),
                "missing_critical_info": combined_facts["missing_critical_info"],
            }
        else:
            extracted = latest_facts

    missing_info = extracted.get("missing_critical_info", [])
    if not isinstance(missing_info, list):
        missing_info = [str(missing_info)]

    out = {
        "extracted_facts": {
            "what": extracted.get("what", ""),
            "who": extracted.get("who", ""),
            "when": extracted.get("when", ""),
            "where": extracted.get("where", "")
        },
        "missing_info": missing_info,
        "is_clarifying": False
    }
    out["node_trace"] = await record_audit_event("extract", out, state.get("ticket_id"), state.get("employee_id"), state)
    return out


async def node_clarify(state: PipelineState) -> Dict[str, Any]:
    """Asks ONE focused clarifying question when critical facts are missing."""
    llm = get_llm()
    missing = state.get("missing_info", [])
    messages = state.get("messages", [])
    turns = state.get("turns_count", 0) + 1
    transcript = "\n".join([f"{m['role'].capitalize()}: {m['content']}" for m in messages])

    clarifying_question = None
    if llm:
        prompt_text = CLARIFY_SYSTEM_PROMPT.format(
            missing_info=", ".join(missing),
            conversation_history=transcript
        )
        clarifying_question = await invoke_llm_with_retry(
            llm,
            [HumanMessage(content=prompt_text)],
            context_label="pipeline.clarify",
        )

    if not clarifying_question:
        clarifying_question = f"To help us evaluate this under company policy, could you share a bit more detail regarding {', '.join(missing) if missing else 'what occurred'}?"

    out = {
        "explanation": clarifying_question,
        "verdict": "needs_info",
        "turns_count": turns,
        "is_clarifying": True
    }
    out["node_trace"] = await record_audit_event("clarify", out, state.get("ticket_id"), state.get("employee_id"), state)
    return out


async def node_retrieve(state: PipelineState) -> Dict[str, Any]:
    """Retrieves top-k policy chunks prioritizing the latest user query and extracted facts."""
    facts = state.get("extracted_facts", {})
    latest_msg = (state.get("user_latest_message") or "").strip()
    what = (facts.get("what") or "").strip()
    who = (facts.get("who") or "").strip()
    base_what = what or latest_msg
    who_already_present = bool(who and who.lower() in base_what.lower())
    if (
        who
        and not who_already_present
        and who.lower() not in {"supervisor or peer", "unspecified workplace party", "unknown", "unspecified"}
    ):
        search_query = f"{base_what} involving {who}".strip()
    else:
        search_query = base_what
    search_query = search_query or latest_msg

    retrieved = await search_policy(
        query=search_query,
        k=5,
        company_id=state.get("company_id"),
    )
    out = {"retrieved_chunks": retrieved}
    out["node_trace"] = await record_audit_event("retrieve", {"query": search_query, "num_retrieved": len(retrieved)}, state.get("ticket_id"), state.get("employee_id"), state)
    return out


async def node_decide(state: PipelineState) -> Dict[str, Any]:
    """
    Decides eligibility strictly grounded in retrieved chunks.
    Enforces Citation Verification Guardrail server-side and configurable similarity
    threshold gating before triggering the downstream Problem Solver.
    """
    llm = get_llm()
    retrieved = state.get("retrieved_chunks", [])
    facts = state.get("extracted_facts", {})
    retry_count = state.get("retry_count", 0)
    valid_clause_refs = {c["clause_ref"] for c in retrieved}
    effective_threshold = (
        float(state["similarity_threshold"])
        if state.get("similarity_threshold") is not None
        else float(settings.PROBLEM_SOLVER_SIMILARITY_THRESHOLD)
    )

    chunks_text = "\n\n".join([
        f"Clause [{c['clause_ref']}] {c['title']}:\n{c['content']}"
        for c in retrieved
    ])

    verdict = "needs_info"
    cited_refs = []
    reasoning = "Evaluating policy alignment."
    decision_made = False

    if llm and retrieved:
        prompt_text = DECIDE_SYSTEM_PROMPT.format(
            retrieved_chunks=chunks_text,
            what=facts.get("what", ""),
            who=facts.get("who", ""),
            when=facts.get("when", ""),
            where=facts.get("where", "")
        )
        data = await invoke_llm_json_with_retry(
            llm,
            [HumanMessage(content=prompt_text)],
            context_label="pipeline.decide",
        )
        if data:
            verdict = data.get("verdict", "needs_info")
            cited_refs = data.get("cited_clause_refs", [])
            reasoning = data.get("reasoning", "")
            decision_made = True

    if not decision_made and retrieved:
        top_chunk = retrieved[0]
        score = float(top_chunk.get("similarity_score", 0.0))
        cited_refs = [top_chunk["clause_ref"]]
        what_lower = str(facts.get("what", "")).lower()
        non_policy_markers = ["tabs", "spaces", "code style", "coffee", "lunch", "parking spot", "thermostat", "desk chair"]
        if any(m in what_lower for m in non_policy_markers) or not meets_problem_solver_threshold(score, effective_threshold):
            verdict = "ineligible"
            reasoning = (
                f"The reported issue does not meet the configured policy similarity threshold "
                f"({effective_threshold * 100:.0f}%) for Clause {top_chunk['clause_ref']} ({top_chunk['title']}) "
                f"[match score: {score * 100:.1f}%]."
            )
        else:
            verdict = "eligible"
            reasoning = (
                f"The described facts align with protected workplace standards under "
                f"Clause {top_chunk['clause_ref']} ({top_chunk['title']}) "
                f"[match score: {score * 100:.1f}%, classification: {classify_similarity_score(score)}]."
            )

    # Citation verification guardrail: retry once if LLM cited ungrounded refs, then fail closed
    invalid_citations = [r for r in cited_refs if r not in valid_clause_refs]
    if invalid_citations:
        logger.warning(f"Ungrounded citation detected: {invalid_citations}. Valid: {valid_clause_refs}")
        if retry_count == 0 and llm and retrieved:
            retry_count += 1
            retry_prompt = (
                f"{prompt_text}\n\n"
                f"CRITICAL ERROR IN PREVIOUS ATTEMPT: You cited clause(s) {invalid_citations} which DO NOT exist in the retrieved list! "
                f"You MUST ONLY cite from this exact set: {list(valid_clause_refs)}. "
                f"If none apply, set verdict to 'needs_info' with empty cited_clause_refs []."
            )
            retry_data = await invoke_llm_json_with_retry(
                llm,
                [HumanMessage(content=retry_prompt)],
                context_label="pipeline.decide.citation_retry",
            )
            if retry_data:
                cited_refs = retry_data.get("cited_clause_refs", [])
                verdict = retry_data.get("verdict", "needs_info")
                reasoning = retry_data.get("reasoning", reasoning)
            else:
                cited_refs = []

        still_invalid = [r for r in cited_refs if r not in valid_clause_refs]
        valid_only = [r for r in cited_refs if r in valid_clause_refs]
        if still_invalid or not valid_only:
            verdict = "needs_info"
            cited_refs = []
            reasoning = "Failed closed to needs_info due to unverified policy citation."
        else:
            cited_refs = valid_only

    if verdict in ["eligible", "ineligible"] and not cited_refs:
        verdict = "needs_info"
        reasoning = "No governing clause confirmed from retrieved policy."

    # Compute top similarity score across cited chunks (or retrieved chunks)
    cited_scores = [
        float(c.get("similarity_score", 0.0))
        for c in retrieved
        if c.get("clause_ref") in cited_refs
    ]
    top_score = max(cited_scores) if cited_scores else (
        float(retrieved[0].get("similarity_score", 0.0)) if retrieved else 0.0
    )
    confidence_cls = classify_similarity_score(top_score)
    threshold_met = meets_problem_solver_threshold(top_score, effective_threshold)

    # Gate Problem Solver execution strictly by similarity threshold
    problem_solver_triggered = bool(verdict == "eligible" and threshold_met)
    if verdict == "eligible" and not threshold_met:
        logger.info(
            f"Threshold gate blocked Problem Solver: top_score={top_score:.4f} < threshold={effective_threshold:.4f}"
        )
        verdict = "ineligible"
        reasoning = (
            f"Similarity score ({top_score * 100:.1f}%, {confidence_cls}) is below the configured "
            f"threshold ({effective_threshold * 100:.0f}%) required for automated escalation."
        )

    out = {
        "verdict": verdict,
        "cited_clause_refs": cited_refs,
        "explanation": reasoning,
        "retry_count": retry_count,
        "top_similarity_score": round(top_score, 4),
        "confidence_classification": confidence_cls,
        "problem_solver_triggered": problem_solver_triggered,
    }
    out["node_trace"] = await record_audit_event("decide", out, state.get("ticket_id"), state.get("employee_id"), state)
    return out


async def node_respond(state: PipelineState) -> Dict[str, Any]:
    """Translates the intake verdict into plain, warm language quoting the clause."""
    # If this is a follow-up evidence turn on an already-created eligible ticket,
    # keep the response concise and let the evidence checklist question lead.
    if state.get("ticket_id") and state.get("verdict") == "eligible":
        ev_complete = state.get("evidence_complete", False)
        ack = (
            "Thank you — your evidence checklist is now complete and your ticket record has been updated."
            if ev_complete
            else "Thank you — I have updated your intake file with those details."
        )
        out = {
            "explanation": ack,
            "is_clarifying": False
        }
        out["node_trace"] = await record_audit_event("respond", out, state.get("ticket_id"), state.get("employee_id"), state)
        return out

    llm = get_llm()
    verdict = state.get("verdict", "needs_info")
    cited_refs = state.get("cited_clause_refs", [])
    reasoning = state.get("explanation", "")
    retrieved = state.get("retrieved_chunks", [])

    matching = [c for c in retrieved if c["clause_ref"] in cited_refs]
    clause_details = "\n".join([
        f"- Clause {c['clause_ref']} ({c['title']}): \"{c['content'][:250]}...\""
        for c in matching
    ]) if matching else "Standard company grievance protocol."

    response_text = None
    if llm:
        prompt_text = RESPOND_SYSTEM_PROMPT.format(
            verdict=verdict,
            cited_clause_refs=", ".join(cited_refs),
            cited_clause_details=clause_details,
            reasoning=reasoning
        )
        response_text = await invoke_llm_with_retry(
            llm,
            [HumanMessage(content=prompt_text)],
            context_label="pipeline.respond",
        )

    if not response_text:
        if verdict == "eligible":
            response_text = (
                f"Thank you for sharing your experience. Your report qualifies for formal escalation under **Clause {', '.join(cited_refs)}**.\n\n"
                f"**Governing Policy:**\n{clause_details}\n\n"
                f"Our intake process is now collecting relevant documentation and evidence to compile your official ticket."
            )
        elif verdict == "ineligible":
            response_text = (
                f"Thank you for reaching out to HR. Based on our review of **Clause {', '.join(cited_refs)}**, this situation "
                f"does not meet the criteria for a formal policy grievance.\n\n"
                f"**Governing Policy Reference:**\n{clause_details}\n\n"
                f"If you feel this assessment overlooked critical circumstances, you have the right to request human review."
            )
        else:
            response_text = (
                "Thank you for contacting HR. We require additional clarification to reach an objective determination under company policy."
            )

    out = {
        "explanation": response_text,
        "is_clarifying": False
    }
    out["node_trace"] = await record_audit_event("respond", out, state.get("ticket_id"), state.get("employee_id"), state)
    return out


# =============================================================
# AGENT 2: COMPLIANCE & SEVERITY NODE
# =============================================================

async def node_compliance(state: PipelineState) -> Dict[str, Any]:
    """
    Agent 2 (Compliance & Severity):
    Input: extracted facts + retrieved policy chunks + similar past cases.
    Scores severity (minor | moderate | severe) using the strict rubric.
    Enforces the same citation guardrail as Phase 2.
    """
    llm = get_llm()
    facts = state.get("extracted_facts", {})
    retrieved = state.get("retrieved_chunks", [])
    valid_clause_refs = {c["clause_ref"] for c in retrieved}

    chunks_text = "\n\n".join([
        f"Clause [{c['clause_ref']}] {c['title']}:\n{c['content']}"
        for c in retrieved
    ])

    similar_cases = await search_similar_tickets(
        summary=f"{facts.get('what', '')} involving {facts.get('who', '')}".strip(),
        k=3,
        threshold=settings.SIMILAR_CASE_THRESHOLD,
        company_id=state.get("company_id"),
    )
    similar_cases_str = "\n".join([
        f"- {c['ticket_id']} ({c['department']}, {c['severity']}): {c['summary']}"
        for c in similar_cases
    ]) or "None above threshold."

    top_chunk_title = retrieved[0]["title"] if retrieved else "Workplace Policy Grievance"
    category = top_chunk_title
    severity = "moderate"
    rationale = "Evaluated against company standard conduct policies."
    cited_refs = list(state.get("cited_clause_refs", []))
    aggravating: List[str] = []

    if llm and retrieved:
        prompt_text = COMPLIANCE_SEVERITY_SYSTEM_PROMPT.format(
            retrieved_chunks=chunks_text,
            what=facts.get("what", ""),
            who=facts.get("who", ""),
            when=facts.get("when", ""),
            where=facts.get("where", ""),
            similar_cases=similar_cases_str,
        )
        data = await invoke_llm_json_with_retry(
            llm,
            [HumanMessage(content=prompt_text)],
            context_label="pipeline.compliance_severity",
        )
        if data:
            category = data.get("category", category)
            severity = str(data.get("severity", "moderate")).lower()
            rationale = data.get("rationale", rationale)
            raw_cited = data.get("cited_clause_refs", [])
            aggravating = data.get("aggravating_factors", [])

            valid_cited = [r for r in raw_cited if r in valid_clause_refs]
            if valid_cited:
                cited_refs = valid_cited

    if not llm or severity not in ["minor", "moderate", "severe"]:
        what_lower = str(facts.get("what", "")).lower()
        who_lower = str(facts.get("who", "")).lower()
        severe_terms = [
            "harass", "threat", "discrim", "sex", "retaliat", "assault", "weapon",
            "violence", "slur", "religi", "race", "gender", "disability", "hostile",
            "parental leave", "maternity", "paternity", "whistleblow", "unsafe"
        ]
        power_terms = ["manager", "supervisor", "lead", "director", "vp", "vice president", "boss"]
        repeat_terms = ["repeat", "repeated", "repeatedly", "daily", "continuously", "persistent", "always", "weeks", "months"]

        severe_clause_refs = {"1.1", "1.2", "1.3", "1.4", "2.2"}
        matched_severe = [t for t in severe_terms if t in what_lower]
        if any(ref in severe_clause_refs for ref in cited_refs):
            matched_severe.append("statutory/protected policy clause")
        has_power_imbalance = any(w in who_lower or w in what_lower for w in power_terms)
        is_repeated = any(r in what_lower for r in repeat_terms)

        if matched_severe:
            severity = "severe"
            aggravating = [f"Protected/statutory risk indicators ({', '.join(matched_severe[:3])})"]
            if has_power_imbalance:
                aggravating.append("Reporting-line power imbalance")
            if similar_cases:
                aggravating.append(f"{len(similar_cases)} similar historical case(s) in pgvector")
            rationale = (
                f"Scored 'severe' under Clause {', '.join(cited_refs) or 'policy'} due to "
                f"protected characteristic, harassment, retaliation, or safety indicators."
            )
        elif has_power_imbalance or is_repeated:
            severity = "moderate"
            aggravating = []
            if has_power_imbalance:
                aggravating.append("Reporting-line power imbalance")
            if is_repeated:
                aggravating.append("Repeated/ongoing pattern of conduct")
            if similar_cases:
                aggravating.append(f"{len(similar_cases)} similar historical case(s) in pgvector")
            rationale = (
                f"Scored 'moderate' under Clause {', '.join(cited_refs) or 'policy'} due to "
                f"{' and '.join(aggravating[:2]).lower() or 'supervisory authority involvement'}."
            )
        else:
            severity = "minor"
            aggravating = []
            rationale = (
                f"Scored 'minor' under Clause {', '.join(cited_refs) or 'policy'} as a single incident "
                f"with no identified reporting-line power imbalance or protected characteristic."
            )

    out = {
        "category": category,
        "severity": severity,
        "severity_rationale": rationale,
        "cited_clause_refs": cited_refs,
        "aggravating_factors": aggravating,
        "similar_cases": similar_cases,
    }
    out["node_trace"] = await record_audit_event("compliance_severity", out, state.get("ticket_id"), state.get("employee_id"), state)
    return out


# =============================================================
# AGENT 3: RESOLUTION & EVIDENCE NODE
# =============================================================

async def node_resolution_evidence(state: PipelineState) -> Dict[str, Any]:
    """
    Agent 3 (Resolution & Evidence):
    Multi-turn evidence gathering from a strict 5-item checklist:
    1. dates, 2. witnesses, 3. written records, 4. prior reports, 5. desired outcome.
    Never re-asks what is already known. Supports file attachments.
    """
    llm = get_llm()
    current_evidence = dict(state.get("evidence") or {
        "dates": "Not specified",
        "witnesses": "None named",
        "written_records": "None mentioned",
        "prior_reports": "Not specified",
        "desired_outcome": "Resolution requested",
        "files": []
    })

    user_message = state.get("user_latest_message", "")
    facts = state.get("extracted_facts", {})

    if current_evidence.get("dates") in ["Not specified", "", None] and facts.get("when") not in ["Not specified", "", None]:
        current_evidence["dates"] = facts.get("when")

    if current_evidence.get("files") and current_evidence.get("written_records") in ["None mentioned", "", None]:
        file_names = [
            f.get("original_name") or f.get("filename") or str(f) if isinstance(f, dict) else str(f)
            for f in current_evidence["files"]
        ]
        current_evidence["written_records"] = f"Attached file(s): {', '.join(file_names)}"

    evidence_complete = False
    next_question = ""

    if llm and user_message:
        prompt_text = RESOLUTION_EVIDENCE_SYSTEM_PROMPT.format(
            evidence_dates=current_evidence.get("dates"),
            evidence_witnesses=current_evidence.get("witnesses"),
            evidence_written_records=current_evidence.get("written_records"),
            evidence_prior_reports=current_evidence.get("prior_reports"),
            evidence_desired_outcome=current_evidence.get("desired_outcome"),
            evidence_files=", ".join(
                (f.get("original_name") or str(f)) if isinstance(f, dict) else str(f)
                for f in current_evidence.get("files", [])
            ) or "None",
            user_message=user_message
        )
        data = await invoke_llm_json_with_retry(
            llm,
            [HumanMessage(content=prompt_text)],
            context_label="pipeline.resolution_evidence",
        )
        if data:
            new_ev = data.get("evidence", {})
            for k in ["dates", "witnesses", "written_records", "prior_reports", "desired_outcome"]:
                if new_ev.get(k) and new_ev[k] not in ["Not specified", "None named", "None mentioned"]:
                    current_evidence[k] = new_ev[k]
            if new_ev.get("files"):
                current_evidence["files"] = list(current_evidence.get("files", []) + new_ev["files"])
            evidence_complete = bool(data.get("is_complete", False))
            next_question = data.get("next_question", "")

    if not next_question:
        msg_lower = user_message.lower()
        is_follow_up_turn = bool(state.get("ticket_id"))

        if is_follow_up_turn and user_message:
            if current_evidence.get("dates") in ["Not specified", "", None]:
                current_evidence["dates"] = user_message
            elif current_evidence.get("witnesses") in ["None named", "", None]:
                current_evidence["witnesses"] = user_message
            elif current_evidence.get("written_records") in ["None mentioned", "", None]:
                current_evidence["written_records"] = user_message
            elif current_evidence.get("prior_reports") in ["Not specified", "", None]:
                current_evidence["prior_reports"] = user_message
            elif current_evidence.get("desired_outcome") in ["Resolution requested", "", None]:
                current_evidence["desired_outcome"] = user_message
        elif user_message:
            if current_evidence.get("witnesses") in ["None named", "", None] and any(
                w in msg_lower for w in ["witness", "saw", "heard", "in the room", "colleague", "team member"]
            ):
                current_evidence["witnesses"] = user_message
            if current_evidence.get("written_records") in ["None mentioned", "", None] and any(
                w in msg_lower for w in ["email", "slack", "screenshot", "message", "document", "recording"]
            ):
                current_evidence["written_records"] = user_message

        if current_evidence.get("dates") in ["Not specified", "", None]:
            next_question = "To ensure a complete investigation file: Approximately when or what dates did this incident occur?"
        elif current_evidence.get("witnesses") in ["None named", "", None]:
            next_question = "Were there any colleagues or witnesses present who observed or heard this occur?"
        elif current_evidence.get("written_records") in ["None mentioned", "", None]:
            next_question = "Are there any written records, such as emails, Slack messages, or documents, relating to this issue? (You can also attach files using the paperclip button.)"
        elif current_evidence.get("prior_reports") in ["Not specified", "", None]:
            next_question = "Have you reported this issue to a manager, HR representative, or ethics channel previously?"
        elif current_evidence.get("desired_outcome") in ["Resolution requested", "", None]:
            next_question = "What resolution or remedy are you seeking through this HR process?"
        else:
            evidence_complete = True
            next_question = (
                f"We have compiled your intake record:\n"
                f"- Dates: {current_evidence['dates']}\n"
                f"- Witnesses: {current_evidence['witnesses']}\n"
                f"- Written Records: {current_evidence['written_records']}\n"
                f"- Prior Reports: {current_evidence['prior_reports']}\n"
                f"- Desired Outcome: {current_evidence['desired_outcome']}\n\n"
                f"Please confirm if all recorded details look accurate for HR review."
            )

    out = {
        "evidence": current_evidence,
        "evidence_complete": evidence_complete,
        "evidence_question": next_question
    }
    out["node_trace"] = await record_audit_event("resolution_evidence", out, state.get("ticket_id"), state.get("employee_id"), state)
    return out


# =============================================================
# AGENT 4: TICKET & HISTORY NODE
# =============================================================

async def node_ticket_history(state: PipelineState) -> Dict[str, Any]:
    """
    Agent 4 (Ticket & History):
    - Assembles final ticket object.
    - Performs pgvector cosine similarity search against open/closed tickets.
    - Flags patterns when 2+ similar cases share a department or named party.
    - Produces a suggested resolution path clearly labeled as a RECOMMENDATION ONLY.
    """
    llm = get_llm()
    facts = state.get("extracted_facts", {})
    category = state.get("category", "General Policy Dispute")
    severity = state.get("severity", "moderate")
    evidence = state.get("evidence", {})
    cited_refs = state.get("cited_clause_refs", [])
    employee_id = state.get("employee_id", "")

    current_dept = None
    try:
        async with AsyncSessionLocal() as session:
            emp_res = await session.execute(
                select(Employee.department).where(Employee.id == employee_id)
            )
            current_dept = emp_res.scalar_one_or_none()
    except Exception:
        current_dept = None

    summary_text = (
        f"{category} grievance involving {facts.get('who', 'workplace personnel')} "
        f"regarding {facts.get('what', 'workplace conflict')}. Desired outcome: {evidence.get('desired_outcome', 'Grievance resolution')}."
    )

    raw_similar = await search_similar_tickets(
        summary=summary_text,
        k=4,
        threshold=settings.SIMILAR_CASE_THRESHOLD,
        company_id=state.get("company_id"),
    )
    current_tid = state.get("ticket_id")
    similar_cases = [c for c in raw_similar if c.get("ticket_id") != current_tid][:3]

    dept_counts: Dict[str, int] = {}
    if current_dept:
        dept_counts[current_dept] = 1
    party_counts: Dict[str, int] = {}
    for c in similar_cases:
        dept = c.get("department")
        if dept:
            dept_counts[dept] = dept_counts.get(dept, 0) + 1
        name = c.get("employee_name")
        if name:
            party_counts[name] = party_counts.get(name, 0) + 1

    patterns_detected = []
    for dept, count in dept_counts.items():
        if count >= 2:
            patterns_detected.append(
                f"Department Concentration: {count} related grievances detected in '{dept}' department."
            )
    for party, count in party_counts.items():
        if count >= 2:
            patterns_detected.append(f"Repeat Subject Pattern: {count} cases involve party '{party}'.")

    clause_str = ", ".join(cited_refs) if cited_refs else "policy standards"
    if severity == "severe":
        suggested_path = "Formal Investigation"
        path_rationale = f"Severity scored as severe under Clause {clause_str} due to statutory risk, protected characteristic, retaliation, or workplace safety."
    elif severity == "moderate":
        suggested_path = "Neutral Mediation"
        path_rationale = f"Severity scored as moderate under Clause {clause_str}; neutral mediation or structured HR intervention recommended."
    else:
        suggested_path = "Informal Conversation"
        path_rationale = f"Single incident under Clause {clause_str} with no power imbalance, suited for structured informal dialogue."

    action_items = [
        f"Review Clause {clause_str} compliance alignment against employee statement",
        f"Verify collected evidence (records: {evidence.get('written_records', 'pending')}; witnesses: {evidence.get('witnesses', 'pending')})",
        "Conduct confidential intake/interviews with involved parties within SLA window",
        "Record explicit HR Reviewer Approve / Modify / Reject decision before resolution"
    ]

    if llm:
        ev_summary = "\n".join([f"- {k}: {v}" for k, v in evidence.items()])
        sim_cases_str = "\n".join([f"- Ticket {c['ticket_id']} ({c['category']}, {c['severity']}): {c['summary']}" for c in similar_cases]) or "No prior similar tickets found."
        prompt_text = TICKET_HISTORY_SYSTEM_PROMPT.format(
            case_summary=summary_text,
            category=category,
            severity=severity,
            severity_rationale=state.get("severity_rationale", ""),
            evidence_summary=ev_summary,
            similar_cases_data=sim_cases_str,
            patterns_detected="; ".join(patterns_detected) or "None detected"
        )
        data = await invoke_llm_json_with_retry(
            llm,
            [HumanMessage(content=prompt_text)],
            context_label="pipeline.ticket_history",
        )
        if data:
            summary_text = data.get("final_summary", summary_text)
            suggested_path = data.get("suggested_path", suggested_path)
            path_rationale = data.get("rationale", path_rationale)
            if data.get("action_items"):
                action_items = data.get("action_items")

    out = {
        "final_ticket_summary": summary_text,
        "similar_cases": similar_cases,
        "patterns_detected": patterns_detected,
        "suggested_path": suggested_path,
        "path_label": "RECOMMENDATION ONLY - REQUIRES HR REVIEWER APPROVAL",
        "path_rationale": path_rationale,
        "action_items": action_items
    }
    out["node_trace"] = await record_audit_event("ticket_history", out, state.get("ticket_id"), state.get("employee_id"), state)
    return out


# =============================================================
# Pipeline Conditional Routing
# =============================================================
def route_entry(state: PipelineState) -> str:
    """
    If a ticket is already created for an eligible case, skip re-evaluating eligibility
    and route directly to Agent 3 (resolution_evidence) for multi-turn evidence collection.
    """
    if state.get("ticket_id") and state.get("verdict") == "eligible":
        return "resolution_evidence"
    return "extract"


def route_after_extract(state: PipelineState) -> str:
    missing = state.get("missing_info", [])
    turns = state.get("turns_count", 0)
    if missing and len(missing) > 0 and turns < 3:
        return "clarify"
    return "retrieve"


def route_after_decide(state: PipelineState) -> str:
    """
    Only trigger the downstream Problem Solver (compliance -> resolution_evidence -> ticket_history)
    if verdict is 'eligible' AND the top similarity score meets the configured threshold.
    Otherwise -> respond directly to the employee.
    """
    verdict = state.get("verdict", "needs_info")
    top_score = state.get("top_similarity_score", 0.0)
    threshold = state.get("similarity_threshold")
    if verdict == "eligible" and meets_problem_solver_threshold(top_score, threshold):
        return "compliance"
    return "respond"


# =============================================================
# LangGraph Multi-Agent Pipeline Graph Assembly
# =============================================================
def build_multi_agent_pipeline():
    graph = StateGraph(PipelineState)

    # Agent 1 Nodes
    graph.add_node("extract", node_extract)
    graph.add_node("clarify", node_clarify)
    graph.add_node("retrieve", node_retrieve)
    graph.add_node("decide", node_decide)
    graph.add_node("respond", node_respond)

    # Agent 2, 3, 4 Nodes (Phase 3)
    graph.add_node("compliance", node_compliance)
    graph.add_node("resolution_evidence", node_resolution_evidence)
    graph.add_node("ticket_history", node_ticket_history)

    # Set Conditional Entry Point
    graph.set_conditional_entry_point(
        route_entry,
        {
            "extract": "extract",
            "resolution_evidence": "resolution_evidence"
        }
    )

    # Routing from extract
    graph.add_conditional_edges(
        "extract",
        route_after_extract,
        {
            "clarify": "clarify",
            "retrieve": "retrieve"
        }
    )
    graph.add_edge("clarify", END)
    graph.add_edge("retrieve", "decide")

    # Routing from decide:
    # If eligible -> flow through compliance -> resolution_evidence -> ticket_history -> respond
    # If ineligible or needs_info -> respond immediately
    graph.add_conditional_edges(
        "decide",
        route_after_decide,
        {
            "compliance": "compliance",
            "respond": "respond"
        }
    )

    graph.add_edge("compliance", "resolution_evidence")
    graph.add_edge("resolution_evidence", "ticket_history")
    graph.add_edge("ticket_history", "respond")
    graph.add_edge("respond", END)

    return graph.compile()


pipeline_app = build_multi_agent_pipeline()
