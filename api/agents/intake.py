import json
import re
import logging
from typing import TypedDict, List, Dict, Any, Optional
from langchain_core.messages import HumanMessage, SystemMessage, AIMessage, BaseMessage
from langgraph.graph import StateGraph, END

from api.config import settings
from api.prompts import (
    EXTRACT_FACTS_SYSTEM_PROMPT,
    CLARIFY_SYSTEM_PROMPT,
    DECIDE_SYSTEM_PROMPT,
    RESPOND_SYSTEM_PROMPT,
)
from api.services.llm_client import invoke_llm_json_with_retry, invoke_llm_with_retry
from api.services.retrieval import search_policy

logger = logging.getLogger("intake_agent")


class IntakeState(TypedDict):
    employee_id: str
    messages: List[Dict[str, str]]
    extracted_facts: Dict[str, Any]
    missing_info: List[str]
    retrieved_chunks: List[Dict[str, Any]]
    verdict: str  # "eligible" | "ineligible" | "needs_info"
    cited_clause_refs: List[str]
    explanation: str
    turns_count: int
    is_clarifying: bool
    retry_count: int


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
    else:
        return None


def clean_json_text(text: str) -> str:
    """Strips markdown code blocks and whitespace from LLM output."""
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


# -------------------------------------------------------------
# Node 1: Extract Facts
# -------------------------------------------------------------
async def node_extract(state: IntakeState) -> Dict[str, Any]:
    """Extracts structured facts (what, who, when, where) from conversation."""
    llm = get_llm()
    messages = state.get("messages", [])
    turns_count = state.get("turns_count", 0)

    # Format transcript
    transcript = "\n".join([f"{m['role'].capitalize()}: {m['content']}" for m in messages])

    extracted = None
    if llm:
        prompt_msgs = [
            SystemMessage(content=EXTRACT_FACTS_SYSTEM_PROMPT),
            HumanMessage(content=f"Conversation Transcript:\n{transcript}")
        ]
        extracted = await invoke_llm_json_with_retry(
            llm,
            prompt_msgs,
            context_label="intake.extract",
        )

    if extracted is None:
        last_user_msg = next((m["content"] for m in reversed(messages) if m["role"] == "user"), "")
        extracted = {
            "what": last_user_msg,
            "who": "supervisor or peer",
            "when": "recently",
            "where": "workplace",
            "missing_critical_info": [] if len(last_user_msg.split()) > 10 else ["more context on the incident"]
        }

    missing_info = extracted.get("missing_critical_info", [])
    if not isinstance(missing_info, list):
        missing_info = [str(missing_info)]

    return {
        "extracted_facts": {
            "what": extracted.get("what", ""),
            "who": extracted.get("who", ""),
            "when": extracted.get("when", ""),
            "where": extracted.get("where", "")
        },
        "missing_info": missing_info,
        "is_clarifying": False
    }


# -------------------------------------------------------------
# Node 2: Clarify
# -------------------------------------------------------------
async def node_clarify(state: IntakeState) -> Dict[str, Any]:
    """Asks ONE targeted, empathetic clarifying question if critical facts are missing."""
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
            context_label="intake.clarify",
        )

    if not clarifying_question:
        clarifying_question = f"To help us evaluate this under company policy, could you share a bit more detail regarding {', '.join(missing) if missing else 'what occurred'}?"

    return {
        "explanation": clarifying_question,
        "verdict": "needs_info",
        "turns_count": turns,
        "is_clarifying": True
    }


# -------------------------------------------------------------
# Node 3: Retrieve Policy Chunks
# -------------------------------------------------------------
async def node_retrieve(state: IntakeState) -> Dict[str, Any]:
    """Retrieves top-k relevant policy chunks using search query constructed from extracted facts."""
    facts = state.get("extracted_facts", {})
    what = facts.get("what", "")
    who = facts.get("who", "")
    
    # Construct search query from facts
    search_query = f"{what} involving {who}".strip()
    if not search_query:
        # Fallback to last message
        search_query = state.get("messages", [{}])[-1].get("content", "")

    logger.info(f"Retrieving policy chunks for query: '{search_query[:80]}...'")
    retrieved = await search_policy(query=search_query, k=5)
    
    return {
        "retrieved_chunks": retrieved
    }


# -------------------------------------------------------------
# Node 4: Decide (Grounded with Citation Guardrail)
# -------------------------------------------------------------
async def node_decide(state: IntakeState) -> Dict[str, Any]:
    """
    Decides eligibility strictly grounded in retrieved chunks.
    Enforces Citation Verification Guardrail server-side.
    """
    llm = get_llm()
    retrieved = state.get("retrieved_chunks", [])
    facts = state.get("extracted_facts", {})
    retry_count = state.get("retry_count", 0)

    # Valid clause references available for grounding
    valid_clause_refs = {c["clause_ref"] for c in retrieved}
    
    chunks_text = "\n\n".join([
        f"Clause [{c['clause_ref']}] {c['title']}:\n{c['content']}"
        for c in retrieved
    ])

    verdict = "needs_info"
    cited_refs = []
    reasoning = "Unable to verify policy grounding."
    confidence = 0.5

    decision_made = False
    if llm and retrieved:
        prompt_text = DECIDE_SYSTEM_PROMPT.format(
            retrieved_chunks=chunks_text,
            what=facts.get("what", ""),
            who=facts.get("who", ""),
            when=facts.get("when", ""),
            where=facts.get("where", "")
        )
        decision_data = await invoke_llm_json_with_retry(
            llm,
            [HumanMessage(content=prompt_text)],
            context_label="intake.decide",
        )
        if decision_data:
            verdict = decision_data.get("verdict", "needs_info")
            cited_refs = decision_data.get("cited_clause_refs", [])
            reasoning = decision_data.get("reasoning", "")
            confidence = float(decision_data.get("confidence", 0.8))
            decision_made = True

    if not decision_made and retrieved:
        # Deterministic grounding logic for development mode
        top_chunk = retrieved[0]
        score = top_chunk.get("similarity_score", 0.0)
        cited_refs = [top_chunk["clause_ref"]]
        
        if score >= 0.35:
            verdict = "eligible"
            reasoning = f"The situation aligns with documented standards in Clause {top_chunk['clause_ref']} ({top_chunk['title']})."
        else:
            verdict = "ineligible"
            reasoning = f"The incident does not meet the threshold criteria defined in policy Clause {top_chunk['clause_ref']} ({top_chunk['title']})."

    # =========================================================
    # CITATION VERIFICATION GUARDRAIL
    # Every cited clause_ref MUST exist in retrieved chunks!
    # =========================================================
    invalid_citations = [ref for ref in cited_refs if ref not in valid_clause_refs]
    
    if invalid_citations:
        logger.warning(
            f"GUARDRAIL TRIGGERED: AI cited ungrounded clause refs {invalid_citations}. "
            f"Valid refs: {valid_clause_refs}"
        )
        if retry_count == 0 and llm:
            # Retry once with explicit rejection prompt
            logger.info("Retrying decision with strict grounding reinforcement...")
            retry_prompt = (
                f"{prompt_text}\n\n"
                f"CRITICAL ERROR IN PREVIOUS ATTEMPT: You cited clause(s) {invalid_citations} which DO NOT exist in the retrieved list! "
                f"You MUST ONLY cite from this exact set: {list(valid_clause_refs)}. "
                f"If none apply, set verdict to 'needs_info' with empty cited_clause_refs []."
            )
            decision_data = await invoke_llm_json_with_retry(
                llm,
                [HumanMessage(content=retry_prompt)],
                context_label="intake.decide.citation_retry",
            )
            if decision_data:
                cited_refs = [r for r in decision_data.get("cited_clause_refs", []) if r in valid_clause_refs]
                verdict = decision_data.get("verdict", "needs_info")
                reasoning = decision_data.get("reasoning", "")
            else:
                cited_refs = []

        # If still ungrounded after retry, FAIL CLOSED
        valid_only = [r for r in cited_refs if r in valid_clause_refs]
        if not valid_only:
            logger.error("Ungrounded verdict rejected server-side. Failing closed to 'needs_info'.")
            return {
                "verdict": "needs_info",
                "cited_clause_refs": [],
                "explanation": "This report requires manual review by an HR specialist as automatic policy grounding could not be verified.",
                "retry_count": retry_count + 1
            }
        cited_refs = valid_only

    # Ensure uncited verdicts are rejected
    if verdict in ["eligible", "ineligible"] and not cited_refs:
        logger.error(f"Uncited verdict '{verdict}' rejected. Failing closed to needs_info.")
        return {
            "verdict": "needs_info",
            "cited_clause_refs": [],
            "explanation": "The intake system could not verify a matching governing clause. A human HR specialist will review your report.",
            "retry_count": retry_count + 1
        }

    return {
        "verdict": verdict,
        "cited_clause_refs": cited_refs,
        "explanation": reasoning,
        "retry_count": retry_count
    }


# -------------------------------------------------------------
# Node 5: Respond
# -------------------------------------------------------------
async def node_respond(state: IntakeState) -> Dict[str, Any]:
    """Translates the verdict into empathetic, plain language quoting the governing clause."""
    llm = get_llm()
    verdict = state.get("verdict", "needs_info")
    cited_refs = state.get("cited_clause_refs", [])
    reasoning = state.get("explanation", "")
    retrieved = state.get("retrieved_chunks", [])

    # Find clause details for cited refs
    matching_chunks = [c for c in retrieved if c["clause_ref"] in cited_refs]
    clause_details = "\n".join([
        f"- Clause {c['clause_ref']} ({c['title']}): \"{c['content'][:250]}...\""
        for c in matching_chunks
    ]) if matching_chunks else "Standard company grievance protocol."

    empathetic_response = None
    if llm:
        prompt_text = RESPOND_SYSTEM_PROMPT.format(
            verdict=verdict,
            cited_clause_refs=", ".join(cited_refs),
            cited_clause_details=clause_details,
            reasoning=reasoning
        )
        empathetic_response = await invoke_llm_with_retry(
            llm,
            [HumanMessage(content=prompt_text)],
            context_label="intake.respond",
        )

    if not empathetic_response:
        # High quality template response for development mode
        if verdict == "eligible":
            empathetic_response = (
                f"Thank you for sharing your experience. We take these matters very seriously.\n\n"
                f"**Eligibility Determination: Eligible for Formal Escalation**\n"
                f"Based on our review, your situation qualifies under **Clause {', '.join(cited_refs)}**.\n\n"
                f"**Governing Policy:**\n{clause_details}\n\n"
                f"An official intake ticket has been generated. An assigned HR investigator will contact you "
                f"confidentially within 3 business days. You are protected against any retaliation under company policy."
            )
        elif verdict == "ineligible":
            empathetic_response = (
                f"Thank you for reaching out to HR. We appreciate you bringing your concerns forward.\n\n"
                f"**Eligibility Determination: Ineligible for Formal Grievance**\n"
                f"Based on the facts provided and **Clause {', '.join(cited_refs)}**, this situation does not meet "
                f"the threshold for a formal policy grievance.\n\n"
                f"**Governing Policy Reference:**\n{clause_details}\n\n"
                f"If you feel this assessment overlooked critical circumstances, you have the right to request a formal human review."
            )
        else:
            empathetic_response = (
                "Thank you for contacting HR. We require additional information to reach a grounded determination. "
                "A specialist from our intake team will review your statement."
            )

    return {
        "explanation": empathetic_response,
        "is_clarifying": False
    }


# -------------------------------------------------------------
# Conditional Routing Edges
# -------------------------------------------------------------
def route_after_extract(state: IntakeState) -> str:
    """
    Conditional Edge:
    - If critical facts missing and turns < 3 -> 'clarify'
    - Otherwise -> 'retrieve'
    """
    missing = state.get("missing_info", [])
    turns = state.get("turns_count", 0)

    if missing and len(missing) > 0 and turns < 3:
        return "clarify"
    return "retrieve"


# -------------------------------------------------------------
# Build LangGraph State Machine
# -------------------------------------------------------------
def build_intake_graph():
    graph = StateGraph(IntakeState)

    # Add Nodes
    graph.add_node("extract", node_extract)
    graph.add_node("clarify", node_clarify)
    graph.add_node("retrieve", node_retrieve)
    graph.add_node("decide", node_decide)
    graph.add_node("respond", node_respond)

    # Set Entry Point
    graph.set_entry_point("extract")

    # Add Conditional Edge from extract
    graph.add_conditional_edges(
        "extract",
        route_after_extract,
        {
            "clarify": "clarify",
            "retrieve": "retrieve"
        }
    )

    # Clarify yields control back to user (END turn)
    graph.add_edge("clarify", END)

    # Main path: retrieve -> decide -> respond -> END
    graph.add_edge("retrieve", "decide")
    graph.add_edge("decide", "respond")
    graph.add_edge("respond", END)

    return graph.compile()


intake_app = build_intake_graph()
