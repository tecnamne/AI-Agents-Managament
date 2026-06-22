"""
Sprint Review Plan API Routes

Endpoints for generating sprint review plans:
- POST /api/sprint-review/generate — Generate a sprint review plan from Azure DevOps Wiki + Work Items
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ..config.logfire_config import get_logger
from ..services.sprint_review_service import sprint_review_service

logger = get_logger(__name__)

router = APIRouter(prefix="/api/sprint-review", tags=["sprint-review"])


class SprintReviewRequest(BaseModel):
    """Request to generate a Sprint Review Plan."""
    project_id: str = Field(..., description="Archon project UUID")


@router.post("/generate")
async def generate_sprint_review_plan(request: SprintReviewRequest):
    """
    Generate a Sprint Review Plan.

    Fetches the latest Sprint wiki page from Azure DevOps,
    reads Release Notes for each work item, and uses AI to
    generate concise descriptions for stakeholder presentation.
    """
    try:
        result = await sprint_review_service.generate_sprint_review_plan(request.project_id)

        if not result.get("success"):
            raise HTTPException(status_code=400, detail=result.get("error", "Sprint review plan generation failed"))

        return result

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Sprint review plan generation failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Sprint review plan error: {str(e)}")
