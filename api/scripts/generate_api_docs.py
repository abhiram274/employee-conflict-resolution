"""
Generate API Reference Documentation directly from the FastAPI OpenAPI schema.

Outputs:
- docs/openapi.json
- docs/API_REFERENCE.md

Usage:
    python -m api.scripts.generate_api_docs
"""

import json
import sys
from pathlib import Path
from typing import Any, Dict, List

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from api.main import app


def _resolve_schema_name(schema: Dict[str, Any]) -> str:
    if not schema:
        return "any"
    if "$ref" in schema:
        return schema["$ref"].split("/")[-1]
    if schema.get("type") == "array":
        return f"array[{_resolve_schema_name(schema.get('items', {}))}]"
    return str(schema.get("type", "object"))


def generate_api_reference(output_dir: Path = Path("docs")) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    schema = app.openapi()

    openapi_path = output_dir / "openapi.json"
    openapi_path.write_text(json.dumps(schema, indent=2), encoding="utf-8")

    lines: List[str] = [
        f"# {schema.get('info', {}).get('title', 'ResolvAI API Reference')}",
        "",
        f"- **Version:** `{schema.get('info', {}).get('version', '1.0.0')}`",
        f"- **Description:** {schema.get('info', {}).get('description', '')}",
        "- **Authentication:** Bearer JWT (`Authorization: Bearer <token>`) issued via `POST /auth/login`.",
        "- **Roles:** `employee`, `hr_reviewer`, `hr_leadership` (enforced server-side via FastAPI `require_role(...)` dependencies).",
        "",
        "## HTTP Endpoints",
        "",
    ]

    paths: Dict[str, Dict[str, Any]] = schema.get("paths", {})
    for path in sorted(paths.keys()):
        methods = paths[path]
        for method, op in methods.items():
            if method.lower() not in {"get", "post", "put", "patch", "delete"}:
                continue
            tags = ", ".join(op.get("tags", ["General"]))
            summary = op.get("summary") or op.get("operationId") or ""
            description = (op.get("description") or "").strip()
            lines.append(f"### `{method.upper()} {path}`")
            lines.append(f"- **Tags:** {tags}")
            if summary:
                lines.append(f"- **Summary:** {summary}")
            if description:
                clean_desc = " ".join(description.split())
                lines.append(f"- **Description:** {clean_desc}")

            params = op.get("parameters", [])
            if params:
                lines.append("- **Parameters:**")
                for p in params:
                    loc = p.get("in", "query")
                    req = "required" if p.get("required") else "optional"
                    ptype = _resolve_schema_name(p.get("schema", {}))
                    pdesc = p.get("description") or ""
                    lines.append(f"  - `{p.get('name')}` (`{loc}`, `{ptype}`, {req}): {pdesc}".rstrip(": "))

            req_body = op.get("requestBody", {})
            if req_body:
                content = req_body.get("content", {})
                ctypes = ", ".join(content.keys())
                first_schema = next(iter(content.values()), {}).get("schema", {})
                lines.append(f"- **Request Body (`{ctypes}`):** `{_resolve_schema_name(first_schema)}`")

            responses = op.get("responses", {})
            if responses:
                codes = ", ".join(f"`{code}` ({r.get('description', '')})" for code, r in sorted(responses.items()))
                lines.append(f"- **Responses:** {codes}")
            lines.append("")

    lines.extend(
        [
            "## WebSocket Endpoint",
            "",
            "### `WS /ws/chat?token=<jwt>`",
            "- **Allowed Roles:** `employee`, `hr_reviewer` (`4401` on missing/invalid JWT, `4403` for `hr_leadership`).",
            "- **Client Payload:** `{\"employee_id\": \"EMP001\", \"message\": \"...\", \"conversation_id\": null, \"new_query\": true, \"files\": []}`",
            "- **Server Frames:** `status`, `stream_start`, `token`, `stream_end`, `verdict`, `error` (graceful user-facing text only; never raw tracebacks).",
            "",
            "## Component Schemas",
            "",
        ]
    )

    schemas = schema.get("components", {}).get("schemas", {})
    for sname in sorted(schemas.keys()):
        sdef = schemas[sname]
        props = sdef.get("properties", {})
        required = set(sdef.get("required", []))
        lines.append(f"### `{sname}`")
        if props:
            for pname, pdef in props.items():
                ptype = _resolve_schema_name(pdef)
                req_mark = " *(required)*" if pname in required else ""
                lines.append(f"- `{pname}`: `{ptype}`{req_mark}")
        else:
            lines.append(f"- Type: `{sdef.get('type', 'object')}`")
        lines.append("")

    md_path = output_dir / "API_REFERENCE.md"
    md_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"Generated OpenAPI schema at {openapi_path} and API reference at {md_path}")
    return md_path


if __name__ == "__main__":
    generate_api_reference()
