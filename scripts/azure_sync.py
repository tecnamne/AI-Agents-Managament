"""
Azure DevOps Integration для Archon

Функции:
- Получение Work Items из Azure DevOps
- Синхронизация задач между Archon и Azure
- Создание Work Items из Archon задач
"""

import os
import base64
import requests
from typing import Optional
from dotenv import load_dotenv

load_dotenv()

# Конфигурация
AZURE_ORG = os.getenv("AZURE_DEVOPS_ORG", "example-org")
AZURE_PAT = os.getenv("AZURE_DEVOPS_PAT", "")
AZURE_PROJECT = os.getenv("AZURE_DEVOPS_PROJECT", "ExamplePlatform")
ARCHON_API = "http://localhost:8181/api"

def get_azure_headers():
    """Возвращает headers для Azure DevOps API"""
    credentials = f":{AZURE_PAT}"
    encoded = base64.b64encode(credentials.encode()).decode()
    return {
        "Authorization": f"Basic {encoded}",
        "Content-Type": "application/json"
    }

def get_azure_projects():
    """Получает список проектов Azure DevOps"""
    url = f"https://dev.azure.com/{AZURE_ORG}/_apis/projects?api-version=7.0"
    resp = requests.get(url, headers=get_azure_headers())
    return resp.json().get("value", [])

def get_work_items(project: str = AZURE_PROJECT, top: int = 50, state: Optional[str] = None):
    """
    Получает Work Items из Azure DevOps
    
    Args:
        project: Название проекта
        top: Количество записей
        state: Фильтр по состоянию (New, Active, Resolved, Done и т.д.)
    """
    headers = get_azure_headers()
    
    # WIQL запрос
    query = f"SELECT [System.Id], [System.Title], [System.State] FROM workitems WHERE [System.TeamProject] = '{project}'"
    if state:
        query += f" AND [System.State] = '{state}'"
    query += " ORDER BY [System.Id] DESC"
    
    wiql_url = f"https://dev.azure.com/{AZURE_ORG}/{project}/_apis/wit/wiql?api-version=7.0"
    resp = requests.post(wiql_url, headers=headers, json={"query": query})
    
    if resp.status_code != 200:
        print(f"Ошибка WIQL: {resp.text}")
        return []
    
    work_items = resp.json().get("workItems", [])[:top]
    if not work_items:
        return []
    
    # Получаем детали
    ids = ",".join(str(wi["id"]) for wi in work_items)
    details_url = f"https://dev.azure.com/{AZURE_ORG}/_apis/wit/workitems?ids={ids}&api-version=7.0"
    resp = requests.get(details_url, headers=headers)
    
    items = []
    for item in resp.json().get("value", []):
        fields = item.get("fields", {})
        items.append({
            "id": item["id"],
            "title": fields.get("System.Title", ""),
            "state": fields.get("System.State", ""),
            "type": fields.get("System.WorkItemType", ""),
            "description": fields.get("System.Description", ""),
            "assigned_to": fields.get("System.AssignedTo", {}).get("displayName", ""),
            "url": item.get("url", "")
        })
    
    return items

def create_work_item(title: str, description: str = "", work_item_type: str = "Issue", project: str = AZURE_PROJECT):
    """
    Создаёт Work Item в Azure DevOps
    
    Args:
        title: Название задачи
        description: Описание
        work_item_type: Тип (Issue, Task, Bug, User Story и т.д.) - по умолчанию Issue для Kanban
        project: Проект
    """
    headers = get_azure_headers()
    headers["Content-Type"] = "application/json-patch+json"
    
    # URL encode project name for spaces
    project_encoded = project.replace(" ", "%20")
    url = f"https://dev.azure.com/{AZURE_ORG}/{project_encoded}/_apis/wit/workitems/${work_item_type}?api-version=7.0"
    
    body = [
        {"op": "add", "path": "/fields/System.Title", "value": title}
    ]
    if description:
        body.append({"op": "add", "path": "/fields/System.Description", "value": description})
    
    resp = requests.post(url, headers=headers, json=body)
    
    if resp.status_code in [200, 201]:
        item = resp.json()
        print(f"✓ Создан Work Item #{item['id']}: {title}")
        return item
    else:
        print(f"✗ Ошибка: {resp.text}")
        return None

def update_work_item_state(work_item_id: int, state: str, project: str = AZURE_PROJECT):
    """
    Обновляет состояние Work Item
    
    Args:
        work_item_id: ID задачи
        state: Новое состояние (New, Active, Done и т.д.)
    """
    headers = get_azure_headers()
    headers["Content-Type"] = "application/json-patch+json"
    
    url = f"https://dev.azure.com/{AZURE_ORG}/{project}/_apis/wit/workitems/{work_item_id}?api-version=7.0"
    
    body = [
        {"op": "add", "path": "/fields/System.State", "value": state}
    ]
    
    resp = requests.patch(url, headers=headers, json=body)
    
    if resp.status_code == 200:
        print(f"✓ Work Item #{work_item_id} -> {state}")
        return True
    else:
        print(f"✗ Ошибка: {resp.text}")
        return False

def sync_to_archon(work_items: list, archon_project_id: str):
    """
    Синхронизирует Work Items из Azure в задачи Archon
    
    Args:
        work_items: Список Work Items
        archon_project_id: ID проекта в Archon
    """
    # Маппинг состояний Azure -> Archon Extended Workflow
    # Azure columns: New, Frontend dev, Backend dev, Frontend tests, Backend Tests, Frontend Review, Backend Review, AI Analysis, Done
    state_map = {
        "New": "new",
        "Frontend dev": "frontend_dev",
        "Backend dev": "backend_dev",
        "Frontend tests": "frontend_tests",
        "Backend Tests": "backend_tests",
        "Frontend Review": "code_review",
        "Backend Review": "code_review",
        "AI Analysis": "ai_analysis",
        "Done": "done",
        # Fallback для старых статусов
        "Active": "backend_dev",
        "Resolved": "code_review",
        "Closed": "done"
    }
    
    # Маппинг типа задачи из Azure
    type_map = {
        "Frontend dev": "frontend",
        "Frontend tests": "frontend",
        "Frontend Review": "frontend",
        "Backend dev": "backend",
        "Backend Tests": "backend",
        "Backend Review": "backend",
    }
    
    created = 0
    for wi in work_items:
        task_type = type_map.get(wi["state"], "backend")
        task = {
            "project_id": archon_project_id,
            "title": f"[Azure #{wi['id']}] {wi['title']}",
            "description": wi.get("description", ""),
            "status": state_map.get(wi["state"], "new"),
            "task_type": task_type,
            "assignee": "Archon",
            "azure_work_item_id": wi["id"]
        }
        
        resp = requests.post(f"{ARCHON_API}/tasks", json=task)
        if resp.status_code == 200:
            created += 1
    
    print(f"✓ Синхронизировано {created} задач в Archon")
    return created


def sync_archon_to_azure(archon_project_id: str, project: str = AZURE_PROJECT):
    """
    Синхронизирует задачи из Archon в Azure DevOps
    
    Args:
        archon_project_id: ID проекта в Archon
        project: Проект в Azure DevOps
    """
    # Маппинг Archon статусов -> Azure Board columns
    archon_to_azure_state = {
        "new": "New",
        "backend_dev": "Backend dev",
        "frontend_dev": "Frontend dev",
        "backend_tests": "Backend Tests",
        "frontend_tests": "Frontend tests",
        "code_review": "Code Review",
        "ai_analysis": "AI Analysis",
        "done": "Done"
    }
    
    # Получаем задачи из Archon
    resp = requests.get(f"{ARCHON_API}/projects/{archon_project_id}/tasks")
    if resp.status_code != 200:
        print(f"✗ Ошибка получения задач из Archon: {resp.text}")
        return 0
    
    data = resp.json()
    # API может вернуть список напрямую или объект с полем tasks
    tasks = data if isinstance(data, list) else data.get("tasks", [])
    created = 0
    updated = 0
    
    for task in tasks:
        azure_id = task.get("azure_work_item_id")
        title = task["title"]
        description = task.get("description", "")
        archon_status = task.get("status", "new")
        azure_state = archon_to_azure_state.get(archon_status, "New")
        
        # Пропускаем задачи которые уже импортированы из Azure
        if title.startswith("[Azure #"):
            continue
        
        if azure_id:
            # Обновляем существующий Work Item
            success = update_work_item_state(azure_id, azure_state, project)
            if success:
                updated += 1
        else:
            # Создаём новый Work Item
            wi = create_work_item(
                title=f"[Archon] {title}",
                description=description,
                work_item_type="Issue",
                project=project
            )
            if wi:
                # Обновляем статус если не New
                if azure_state != "New":
                    update_work_item_state(wi["id"], azure_state, project)
                
                # Сохраняем azure_work_item_id в Archon (нужен API endpoint)
                # TODO: Добавить endpoint для обновления azure_work_item_id
                created += 1
    
    print(f"✓ Создано {created}, обновлено {updated} задач в Azure")
    return created + updated


# CLI интерфейс
if __name__ == "__main__":
    import sys
    
    if len(sys.argv) < 2:
        print("""
Azure DevOps Integration

Использование:
  python azure_sync.py projects              - Список проектов Azure
  python azure_sync.py items [count]         - Последние Work Items
  python azure_sync.py items-new [count]     - Новые Work Items
  python azure_sync.py create "Title"        - Создать Issue в Azure
  python azure_sync.py pull <archon_project_id>  - Azure → Archon (импорт)
  python azure_sync.py push <archon_project_id>  - Archon → Azure (экспорт)
        """)
        sys.exit(0)
    
    cmd = sys.argv[1]
    
    if cmd == "projects":
        projects = get_azure_projects()
        print(f"\n📁 Проекты Azure DevOps ({AZURE_ORG}):\n")
        for p in projects:
            print(f"  • {p['name']} ({p['id']})")
    
    elif cmd == "items":
        count = int(sys.argv[2]) if len(sys.argv) > 2 else 10
        items = get_work_items(top=count)
        print(f"\n📋 Последние {count} Work Items:\n")
        for item in items:
            print(f"  #{item['id']} [{item['state']}] {item['title'][:60]}")
    
    elif cmd == "items-new":
        count = int(sys.argv[2]) if len(sys.argv) > 2 else 10
        items = get_work_items(top=count, state="New")
        print(f"\n📋 Новые Work Items:\n")
        for item in items:
            print(f"  #{item['id']} {item['title'][:60]}")
    
    elif cmd == "create":
        if len(sys.argv) < 3:
            print("Укажите название: python azure_sync.py create \"Title\"")
            sys.exit(1)
        title = sys.argv[2]
        create_work_item(title)
    
    elif cmd == "sync":
        if len(sys.argv) < 3:
            print("Укажите ID проекта Archon: python azure_sync.py pull <project_id>")
            sys.exit(1)
        archon_project_id = sys.argv[2]
        items = get_work_items(top=20, state="New")
        sync_to_archon(items, archon_project_id)
    
    elif cmd == "push":
        if len(sys.argv) < 3:
            print("Укажите ID проекта Archon: python azure_sync.py push <project_id>")
            sys.exit(1)
        archon_project_id = sys.argv[2]
        sync_archon_to_azure(archon_project_id)
    
    # Legacy alias
    elif cmd == "sync":
        if len(sys.argv) < 3:
            print("Укажите ID проекта Archon: python azure_sync.py sync <project_id>")
            sys.exit(1)
        archon_project_id = sys.argv[2]
        items = get_work_items(top=20, state="New")
        sync_to_archon(items, archon_project_id)
    
    else:
        print(f"Неизвестная команда: {cmd}")
