"""
Azure DevOps Sync Service

Provides automatic bidirectional synchronization between Archon and Azure DevOps.
Runs as a background task with configurable sync interval.
"""

import asyncio
import base64
import logging
import os
from datetime import datetime
from typing import Optional

import httpx

logger = logging.getLogger(__name__)

# Configuration
AZURE_ORG = os.getenv("AZURE_DEVOPS_ORG", "")
AZURE_PAT = os.getenv("AZURE_DEVOPS_PAT", "")
AZURE_PROJECT = os.getenv("AZURE_DEVOPS_PROJECT", "")
SYNC_INTERVAL_SECONDS = int(os.getenv("AZURE_SYNC_INTERVAL", "60"))  # Default 1 minute

# Status mappings
ARCHON_TO_AZURE = {
    "new": "New",
    "backend_dev": "Backend dev",
    "frontend_dev": "Frontend dev",
    "backend_tests": "Backend Tests",
    "frontend_tests": "Frontend tests",
    "code_review": "Code Review",
    "ai_analysis": "AI Analysis",
    "done": "Done"
}

AZURE_TO_ARCHON = {
    "New": "new",
    "Backend dev": "backend_dev",
    "Frontend dev": "frontend_dev",
    "Backend Tests": "backend_tests",
    "Frontend tests": "frontend_tests",
    "Code Review": "code_review",
    "AI Analysis": "ai_analysis",
    "Done": "done",
    # Fallbacks
    "To Do": "new",
    "Active": "backend_dev",
    "Resolved": "code_review",
    "Closed": "done"
}


class AzureSyncService:
    """Service for syncing tasks between Archon and Azure DevOps"""
    
    def __init__(self):
        self._running = False
        self._task: Optional[asyncio.Task] = None
        self._last_sync: Optional[datetime] = None
        self._sync_enabled = bool(AZURE_ORG and AZURE_PAT and AZURE_PROJECT)
        
    @property
    def is_configured(self) -> bool:
        """Check if Azure DevOps is configured"""
        return self._sync_enabled
    
    @property
    def is_running(self) -> bool:
        """Check if sync task is running"""
        return self._running
    
    @property
    def last_sync(self) -> Optional[datetime]:
        """Get last sync timestamp"""
        return self._last_sync
    
    def _get_headers(self) -> dict:
        """Get Azure DevOps API headers"""
        creds = f":{AZURE_PAT}"
        encoded = base64.b64encode(creds.encode()).decode()
        return {
            "Authorization": f"Basic {encoded}",
            "Content-Type": "application/json"
        }
    
    def _get_patch_headers(self) -> dict:
        """Get headers for PATCH requests"""
        headers = self._get_headers()
        headers["Content-Type"] = "application/json-patch+json"
        return headers
    
    async def get_azure_work_items(self, top: int = 50) -> list:
        """Fetch work items from Azure DevOps"""
        if not self._sync_enabled:
            return []
        
        headers = self._get_headers()
        project_encoded = AZURE_PROJECT.replace(" ", "%20")
        
        # WIQL query to get all work items
        query = f"SELECT [System.Id], [System.Title], [System.State] FROM workitems WHERE [System.TeamProject] = '{AZURE_PROJECT}' ORDER BY [System.ChangedDate] DESC"
        
        async with httpx.AsyncClient() as client:
            # Execute WIQL query
            wiql_url = f"https://dev.azure.com/{AZURE_ORG}/{project_encoded}/_apis/wit/wiql?api-version=7.0"
            resp = await client.post(wiql_url, headers=headers, json={"query": query})
            
            if resp.status_code != 200:
                logger.error(f"WIQL query failed: {resp.text}")
                return []
            
            work_items = resp.json().get("workItems", [])[:top]
            if not work_items:
                return []
            
            # Get work item details
            ids = ",".join(str(wi["id"]) for wi in work_items)
            details_url = f"https://dev.azure.com/{AZURE_ORG}/_apis/wit/workitems?ids={ids}&api-version=7.0"
            resp = await client.get(details_url, headers=headers)
            
            if resp.status_code != 200:
                logger.error(f"Failed to get work item details: {resp.text}")
                return []
            
            items = []
            for item in resp.json().get("value", []):
                fields = item.get("fields", {})
                items.append({
                    "id": item["id"],
                    "title": fields.get("System.Title", ""),
                    "state": fields.get("System.State", ""),
                    "type": fields.get("System.WorkItemType", ""),
                    "description": fields.get("System.Description", ""),
                    "changed_date": fields.get("System.ChangedDate", ""),
                })
            
            return items
    
    async def import_from_azure(
        self,
        supabase_client,
        project_id: str,
        target_status: str = "ai_analysis",
        area_path: str = "",
        iteration_path: str = "",
        source_state: str = "Done",
    ) -> dict:
        """
        Import work items from Azure DevOps into an Archon project.

        Fetches items matching the given filters and creates Archon tasks
        with the specified target_status. Skips items already imported
        (matched by azure_work_item_id).
        """
        if not self._sync_enabled:
            return {"error": "Azure DevOps not configured", "imported": 0}

        headers = self._get_headers()
        project_encoded = AZURE_PROJECT.replace(" ", "%20")
        stats = {"imported": 0, "skipped": 0, "errors": 0, "total_found": 0}

        # Build WIQL with filters
        conditions = [f"[System.TeamProject] = '{AZURE_PROJECT}'"]
        if source_state:
            conditions.append(f"[System.State] = '{source_state}'")
        if area_path:
            conditions.append(f"[System.AreaPath] UNDER '{area_path}'")
        if iteration_path:
            conditions.append(f"[System.IterationPath] = '{iteration_path}'")

        where_clause = " AND ".join(conditions)
        query = (
            f"SELECT [System.Id], [System.Title], [System.State], [System.WorkItemType] "
            f"FROM WorkItems WHERE {where_clause} ORDER BY [System.ChangedDate] DESC"
        )

        async with httpx.AsyncClient(timeout=30.0) as client:
            # Execute WIQL
            wiql_url = f"https://dev.azure.com/{AZURE_ORG}/{project_encoded}/_apis/wit/wiql?api-version=7.0"
            resp = await client.post(wiql_url, headers=headers, json={"query": query})
            if resp.status_code != 200:
                logger.error(f"Azure WIQL query failed: {resp.text}")
                return {"error": f"WIQL query failed: {resp.status_code}", "imported": 0}

            work_item_refs = resp.json().get("workItems", [])
            stats["total_found"] = len(work_item_refs)

            if not work_item_refs:
                return stats

            # Get existing azure_work_item_ids to skip duplicates
            existing_resp = (
                supabase_client.table("archon_tasks")
                .select("azure_work_item_id")
                .eq("project_id", project_id)
                .not_.is_("azure_work_item_id", "null")
                .execute()
            )
            existing_azure_ids = {
                row["azure_work_item_id"] for row in (existing_resp.data or [])
            }

            # Fetch details in batches of 200
            all_ids = [wi["id"] for wi in work_item_refs]
            batch_size = 200

            for i in range(0, len(all_ids), batch_size):
                batch_ids = all_ids[i : i + batch_size]
                ids_str = ",".join(str(x) for x in batch_ids)
                details_url = (
                    f"https://dev.azure.com/{AZURE_ORG}/{project_encoded}/"
                    f"_apis/wit/workitems?ids={ids_str}"
                    f"&fields=System.Id,System.Title,System.State,"
                    f"System.WorkItemType,System.Description,System.AssignedTo"
                    f"&api-version=7.0"
                )
                resp = await client.get(details_url, headers=headers)
                if resp.status_code != 200:
                    logger.error(f"Failed to fetch work item batch: {resp.text}")
                    stats["errors"] += len(batch_ids)
                    continue

                for item in resp.json().get("value", []):
                    azure_id = item["id"]

                    if azure_id in existing_azure_ids:
                        stats["skipped"] += 1
                        continue

                    fields = item.get("fields", {})
                    title = fields.get("System.Title", f"Azure #{azure_id}")
                    wi_type = fields.get("System.WorkItemType", "")
                    description = fields.get("System.Description", "") or ""
                    assignee_field = fields.get("System.AssignedTo", {})
                    assignee = (
                        assignee_field.get("displayName", "User")
                        if isinstance(assignee_field, dict)
                        else "User"
                    )

                    # Determine task_type from Azure work item type
                    type_lower = wi_type.lower()
                    if "frontend" in type_lower:
                        task_type = "frontend"
                    elif "backend" in type_lower:
                        task_type = "backend"
                    else:
                        task_type = "fullstack"

                    try:
                        task_data = {
                            "project_id": project_id,
                            "title": f"[Azure #{azure_id}] {title}",
                            "description": description[:5000],
                            "status": target_status,
                            "assignee": assignee,
                            "task_order": stats["imported"],
                            "priority": "medium",
                            "task_type": task_type,
                            "azure_work_item_id": azure_id,
                            "checklist": [],
                            "review_notes": [],
                            "created_at": datetime.now().isoformat(),
                            "updated_at": datetime.now().isoformat(),
                        }
                        supabase_client.table("archon_tasks").insert(task_data).execute()
                        existing_azure_ids.add(azure_id)
                        stats["imported"] += 1
                        logger.info(f"Imported Azure #{azure_id}: {title}")
                    except Exception as e:
                        logger.error(f"Failed to import Azure #{azure_id}: {e}")
                        stats["errors"] += 1

        logger.info(
            f"Azure import complete: found={stats['total_found']}, "
            f"imported={stats['imported']}, skipped={stats['skipped']}, errors={stats['errors']}"
        )
        return stats

    async def create_azure_issue(self, title: str, description: str = "") -> Optional[dict]:
        """Create an Issue in Azure DevOps"""
        if not self._sync_enabled:
            return None
        
        headers = self._get_patch_headers()
        project_encoded = AZURE_PROJECT.replace(" ", "%20")
        url = f"https://dev.azure.com/{AZURE_ORG}/{project_encoded}/_apis/wit/workitems/$Issue?api-version=7.0"
        
        body = [{"op": "add", "path": "/fields/System.Title", "value": title}]
        if description:
            body.append({"op": "add", "path": "/fields/System.Description", "value": description})
        
        async with httpx.AsyncClient() as client:
            resp = await client.post(url, headers=headers, json=body)
            
            if resp.status_code in [200, 201]:
                data = resp.json()
                logger.info(f"Created Azure Issue #{data['id']}: {title}")
                return data
            else:
                logger.error(f"Failed to create Azure Issue: {resp.text}")
                return None
    
    async def update_azure_state(self, work_item_id: int, state: str) -> bool:
        """Update work item state in Azure DevOps"""
        if not self._sync_enabled:
            return False
        
        headers = self._get_patch_headers()
        project_encoded = AZURE_PROJECT.replace(" ", "%20")
        url = f"https://dev.azure.com/{AZURE_ORG}/{project_encoded}/_apis/wit/workitems/{work_item_id}?api-version=7.0"
        
        body = [{"op": "add", "path": "/fields/System.State", "value": state}]
        
        async with httpx.AsyncClient() as client:
            resp = await client.patch(url, headers=headers, json=body)
            
            if resp.status_code == 200:
                logger.info(f"Updated Azure #{work_item_id} -> {state}")
                return True
            else:
                logger.warning(f"Failed to update Azure #{work_item_id}: {resp.text}")
                return False
    
    async def sync_once(self, supabase_client) -> dict:
        """
        Perform one sync cycle.
        
        Returns dict with sync statistics.
        """
        if not self._sync_enabled:
            return {"error": "Azure DevOps not configured", "synced": 0}
        
        stats = {"pushed": 0, "pulled": 0, "updated": 0, "errors": 0}
        
        try:
            # Get all Archon tasks with azure_work_item_id
            archon_tasks_resp = supabase_client.table("archon_tasks").select("*").execute()
            archon_tasks = archon_tasks_resp.data or []
            
            # Get Azure work items
            azure_items = await self.get_azure_work_items(top=100)
            azure_by_id = {item["id"]: item for item in azure_items}
            
            # Build mapping of azure_work_item_id -> archon task
            archon_by_azure_id = {}
            for task in archon_tasks:
                azure_id = task.get("azure_work_item_id")
                if azure_id:
                    archon_by_azure_id[azure_id] = task
            
            # 1. Push new Archon tasks to Azure
            for task in archon_tasks:
                # Skip if already synced or imported from Azure
                if task.get("azure_work_item_id"):
                    continue
                if task.get("title", "").startswith("[Azure #"):
                    continue
                
                # Create in Azure
                result = await self.create_azure_issue(
                    title=f"[Archon] {task['title']}",
                    description=task.get("description", "")
                )
                
                if result:
                    # Update Archon task with azure_work_item_id
                    azure_id = result["id"]
                    supabase_client.table("archon_tasks").update({
                        "azure_work_item_id": azure_id,
                        "updated_at": datetime.now().isoformat()
                    }).eq("id", task["id"]).execute()
                    
                    # Set correct state in Azure
                    archon_status = task.get("status", "new")
                    azure_state = ARCHON_TO_AZURE.get(archon_status, "New")
                    if azure_state != "New":
                        await self.update_azure_state(azure_id, azure_state)
                    
                    stats["pushed"] += 1
                else:
                    stats["errors"] += 1
            
            # 2. Sync status changes (bidirectional) — skip imported tasks
            for azure_id, archon_task in archon_by_azure_id.items():
                # Skip tasks imported from Azure (they live in Archon's workflow now)
                if archon_task.get("title", "").startswith("[Azure #"):
                    continue

                azure_item = azure_by_id.get(azure_id)
                if not azure_item:
                    continue
                
                archon_status = archon_task.get("status", "new")
                azure_state = azure_item.get("state", "New")
                expected_azure_state = ARCHON_TO_AZURE.get(archon_status, "New")
                expected_archon_status = AZURE_TO_ARCHON.get(azure_state, "new")
                
                # Compare timestamps to determine which is newer
                archon_updated = archon_task.get("updated_at", "")
                azure_changed = azure_item.get("changed_date", "")
                
                if azure_state != expected_azure_state:
                    # States differ - sync based on which was updated more recently
                    # For now, Azure wins (user likely moved card on board)
                    if expected_archon_status != archon_status:
                        supabase_client.table("archon_tasks").update({
                            "status": expected_archon_status,
                            "updated_at": datetime.now().isoformat()
                        }).eq("id", archon_task["id"]).execute()
                        logger.info(f"Synced Archon task {archon_task['id']}: {archon_status} -> {expected_archon_status}")
                        stats["updated"] += 1
            
            self._last_sync = datetime.now()
            logger.info(f"Sync completed: pushed={stats['pushed']}, updated={stats['updated']}, errors={stats['errors']}")
            
        except Exception as e:
            logger.error(f"Sync error: {e}", exc_info=True)
            stats["errors"] += 1
        
        return stats
    
    async def _sync_loop(self, supabase_client):
        """Background sync loop"""
        logger.info(f"Starting Azure sync loop (interval: {SYNC_INTERVAL_SECONDS}s)")
        
        while self._running:
            try:
                await self.sync_once(supabase_client)
            except Exception as e:
                logger.error(f"Sync loop error: {e}", exc_info=True)
            
            await asyncio.sleep(SYNC_INTERVAL_SECONDS)
        
        logger.info("Azure sync loop stopped")
    
    def start(self, supabase_client):
        """Start background sync task"""
        if not self._sync_enabled:
            logger.warning("Azure DevOps not configured, sync disabled")
            return False
        
        if self._running:
            logger.warning("Sync already running")
            return False
        
        self._running = True
        self._task = asyncio.create_task(self._sync_loop(supabase_client))
        logger.info("Azure sync service started")
        return True
    
    def stop(self):
        """Stop background sync task"""
        if not self._running:
            return
        
        self._running = False
        if self._task:
            self._task.cancel()
            self._task = None
        logger.info("Azure sync service stopped")


# Singleton instance
azure_sync_service = AzureSyncService()
