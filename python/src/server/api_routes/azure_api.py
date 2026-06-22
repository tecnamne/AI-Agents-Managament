"""
Azure DevOps Sync API Routes

Provides endpoints for Azure DevOps integration management.
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..services.azure_sync_service import azure_sync_service
from ..utils import get_supabase_client

router = APIRouter(prefix="/api/azure", tags=["Azure DevOps"])


class AzureImportRequest(BaseModel):
    project_id: str
    target_status: str = "ai_analysis"
    area_path: str = ""
    iteration_path: str = ""
    source_state: str = "Done"


@router.get("/status")
async def get_sync_status():
    """Get Azure DevOps sync service status"""
    return {
        "configured": azure_sync_service.is_configured,
        "running": azure_sync_service.is_running,
        "last_sync": azure_sync_service.last_sync.isoformat() if azure_sync_service.last_sync else None
    }


@router.post("/sync")
async def trigger_sync():
    """Manually trigger a sync cycle"""
    if not azure_sync_service.is_configured:
        raise HTTPException(status_code=400, detail="Azure DevOps not configured")
    
    supabase = get_supabase_client()
    stats = await azure_sync_service.sync_once(supabase)
    
    return {
        "success": stats.get("errors", 0) == 0,
        "stats": stats
    }


@router.post("/start")
async def start_sync_service():
    """Start the background sync service"""
    if not azure_sync_service.is_configured:
        raise HTTPException(status_code=400, detail="Azure DevOps not configured")
    
    if azure_sync_service.is_running:
        return {"message": "Sync service already running"}
    
    supabase = get_supabase_client()
    azure_sync_service.start(supabase)
    
    return {"message": "Sync service started"}


@router.post("/stop")
async def stop_sync_service():
    """Stop the background sync service"""
    azure_sync_service.stop()
    return {"message": "Sync service stopped"}


@router.post("/import")
async def import_from_azure(request: AzureImportRequest):
    """
    Import work items from Azure DevOps into an Archon project.

    Fetches items matching filters (area_path, iteration_path, source_state)
    and creates tasks in the specified project with the target_status.
    Skips already imported items (by azure_work_item_id).
    """
    if not azure_sync_service.is_configured:
        raise HTTPException(status_code=400, detail="Azure DevOps not configured")

    supabase = get_supabase_client()
    stats = await azure_sync_service.import_from_azure(
        supabase_client=supabase,
        project_id=request.project_id,
        target_status=request.target_status,
        area_path=request.area_path,
        iteration_path=request.iteration_path,
        source_state=request.source_state,
    )

    if "error" in stats:
        raise HTTPException(status_code=500, detail=stats["error"])

    return {
        "success": stats.get("errors", 0) == 0,
        "stats": stats,
    }
