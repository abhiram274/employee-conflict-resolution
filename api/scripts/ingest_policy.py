import os
import re
import sys
import uuid
import argparse
import logging
from typing import List, Dict, Tuple, Optional, Any
from pathlib import Path

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession
import asyncio

from api.database import AsyncSessionLocal
from api.models import DEFAULT_COMPANY_ID, PolicyVersion, PolicyChunk
from api.services.embedding import embed_texts

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("ingest_policy")


def extract_text_from_pdf(file_path: str) -> str:
    """Extracts raw text from a PDF file using pypdf (or PyPDF2 fallback)."""
    try:
        from pypdf import PdfReader
    except ImportError:
        from PyPDF2 import PdfReader
    reader = PdfReader(file_path)
    full_text = []
    for page_idx, page in enumerate(reader.pages):
        text = page.extract_text()
        if text:
            full_text.append(text)
    return "\n\n".join(full_text)


def extract_text_from_docx(file_path: str) -> str:
    """Extracts text paragraphs from a DOCX file using python-docx."""
    import docx
    doc = docx.Document(file_path)
    paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
    return "\n\n".join(paragraphs)


def extract_text_from_file(file_path: str) -> str:
    """Extracts text depending on file extension (.pdf, .docx, .txt, .md)."""
    ext = os.path.splitext(file_path)[1].lower()
    if ext == ".pdf":
        return extract_text_from_pdf(file_path)
    elif ext == ".docx":
        return extract_text_from_docx(file_path)
    elif ext in [".txt", ".md"]:
        with open(file_path, "r", encoding="utf-8") as f:
            return f.read()
    else:
        raise ValueError(f"Unsupported file format: {ext}. Only PDF, DOCX, TXT, and MD are supported.")


# Regex to detect clause headings like:
# "4.2 Harassment"
# "Section 3.1: Code of Conduct"
# "Clause 1.4 - Whistleblower Protection"
# "5.1.2 Overtime and Compensation"
CLAUSE_HEADING_REGEX = re.compile(
    r"^(?:Section|Clause|Article)?\s*(\d+(?:\.\d+)+|\d+)\s*[:\.\-]?\s+(.+)$",
    re.MULTILINE | re.IGNORECASE
)


def chunk_by_clause(raw_text: str) -> Tuple[List[Dict[str, str]], List[str]]:
    """
    Chunks document text by numbered clause headings.
    Falls back to paragraph-level chunking with overlap if fewer than 2 clauses are identified.
    Returns: (chunks_list, failed_clauses)
    """
    lines = raw_text.splitlines()
    chunks: List[Dict[str, str]] = []
    failed_clauses: List[str] = []

    current_clause_ref: Optional[str] = None
    current_title: Optional[str] = None
    current_body_lines: List[str] = []

    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue

        match = CLAUSE_HEADING_REGEX.match(stripped)
        if match:
            # Save previous clause if present
            if current_clause_ref and current_title:
                content = "\n".join(current_body_lines).strip()
                if content:
                    chunks.append({
                        "clause_ref": current_clause_ref,
                        "title": current_title,
                        "content": content
                    })
                else:
                    failed_clauses.append(f"{current_clause_ref} {current_title} (Empty body)")

            current_clause_ref = match.group(1).strip()
            current_title = match.group(2).strip()
            current_body_lines = []
        else:
            if current_clause_ref is not None:
                current_body_lines.append(stripped)

    # Append trailing clause
    if current_clause_ref and current_title:
        content = "\n".join(current_body_lines).strip()
        if content:
            chunks.append({
                "clause_ref": current_clause_ref,
                "title": current_title,
                "content": content
            })
        else:
            failed_clauses.append(f"{current_clause_ref} {current_title} (Empty body)")

    # Fallback to paragraph chunking if clause detection yielded nothing or too little
    if len(chunks) < 2:
        logger.warning("Fewer than 2 clause headings found. Falling back to paragraph chunking with overlap.")
        paragraphs = [p.strip() for p in raw_text.split("\n\n") if len(p.strip()) > 30]
        chunks = []
        chunk_window = 2
        step = 1
        for i in range(0, len(paragraphs), step):
            window_paras = paragraphs[i:i + chunk_window]
            if not window_paras:
                break
            combined = "\n\n".join(window_paras)
            chunks.append({
                "clause_ref": f"P.{len(chunks) + 1}",
                "title": f"Handbook Section P.{len(chunks) + 1}",
                "content": combined
            })

    return chunks, failed_clauses


async def ingest_policy_file(
    file_path: str,
    version_label: str,
    company_id: str = DEFAULT_COMPANY_ID,
) -> Dict[str, Any]:
    """
    Ingests a policy file (PDF/DOCX/TXT), parses clauses, embeds with sentence-transformers,
    inserts into PostgreSQL pgvector, and sets this version as the single active policy version.
    """
    path_obj = Path(file_path)
    if not path_obj.exists():
        raise FileNotFoundError(f"File not found: {file_path}")

    filename = path_obj.name
    logger.info(f"Extracting content from '{filename}'...")
    raw_text = extract_text_from_file(file_path)

    logger.info("Chunking text by clause...")
    chunks, failed_clauses = chunk_by_clause(raw_text)

    if not chunks:
        raise ValueError("Failed to extract any usable clauses or paragraphs from the file.")

    logger.info(f"Extracted {len(chunks)} clauses. Computing 384-d embeddings using all-MiniLM-L6-v2...")
    texts_to_embed = [f"{c['clause_ref']} - {c['title']}: {c['content']}" for c in chunks]
    embeddings = embed_texts(texts_to_embed)

    version_id = str(uuid.uuid4())

    async with AsyncSessionLocal() as session:
        async with session.begin():
            # 1. Deactivate existing policy versions for this company only
            await session.execute(
                update(PolicyVersion)
                .where(PolicyVersion.company_id == company_id)
                .values(is_active=False)
            )

            # 2. Create new active policy version
            new_version = PolicyVersion(
                id=version_id,
                company_id=company_id,
                label=version_label,
                source_filename=filename,
                is_active=True
            )
            session.add(new_version)
            await session.flush()

            # 3. Create chunks with embeddings
            total_tokens = 0
            for idx, c in enumerate(chunks):
                # Approximation: 1 word ~ 1.3 tokens
                words_count = len(c["content"].split())
                token_count = int(words_count * 1.3)
                total_tokens += token_count

                chunk_row = PolicyChunk(
                    id=str(uuid.uuid4()),
                    company_id=company_id,
                    policy_version_id=version_id,
                    clause_ref=c["clause_ref"],
                    title=c["title"],
                    content=c["content"],
                    token_count=token_count,
                    embedding=embeddings[idx]
                )
                session.add(chunk_row)

    avg_length = total_tokens // len(chunks) if chunks else 0

    summary = {
        "policy_version_id": version_id,
        "label": version_label,
        "filename": filename,
        "chunks_created": len(chunks),
        "average_token_length": avg_length,
        "failed_clauses_count": len(failed_clauses),
        "failed_clauses": failed_clauses
    }

    logger.info("=== Policy Ingestion Summary ===")
    logger.info(f"Version ID: {summary['policy_version_id']}")
    logger.info(f"Label: {summary['label']}")
    logger.info(f"Total Chunks Created: {summary['chunks_created']}")
    logger.info(f"Average Token Length: {summary['average_token_length']}")
    logger.info(f"Failed / Empty Clauses: {summary['failed_clauses_count']}")
    if failed_clauses:
        for fc in failed_clauses:
            logger.warning(f"  - {fc}")

    return summary


def main():
    parser = argparse.ArgumentParser(description="Ingest an HR Policy document into PostgreSQL pgvector.")
    parser.add_argument("--file", "-f", required=True, help="Path to PDF or DOCX policy file")
    parser.add_argument("--label", "-l", required=True, help="Version label (e.g. 'v1.0-2026')")
    args = parser.parse_args()

    asyncio.run(ingest_policy_file(args.file, args.label))


if __name__ == "__main__":
    main()
