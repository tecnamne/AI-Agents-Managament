"""
Sprint Review Plan Service

Generates a sprint review plan by:
1. Fetching the latest Sprint wiki page from Azure DevOps
2. Parsing work item IDs from the document structure
3. Fetching Release Notes for each work item
4. Using LLM to generate concise 1-2 sentence descriptions
5. Producing a formatted sprint review plan
"""

import base64
import logging
import os
import re
from datetime import datetime
from typing import Any

import httpx

from ..config.logfire_config import get_logger
from .llm_provider_service import extract_message_text, get_llm_client
from .projects.task_service import TaskService

logger = get_logger(__name__)

# Azure DevOps configuration (reuses the same env vars as azure_sync_service)
AZURE_ORG = os.getenv("AZURE_DEVOPS_ORG", "")
AZURE_PAT = os.getenv("AZURE_DEVOPS_PAT", "")
AZURE_PROJECT = os.getenv("AZURE_DEVOPS_PROJECT", "")

# Wiki configuration
WIKI_IDENTIFIER = "ExamplePlatform.wiki"
SPRINT_REVIEWS_PAGE_ID = 75  # Page ID for Sprint reviews parent
SPRINT_REVIEWS_PAGE_PATH = "/ExamplePlatform/Tech Department/Division 11/Спринты/Silver/Sprint reviews"

# Work item regex: matches Wiki markdown lines like:
# * 🏷️ [Product Backlog Item 3575](https://dev.azure.com/...): Title
# * 🐞 [Bug 5713](https://dev.azure.com/...): Title
WORK_ITEM_PATTERN = re.compile(
    r"^(\s*\*\s+)(🏷️|🐞)\s+\[(Product Backlog Item|Bug)\s+(\d+)\]\([^)]+\):\s*(.*)$",
    re.MULTILINE,
)

# System prompt for the Sprint Review Plan generator
SPRINT_REVIEW_SYSTEM_PROMPT = """Ты — AI-ассистент, который помогает составлять план проведения Sprint Review для стейкхолдеров.

Твоя задача: на основании Release Notes и описания задачи составить КРАТКОЕ описание (1-2 предложения), понятное стейкхолдерам на демо.

## Правила:
1. **Краткость**: максимум 1-2 предложения. Стейкхолдеры не читают длинные тексты.
2. **Язык**: пиши на русском, используй понятные бизнес-термины (не технический жаргон).
3. **Фокус на результат**: описывай ЧТО было сделано и КАКОЙ эффект для пользователя, а не КАК технически реализовано.
4. **Для багов**: кратко опиши проблему и что было исправлено.
5. **Для PBI (Product Backlog Item)**: опиши что нового получил пользователь/система.
6. **Если Release Notes пустые**: используй заголовок задачи и описание, чтобы составить краткое резюме.
7. **НЕ добавляй** технических деталей вроде имён классов, методов, файлов — только бизнес-описание.
8. **НЕ выдумывай** факты. Если информации недостаточно — напиши "Описание задачи недоступно, требуется ручное заполнение."

## Формат ответа:
Верни ТОЛЬКО текст описания (1-2 предложения), без маркеров, без номеров, без заголовков.
"""


class SprintReviewService:
    """Service for generating sprint review plans from Azure DevOps Wiki + Work Items."""

    def __init__(self):
        self.task_service = TaskService()

    def _get_headers(self) -> dict[str, str]:
        """Get Azure DevOps API headers with Basic Auth."""
        creds = f":{AZURE_PAT}"
        encoded = base64.b64encode(creds.encode()).decode()
        return {
            "Authorization": f"Basic {encoded}",
            "Content-Type": "application/json",
        }

    async def generate_sprint_review_plan(self, project_id: str) -> dict[str, Any]:
        """
        Main entry point: generate a sprint review plan.

        1. Fetch latest Sprint wiki page from Azure DevOps
        2. Parse all work item IDs
        3. Fetch Release Notes for each work item
        4. Generate descriptions via LLM
        5. Create a task in the project with the formatted plan

        Args:
            project_id: Archon project UUID

        Returns:
            dict with success status, plan preview, and task info
        """
        if not all([AZURE_ORG, AZURE_PAT, AZURE_PROJECT]):
            return {"success": False, "error": "Azure DevOps not configured (AZURE_DEVOPS_ORG, PAT, PROJECT)"}

        logger.info(f"Starting Sprint Review Plan generation for project {project_id}")

        # Step 1: Find and fetch the latest Sprint wiki page
        wiki_content, sprint_name = await self._fetch_latest_sprint_wiki_page()
        if not wiki_content:
            return {"success": False, "error": f"Failed to fetch Sprint wiki page: {sprint_name}"}

        logger.info(f"Fetched wiki page: {sprint_name} ({len(wiki_content)} chars)")

        # Step 2: Extract work item IDs from the wiki content
        work_item_ids = self._extract_work_item_ids(wiki_content)
        if not work_item_ids:
            return {"success": False, "error": "No work item IDs found in the Sprint wiki page"}

        logger.info(f"Found {len(work_item_ids)} unique work items in the wiki page")

        # Step 3: Fetch Release Notes for all work items
        work_items_data = await self._fetch_work_items_with_release_notes(work_item_ids)
        logger.info(f"Fetched details for {len(work_items_data)} work items")

        # Step 4: Generate descriptions via LLM for each work item
        descriptions = await self._generate_descriptions(work_items_data)
        logger.info(f"Generated {len(descriptions)} descriptions")

        # Step 5: Build the final formatted plan
        formatted_plan = self._build_formatted_plan(wiki_content, descriptions)

        # Step 6: Create a task in the project
        task_title = f"[Sprint Review Plan] {sprint_name} ({datetime.now().strftime('%d.%m.%Y %H:%M')})"

        success, result = await self.task_service.create_task(
            project_id=project_id,
            title=task_title,
            description=formatted_plan,
            assignee="AI Agent",
            priority="high",
            task_type="fullstack",
            force_status="summary",
        )

        if not success:
            return {
                "success": False,
                "error": f"Failed to create plan task: {result.get('error', 'Unknown error')}",
            }

        logger.info(f"Sprint Review Plan created: {task_title}")

        return {
            "success": True,
            "sprint_name": sprint_name,
            "work_items_processed": len(work_items_data),
            "descriptions_generated": len(descriptions),
            "task_id": result.get("task", {}).get("id"),
            "plan_preview": formatted_plan[:500] + "..." if len(formatted_plan) > 500 else formatted_plan,
        }

    async def _fetch_latest_sprint_wiki_page(self) -> tuple[str | None, str]:
        """
        Fetch the latest Sprint-N page from Azure DevOps Wiki.

        Lists child pages under Sprint-reviews (by page ID), finds the
        one with the highest sprint number, and retrieves its content by path.

        Returns:
            Tuple of (page_content, sprint_name_or_error)
        """
        headers = self._get_headers()
        project_encoded = AZURE_PROJECT.replace(" ", "%20")
        base_wiki_url = f"https://dev.azure.com/{AZURE_ORG}/{project_encoded}/_apis/wiki/wikis/{WIKI_IDENTIFIER}"

        async with httpx.AsyncClient(timeout=30.0) as client:
            # List child pages under Sprint-reviews by page ID
            list_url = (
                f"{base_wiki_url}/pages/{SPRINT_REVIEWS_PAGE_ID}"
                f"?recursionLevel=oneLevel&includeContent=false&api-version=7.0"
            )
            resp = await client.get(list_url, headers=headers)

            if resp.status_code != 200:
                logger.error(f"Failed to list Sprint-reviews pages: {resp.status_code} {resp.text}")
                return None, f"Wiki API error: {resp.status_code}"

            page_data = resp.json()
            sub_pages = page_data.get("subPages", [])

            if not sub_pages:
                return None, "No sprint pages found under Sprint-reviews"

            # Find the latest Sprint-N page by extracting sprint numbers
            sprint_pages = []
            for page in sub_pages:
                page_path = page.get("path", "")
                page_name = page_path.split("/")[-1] if "/" in page_path else page_path

                # Extract sprint number from name like "Sprint 49"
                num_match = re.search(r"Sprint[- ]?(\d+)", page_name, re.IGNORECASE)
                if num_match:
                    sprint_num = int(num_match.group(1))
                    sprint_pages.append({
                        "path": page_path,
                        "number": sprint_num,
                        "name": page_name,
                    })

            if not sprint_pages:
                return None, "No Sprint-N pages found (expected format: Sprint 49)"

            # Sort by sprint number descending and take the latest
            sprint_pages.sort(key=lambda p: p["number"], reverse=True)
            latest = sprint_pages[0]

            logger.info(f"Latest sprint page: {latest['name']} (number {latest['number']})")

            # Fetch content by path (subPages don't return IDs in Azure DevOps Wiki API)
            import urllib.parse
            encoded_path = urllib.parse.quote(latest["path"], safe="/")
            content_url = (
                f"{base_wiki_url}/pages?path={encoded_path}"
                f"&includeContent=true&api-version=7.0"
            )
            resp = await client.get(content_url, headers=headers)

            if resp.status_code != 200:
                logger.error(f"Failed to fetch sprint page content: {resp.status_code} {resp.text}")
                return None, f"Failed to fetch page {latest['name']}: {resp.status_code}"

            content = resp.json().get("content", "")
            if not content:
                return None, f"Sprint page {latest['name']} has no content"

            return content, latest["name"].replace("-", " ")

    def _extract_work_item_ids(self, wiki_content: str) -> list[int]:
        """Extract unique work item IDs from the wiki markdown content."""
        matches = WORK_ITEM_PATTERN.findall(wiki_content)
        ids = list(dict.fromkeys(int(m[3]) for m in matches))  # Preserve order, deduplicate
        return ids

    async def _fetch_work_items_with_release_notes(self, work_item_ids: list[int]) -> dict[int, dict[str, str]]:
        """
        Fetch work item details including Release Notes from Azure DevOps.

        Returns dict mapping work_item_id -> {title, type, release_notes, description}
        """
        headers = self._get_headers()
        project_encoded = AZURE_PROJECT.replace(" ", "%20")
        result: dict[int, dict[str, str]] = {}

        # Fetch in batches of 200
        batch_size = 200
        async with httpx.AsyncClient(timeout=60.0) as client:
            for i in range(0, len(work_item_ids), batch_size):
                batch = work_item_ids[i:i + batch_size]
                ids_str = ",".join(str(x) for x in batch)

                # Fetch with $expand=all to get all fields including Release Notes
                details_url = (
                    f"https://dev.azure.com/{AZURE_ORG}/{project_encoded}"
                    f"/_apis/wit/workitems?ids={ids_str}&$expand=all&api-version=7.0"
                )
                resp = await client.get(details_url, headers=headers)

                if resp.status_code != 200:
                    logger.error(f"Failed to fetch work items batch: {resp.status_code} {resp.text}")
                    continue

                for item in resp.json().get("value", []):
                    wi_id = item["id"]
                    fields = item.get("fields", {})

                    # Try several field names for Release Notes
                    release_notes = (
                        fields.get("Microsoft.VSTS.Common.ReleaseNote", "")
                        or fields.get("Microsoft.VSTS.Common.ReleaseNotes", "")
                        or fields.get("Custom.ReleaseNotes", "")
                        or fields.get("Custom.ReleaseNote", "")
                        or ""
                    )

                    # Also check any field with "release" in its name (case-insensitive)
                    if not release_notes:
                        for field_name, field_value in fields.items():
                            if "release" in field_name.lower() and isinstance(field_value, str) and field_value.strip():
                                release_notes = field_value
                                logger.info(f"Found Release Notes in custom field '{field_name}' for WI #{wi_id}")
                                break

                    # Clean HTML from release notes and description
                    release_notes = self._clean_html(release_notes)
                    description = self._clean_html(fields.get("System.Description", "") or "")

                    result[wi_id] = {
                        "title": fields.get("System.Title", ""),
                        "type": fields.get("System.WorkItemType", ""),
                        "state": fields.get("System.State", ""),
                        "release_notes": release_notes,
                        "description": description[:3000] if description else "",
                    }

        return result

    def _clean_html(self, text: str) -> str:
        """Remove HTML tags and normalize whitespace."""
        if not text:
            return ""
        clean = re.sub(r"<[^>]+>", " ", text)
        clean = re.sub(r"&nbsp;", " ", clean)
        clean = re.sub(r"&amp;", "&", clean)
        clean = re.sub(r"&lt;", "<", clean)
        clean = re.sub(r"&gt;", ">", clean)
        clean = re.sub(r"\s+", " ", clean).strip()
        return clean

    async def _generate_descriptions(self, work_items: dict[int, dict[str, str]]) -> dict[int, str]:
        """
        Use LLM to generate a 1-2 sentence description for each work item.

        Sends all work items in a single batch prompt for efficiency.
        """
        if not work_items:
            return {}

        # Build batch prompt with all work items
        items_text_parts = []
        id_list = []

        for wi_id, data in work_items.items():
            id_list.append(wi_id)
            item_type = data["type"]
            title = data["title"]
            release_notes = data["release_notes"] or "Нет Release Notes"
            description = data["description"][:500] if data["description"] else "Нет описания"

            items_text_parts.append(
                f"### Work Item #{wi_id} ({item_type})\n"
                f"**Заголовок**: {title}\n"
                f"**Release Notes**: {release_notes}\n"
                f"**Описание**: {description}\n"
            )

        user_prompt = f"""Составь краткие описания (1-2 предложения каждое) для следующих задач спринта.
Описания будут использоваться на Sprint Review для стейкхолдеров.

Для каждой задачи верни ответ строго в формате:
#ID: Описание

Где ID — это номер задачи (без решётки в ответе), а описание — 1-2 предложения.

Пример ответа:
#3575: Реализована возможность отмечать избранные элементы через чекбоксы вместо звёздочек для удобства работы.
#5713: Исправлена проблема, при которой кнопка "Discard Changes" не появлялась после изменений в модальном окне настроек символа.

Вот задачи:

{chr(10).join(items_text_parts)}

ВАЖНО: Верни описание для КАЖДОЙ задачи из списка. Не пропускай ни одну."""

        try:
            async with get_llm_client() as client:
                response = await client.chat.completions.create(
                    model="gpt-4o-mini",
                    messages=[
                        {"role": "system", "content": SPRINT_REVIEW_SYSTEM_PROMPT},
                        {"role": "user", "content": user_prompt},
                    ],
                    temperature=0.3,
                    max_completion_tokens=8000,
                )
                text, _, _ = extract_message_text(response.choices[0])

            # Parse LLM response: extract "#ID: Description" lines
            descriptions: dict[int, str] = {}
            for line in text.strip().splitlines():
                line = line.strip()
                if not line:
                    continue
                # Match patterns like "#3575: Description" or "3575: Description"
                match = re.match(r"#?(\d+):\s*(.+)", line)
                if match:
                    wi_id = int(match.group(1))
                    desc = match.group(2).strip()
                    if wi_id in work_items:
                        descriptions[wi_id] = desc

            # Log any missing descriptions
            missing = set(work_items.keys()) - set(descriptions.keys())
            if missing:
                logger.warning(f"LLM did not generate descriptions for work items: {missing}")
                for wi_id in missing:
                    descriptions[wi_id] = "Описание задачи недоступно, требуется ручное заполнение."

            return descriptions

        except Exception as e:
            logger.error(f"Failed to generate descriptions via LLM: {e}", exc_info=True)
            # Return placeholder descriptions on LLM failure
            return {
                wi_id: "Описание задачи недоступно, требуется ручное заполнение."
                for wi_id in work_items
            }

    def _build_formatted_plan(self, wiki_content: str, descriptions: dict[int, str]) -> str:
        """
        Replace work item titles in the wiki content with enriched descriptions.

        Preserves the original document structure and grouping.
        """
        def replace_work_item_line(match: re.Match) -> str:
            indent = match.group(1)  # "* " or "  * "
            emoji = match.group(2)
            item_type = match.group(3)
            wi_id = int(match.group(4))
            original_title = match.group(5).strip()

            description = descriptions.get(wi_id)
            if description:
                return f"{indent}{emoji} **{item_type} {wi_id}**: {original_title}\n{indent}  → {description}"
            return match.group(0)  # Keep original if no description available

        formatted = WORK_ITEM_PATTERN.sub(replace_work_item_line, wiki_content)

        # Add header
        header = (
            f"# 📋 Sprint Review Plan\n\n"
            f"**Сгенерировано**: {datetime.now().strftime('%d.%m.%Y %H:%M')}\n"
            f"**Описания**: AI-generated на основе Release Notes\n\n"
            f"---\n\n"
        )

        return header + formatted


# Singleton instance
sprint_review_service = SprintReviewService()
