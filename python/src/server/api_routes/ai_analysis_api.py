"""
AI Analysis API Routes

Endpoints for AI-powered analysis pipeline:
- POST /api/ai-analysis/summary — Stage 1: Generate summary from AI Analysis tasks
- POST /api/ai-analysis/incident-analysis — Stage 2: Predict production incidents via GitLab code analysis
"""

import logging

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ..config.logfire_config import get_logger
from ..services.ai_analysis_service import ai_analysis_service

logger = get_logger(__name__)

router = APIRouter(prefix="/api/ai-analysis", tags=["ai-analysis"])


class SummaryRequest(BaseModel):
    """Request to run the Summary Agent (Stage 1)."""
    project_id: str = Field(..., description="Project UUID")


class GitLabProject(BaseModel):
    """A GitLab project to include in the incident analysis."""
    id: str = Field(..., description="GitLab project ID (numeric)")
    label: str = Field(..., description="Human-readable label (e.g. 'Backend', 'Frontend')")


class IncidentAnalysisRequest(BaseModel):
    """Request to run the Incident Analysis Agent (Stage 2)."""
    project_id: str = Field(..., description="Project UUID")
    task_id: str = Field(..., description="Summary task ID from Checked column")
    gitlab_url: str = Field(..., description="GitLab instance URL (e.g. https://gitlab.indigosoft.net)")
    gitlab_token: str = Field(..., description="GitLab private access token")
    gitlab_project_ids: list[GitLabProject] = Field(..., description="List of GitLab projects to analyze")


@router.post("/summary")
async def run_summary_agent(request: SummaryRequest):
    """
    Stage 1: Summary Agent
    
    Analyzes all tasks in AI Analysis column, generates a consolidated summary,
    creates a new task in Checked column with the summary and system prompt.
    """
    try:
        result = await ai_analysis_service.run_summary_agent(request.project_id)

        if not result.get("success"):
            raise HTTPException(status_code=400, detail=result.get("error", "Summary generation failed"))

        return result

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Summary agent failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Summary agent error: {str(e)}")


@router.post("/incident-analysis")
async def run_incident_analysis_agent(request: IncidentAnalysisRequest):
    """
    Stage 2: Incident Analysis Agent
    
    Connects to GitLab, analyzes code changes, project structure, and critical files,
    predicts potential production incidents based on summary + code.
    """
    try:
        gitlab_config = {
            "gitlab_url": request.gitlab_url,
            "gitlab_token": request.gitlab_token,
            "gitlab_project_ids": [{"id": p.id, "label": p.label} for p in request.gitlab_project_ids],
        }

        result = await ai_analysis_service.run_incident_analysis_agent(
            project_id=request.project_id,
            task_id=request.task_id,
            gitlab_config=gitlab_config,
        )

        if not result.get("success"):
            raise HTTPException(status_code=400, detail=result.get("error", "Incident analysis failed"))

        return result

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Incident analysis agent failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Incident analysis agent error: {str(e)}")
