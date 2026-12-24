import copy
import re
from typing import Any, Dict, Iterable, Optional, Tuple

EMAIL_REGEX = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
EMP_ID_REGEX = re.compile(r"\b(?:EMP|HR|USR)[-_]?\d+\b", re.IGNORECASE)
TICKET_ID_REGEX = re.compile(r"\b(?:TCK|TICK)-[A-Z0-9-]{4,}\b", re.IGNORECASE)
DOUBLE_QUOTED_REGEX = re.compile(r'["“”][^"“”]{2,}["“”]')
SINGLE_QUOTED_SNIPPET_REGEX = re.compile(r"(?<!\w)'[^']{12,}'(?!\w)")

MANAGER_CONTEXT_WORDS = ("manager", "supervisor", "director", "lead", "vp", "boss", "chief")


class _PseudonymRegistry:
    """Assigns deterministic, coherent pseudonyms (Employee A, Manager B) within a redaction context."""

    def __init__(self) -> None:
        self._map: Dict[str, str] = {}
        self._emp_idx = 0
        self._mgr_idx = 0
        self._case_idx = 0

    @staticmethod
    def _letter(idx: int) -> str:
        # A..Z, then A1..Z1 if > 26
        base = chr(ord("A") + (idx % 26))
        suffix = "" if idx < 26 else str(idx // 26)
        return f"{base}{suffix}"

    def pseudonym_for(self, key: str, is_manager: bool = False) -> str:
        norm = key.strip().lower()
        if norm in self._map:
            return self._map[norm]
        if is_manager:
            label = f"Manager {self._letter(self._mgr_idx)}"
            self._mgr_idx += 1
        else:
            label = f"Employee {self._letter(self._emp_idx)}"
            self._emp_idx += 1
        self._map[norm] = label
        return label

    def case_alias_for(self, ticket_id: str) -> str:
        norm = f"case:{ticket_id.strip().lower()}"
        if norm in self._map:
            return self._map[norm]
        self._case_idx += 1
        alias = f"CASE-{self._case_idx:03d}"
        self._map[norm] = alias
        return alias


def _redact_string(
    text_val: str,
    level: str,
    registry: _PseudonymRegistry,
    known_names: Iterable[str],
    known_emails: Iterable[str],
    known_ids: Iterable[str],
) -> str:
    if not text_val:
        return text_val

    out = text_val

    # 1. Strip verbatim free-text quotes first
    out = DOUBLE_QUOTED_REGEX.sub("[redacted quote]", out)
    out = SINGLE_QUOTED_SNIPPET_REGEX.sub("[redacted quote]", out)

    # 2. Strip emails
    for em in known_emails:
        if em and em in out.lower():
            out = re.sub(
                re.escape(em),
                lambda m: f"{registry.pseudonym_for(m.group(0)).lower().replace(' ', '.')}@redacted.local",
                out,
                flags=re.IGNORECASE,
            )
    out = EMAIL_REGEX.sub(
        lambda m: f"{registry.pseudonym_for(m.group(0)).lower().replace(' ', '.')}@redacted.local",
        out,
    )

    # 3. Strip known real names (longest full names first, then individual name parts >= 3 chars)
    sorted_names = sorted({n.strip() for n in known_names if n and len(n.strip()) >= 2}, key=len, reverse=True)
    for full_name in sorted_names:
        if re.search(re.escape(full_name), out, flags=re.IGNORECASE):
            is_mgr = any(w in out.lower() for w in MANAGER_CONTEXT_WORDS)
            pseudo = registry.pseudonym_for(full_name, is_manager=is_mgr)
            out = re.sub(re.escape(full_name), pseudo, out, flags=re.IGNORECASE)

    for full_name in sorted_names:
        parts = [p.strip(".,:;!?()[]{}\"'") for p in full_name.split()]
        for part in parts:
            if len(part) >= 4:
                out = re.sub(
                    rf"\b{re.escape(part)}\b",
                    lambda m, fn=full_name: registry.pseudonym_for(fn),
                    out,
                    flags=re.IGNORECASE,
                )

    # 4. Strip employee IDs (EMP001, etc.)
    for kid in sorted({k.strip() for k in known_ids if k and len(k.strip()) >= 3}, key=len, reverse=True):
        out = re.sub(
            rf"\b{re.escape(kid)}\b",
            lambda m: registry.pseudonym_for(m.group(0)),
            out,
            flags=re.IGNORECASE,
        )
    out = EMP_ID_REGEX.sub(lambda m: registry.pseudonym_for(m.group(0)), out)

    # 5. In strict mode, alias ticket IDs inside narrative text too
    if level == "strict":
        out = TICKET_ID_REGEX.sub(lambda m: registry.case_alias_for(m.group(0)), out)

    return out


def _redact_node(
    node: Any,
    level: str,
    registry: _PseudonymRegistry,
    known_names: Tuple[str, ...],
    known_emails: Tuple[str, ...],
    known_ids: Tuple[str, ...],
    parent_key: str = "",
) -> Any:
    if isinstance(node, dict):
        redacted_dict: Dict[str, Any] = {}
        for k, v in node.items():
            kl = k.lower()
            if kl in ("employee_name", "name", "reviewer_name"):
                redacted_dict[k] = registry.pseudonym_for(
                    str(v or "employee"),
                    is_manager=("reviewer" in kl or "manager" in kl),
                )
            elif kl in ("employee_id", "reviewer_id"):
                redacted_dict[k] = registry.pseudonym_for(
                    str(v or "id"),
                    is_manager=("reviewer" in kl),
                )
            elif kl == "actor_id" and v and EMP_ID_REGEX.match(str(v)):
                redacted_dict[k] = registry.pseudonym_for(
                    str(v),
                    is_manager=("hr" in str(node.get("actor_type", "")).lower()),
                )
            elif kl == "email":
                redacted_dict[k] = f"{registry.pseudonym_for(str(v or 'user')).lower().replace(' ', '.')}@redacted.local"
            elif kl in ("ticket_id", "id") and level == "strict" and isinstance(v, str) and TICKET_ID_REGEX.match(v):
                redacted_dict[k] = registry.case_alias_for(v)
            elif kl == "who" and isinstance(v, str) and v.strip():
                # Keep role-level description if generic, or pseudonymize if it includes a name
                cleaned_who = _redact_string(v, level, registry, known_names, known_emails, known_ids)
                if any(w in cleaned_who.lower() for w in MANAGER_CONTEXT_WORDS) and "manager " not in cleaned_who.lower():
                    redacted_dict[k] = cleaned_who
                else:
                    redacted_dict[k] = cleaned_who
            elif kl in ("transcript", "statements") and level == "strict":
                if isinstance(v, list):
                    redacted_dict[k] = [
                        _redact_node(item, level, registry, known_names, known_emails, known_ids, parent_key=kl)
                        for item in v
                    ]
                else:
                    redacted_dict[k] = "[redacted statement]"
            else:
                redacted_dict[k] = _redact_node(
                    v, level, registry, known_names, known_emails, known_ids, parent_key=kl
                )
        return redacted_dict

    if isinstance(node, list):
        return [
            _redact_node(item, level, registry, known_names, known_emails, known_ids, parent_key=parent_key)
            for item in node
        ]

    if isinstance(node, str):
        return _redact_string(node, level, registry, known_names, known_emails, known_ids)

    return node


def redact(
    record: Any,
    level: str = "strict",
    known_names: Optional[Iterable[str]] = None,
    known_emails: Optional[Iterable[str]] = None,
    known_ids: Optional[Iterable[str]] = None,
) -> Any:
    """
    Strip names, emails, employee IDs, and free-text quotes from a record,
    replacing them with stable pseudonyms (Employee A, Manager B) so narratives remain coherent.
    Levels: 'standard' | 'strict'.
    """
    norm_level = (level or "strict").strip().lower()
    if norm_level not in ("standard", "strict"):
        norm_level = "strict"

    registry = _PseudonymRegistry()

    # Pre-seed reporter/reviewer identities in deterministic order if top-level dict
    if isinstance(record, dict):
        if record.get("employee_name"):
            registry.pseudonym_for(str(record["employee_name"]), is_manager=False)
        if record.get("employee_id"):
            registry.pseudonym_for(str(record["employee_id"]), is_manager=False)
        if record.get("reviewer_name"):
            registry.pseudonym_for(str(record["reviewer_name"]), is_manager=True)

    names_tuple = tuple(known_names or ())
    emails_tuple = tuple(known_emails or ())
    ids_tuple = tuple(known_ids or ())

    return _redact_node(
        copy.deepcopy(record),
        norm_level,
        registry,
        names_tuple,
        emails_tuple,
        ids_tuple,
    )
