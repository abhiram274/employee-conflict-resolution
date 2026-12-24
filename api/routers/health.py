import logging
from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from api.database import get_db

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Health"])


@router.get("/health")
async def health_check(db: AsyncSession = Depends(get_db)):
    """
    Health check endpoint: queries PostgreSQL database and reports connection status.
    Returns: {"status": "ok", "db": true}
    """
    db_connected = False
    try:
        result = await db.execute(text("SELECT 1"))
        val = result.scalar()
        db_connected = (val == 1)
    except Exception as e:
        logger.error(f"Database health check failed: {e}")
        return {"status": "degraded", "db": False, "error": str(e)}

    return {"status": "ok", "db": db_connected}
