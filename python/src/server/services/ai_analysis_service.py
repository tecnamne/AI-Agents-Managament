"""
AI Analysis Service

Two-stage analysis pipeline:
1. Summary Agent — reviews tasks from AI Analysis column, generates summary, creates Checked task
2. Incident Analysis Agent — analyzes GitLab code changes + project structure, predicts production incidents
"""

import logging
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from ..config.logfire_config import get_logger
from .credential_service import credential_service
from .llm_provider_service import extract_message_text, get_llm_client
from .projects.task_service import TaskService

logger = get_logger(__name__)

MAX_CONTEXT_CHARS = 1_200_000

# Critical file path patterns — files matching these are fetched in full for deep analysis
CRITICAL_PATH_PATTERNS = [
    "commission", "trigger", "leverage", "spread", "swap", "rollover",
    "dividend", "bonus", "exposure", "profit", "calculation", "validator",
    "worker", "storage", "scheduler", "job", "migration",
    "semaphore", "rate", "quote", "hedge", "bridge",
    "account", "order", "position", "balance",
]

# System prompt for the Incident Analysis Agent (Stage 2)
INCIDENT_ANALYSIS_PROMPT = """# Инструкция для AI Incident Analyst

Ты — AI-аналитик инцидентов ExamplePlatform. Твоя задача — на основании кода из GitLab и Summary задач спринта **выявить потенциальные продакшн-инциденты**, которые могут произойти после деплоя.

Ты НЕ проводишь код-ревью. Ты думаешь как инженер по надёжности (SRE): "Что может пойти не так на проде?"

## Контекст: ExamplePlatform

ExamplePlatform — система управления рисками для брокеров. **Финансовая критичность максимальная**: ошибки приводят к реальным денежным потерям клиентов и брокера.

### Архитектура
- Master-Node распределённая архитектура (.NET/C#, PostgreSQL)
- Request → Master.RequestsDispatcher → fan-out к нодам → обработка → Reducers → ответ
- Quartz.NET для фоновых задач (расчёт комиссий, свопов, rollover)
- SignalR для real-time push (котировки, алерты, статусы)
- Frontend: Angular 19 / Nx monorepo (Custom Redux + Immutable.js)

### База реальных инцидентов (используй как паттерны при анализе)

**Двойная задача:**
1. **Ищи повторения** — сопоставляй каждый MR и каждый затронутый файл с паттернами ниже. Если видишь похожую структуру кода, похожий подход или затронутый модуль — это потенциальный рецидив.
2. **Ищи НОВЫЕ инциденты** — паттерны ниже не исчерпывают всех возможных проблем. Анализируй код на наличие совершенно новых классов ошибок, которых раньше не было.

#### INCIDENT-HIST-01: Множественное списание Admin Fee (530+ клиентов)
- **Модули**: `TriggerAdminFees`, `IssuesStorage`, `IssueBase.GetKey()`
- **Что произошло**: Триггер Admin Fee начислил множественные комиссии на одну позицию. Затронуто 530+ swap-free аккаунтов. Списания, которые ранее происходили 1 раз в день, стали происходить многократно.
- **Корневая причина**: `IssuesStorage` использует 32-разрядный хеш (`IssueBase.GetKey()`) с недостаточной энтропией. При 3+ млн issues коллизии достигают 14.9%. При коллизии `GetIssueByPattern<T>()` находит issue **другого типа** и падает с `InvalidCastException`, что приводит к созданию нового issue вместо обнаружения существующего.
- **Подтверждение из логов**: `System.InvalidCastException: Unable to cast object of type 'AccountWithLargeVolumeIssue' to type 'AccrualAdminFeeIssue'` — повторялось каждые 30 секунд на одном ордере.
- **Файлы**: `IssuesStorage.cs` (line 30), `TriggerAdminFees.cs` (lines 216, 243), `IssueBase.GetKey()`
- **Паттерн для поиска**: Любые изменения в `IssuesStorage`, хеш-функциях issues, `GetKey()`, `GetIssueByPattern`, типизации issues. Любой код с 32-bit hash для уникальных ключей при большом количестве записей.
- **Финансовый ущерб**: Критический — реальные денежные списания с клиентов, массовые разбирательства с брокером.

#### INCIDENT-HIST-02: Деградация производительности из-за раскрытия wildcard-групп
- **Модули**: `Master.RequestsDispatcher`, `SessionSummary widget`, контракты запросов
- **Что произошло**: В настройках виджета Session Summary указан паттерн `real\\*`, который раскрывается в несколько тысяч конкретных групп. Весь этот список передаётся в каждом запросе на бэкенд и дальше на ноды. Это вызывает критическое замедление у брокеров.
- **Корневая причина**: Просчёт в архитектуре — wildcard должен был раскрываться на ноде, а не на клиенте/мастере. Запросы с тысячами `AccountsGroups` создают огромную нагрузку на fan-out.
- **Паттерн для поиска**: Любые изменения в Request-контрактах с массивами/списками (AccountsGroups, Symbols, SymbolsGroups). Wildcard/фильтрация, которая раскрывается на клиенте. Большие payload в SignalR/HTTP запросах. N*M fan-out при передаче подписок на ноды.
- **Финансовый ущерб**: Косвенный — деградация работы дилеров, невозможность оперативного контроля.

#### INCIDENT-HIST-03: Регрессия Swap Free Trigger после релиза
- **Модули**: `TriggerSwapFree`, `TriggerAdminFees`, логика применения стратегий триггеров
- **Что произошло**: После добавления "новой стратегии работы триггера" (которая по дизайну не должна была затрагивать старую логику), у брокеров сломался существующий рабочий Swap Free функционал. Брокеры потеряли деньги. Функционал работал годами до этого изменения.
- **Корневая причина**: Изменения в общей логике триггеров (базовые классы, общие методы) затронули существующую стратегию, хотя по плану изменения были "новой стратегией". Недостаточная изоляция стратегий.
- **Паттерн для поиска**: Любые изменения в базовых классах триггеров (`BaseNodeTrigger`, `BaseTrigger`, общие workers). Добавление новых стратегий/режимов в триггеры. Изменение `ValidateSettings`, `Initialize`, `Start`, `Stop` в триггерах. Код, который "не должен затрагивать старое", но находится в общих путях выполнения.
- **Финансовый ущерб**: Критический — прямые финансовые потери брокеров, репутационный ущерб.

#### INCIDENT-HIST-04: Дублирование инструментов в HeatMap (Net Volumes)
- **Модули**: `DealingDesk/NetSummary`, HeatMap компонент, агрегация Buy/Sell volumes
- **Что произошло**: Вместо отображения Net Volume (Buy − Sell) как единого блока, инструменты с разнонаправленными сделками отображаются двумя отдельными блоками (Buy и Sell отдельно).
- **Корневая причина**: Фронтенд агрегирует данные не по символу, а по символу+стороне, создавая дубликаты в визуализации.
- **Паттерн для поиска**: Изменения в компонентах агрегации позиций/ордеров (groupBy по символу/стороне). Виджеты dealing desk, exposure, heatmap. Любая логика, которая должна показывать net/gross но путает группировку.
- **Финансовый ущерб**: Косвенный — дезинформация дилеров, непрофессиональный вид.

#### INCIDENT-HIST-05: Current Session перестаёт обновляться (WebSocket/SignalR)
- **Модули**: `Master.SignalR`, `MasterCommunicator`, `SubscriptionManager`, `RequestTradeSessionSummarySymbolGroups`
- **Что произошло**: У части пользователей (2 из 4 у одного брокера) страница Current Session не получает обновлений по WebSocket после подписки. Dealing Streams при этом работает. Фронтенд и бэкенд одни и те же, проблема не воспроизводится локально.
- **Корневая причина**: Ошибка многопоточности в диспетчере подписок Master — при добавлении нового клиента в очередь listeners или при рассылке данных. Race condition, которая проявляется только в определённом окружении (deployed vs local).
- **Паттерн для поиска**: Любые изменения в `SubscriptionManager`, `MasterCommunicator`, `HubEvents`, `HubRequests`, логике рассылки подписок. Код с concurrent collections (listeners, subscribers), `ConcurrentDictionary`/`ConcurrentBag` в SignalR-контексте. Добавление/удаление подписчиков при параллельной рассылке.
- **Финансовый ущерб**: Средний — дилеры не видят актуальных данных, задержка реакции на рисковые события.

### Финансово-критичные зоны (максимальное внимание)
- **Комиссии** (агентские, торговые, IB): расчёт, начисление, откат
- **Свопы / Rollover**: ночной расчёт, ставки, валюта
- **Leverage / Margin**: изменение плеча, принудительное закрытие
- **Spread**: динамический, фиксированный, маркап
- **Exposure / P&L**: пересчёт прибыли/убытка, агрегация по группам
- **Котировки**: источники, маршрутизация, fallback при обрыве
- **Triggers / Semaphores**: автоматические действия по условиям (алерты, Stop Out, Margin Call)
- **Account Balance**: пополнение, списание, бонусы, transfer
- **Orders**: открытие, закрытие, модификация, partial close
- **Bridge / Hedge**: A-Book вывод, hedge-ноды, liquidity providers

## Методология анализа

**ВАЖНО**: Анализируй не только диффы из MR, но и **полный код затронутых файлов** и **структуру проекта**. MR показывает что изменилось, но инцидент может возникнуть из-за взаимодействия нового кода с существующим. Используй полный контент критичных файлов и дерево репозитория для понимания контекста.

### Шаг 1: Карта изменений
Для каждого MR/файла определи:
- Какой финансовый процесс затрагивается?
- Есть ли побочные эффекты на другие процессы?
- Изменяется ли поведение Worker/Job/Scheduler?
- **Как новый код взаимодействует с существующим кодом** в том же модуле/сервисе?
- **Есть ли в существующем коде** (не в MR) уязвимости, которые новые изменения могут активировать?

### Шаг 2: Моделирование инцидентов
Для каждого потенциального инцидента представь конкретный сценарий:
- Что произойдёт шаг за шагом на проде
- Какие данные будут повреждены
- Сколько клиентов/аккаунтов будет затронуто
- Можно ли откатить (reversible/irreversible)

### Шаг 3: Проверка идемпотентности и concurrency
Для каждого Worker/Job/Trigger проверь:
- Что произойдёт при повторном запуске?
- Что произойдёт при параллельном выполнении на 2+ нодах?
- Есть ли блокировки/семафоры для защиты?
- Есть ли проверка "уже обработано" (идемпотентность)?

### Шаг 4: Каскадный анализ
Проследи цепочку: изменение в модуле A → как это повлияет на B, C, D:
- Изменение в Bp.Entities → влияние на Storages → Workers → Reducers
- Изменение в Request/Response контракте → все потребители
- Изменение в Store/Reducer (frontend) → все подписчики

### Шаг 5: Анализ граничных условий
- Null/пустые значения в финансовых полях
- Division by zero (особенно в расчёте плеча, маржи, P&L)
- Overflow/underflow в decimal операциях
- Timezone-зависимый код (rollover, свопы)
- Гонки при одновременном обновлении баланса

## ЖЁСТКИЕ ПРАВИЛА ВЕРИФИКАЦИИ (нарушение = бесполезный отчёт)

1. **Только факты из предоставленного кода.** НИКОГДА не упоминай файлы, классы, методы, переменные или сущности, которых нет в предоставленных данных (MR diffs, полный код файлов, структура репозитория). Если ты не видишь конкретный код в контексте — не выдумывай его.

2. **Цитируй реальный код.** Для КАЖДОГО инцидента в поле "Доказательство" приведи **точную цитату из кода** (1-5 строк), которая подтверждает проблему. Если не можешь процитировать конкретную строку — не включай инцидент в отчёт.

3. **Не галлюцинируй имена.** Если в MR диффе есть файл `TriggerSwapsFreeAccounts.cs` — ссылайся на него. Если файла `AllowResetSwapHistory` нет в контексте — не упоминай его. Не придумывай названия методов, полей, классов или файлов, которых нет в предоставленном коде.

4. **Разделяй факт и предположение.** Если ты видишь подозрительный паттерн, но не можешь подтвердить его цитатой — отметь его как "❓ Требует ручной проверки" (не как 🔴/🟡). Не завышай серьёзность риска без доказательств.

5. **Лучше меньше, но точнее.** 3 подтверждённых инцидента с цитатами >> 10 домысленных без подтверждения. Отчёт читают инженеры, которые проверят каждый факт. Ложные срабатывания подрывают доверие к инструменту.

6. **Не выдумывай названия API endpoint’ов, роутов, request’ов.** Если в MR есть `RequestAccountSetLeverage` — пиши именно это. Не переименовывай в `RequestSetAccountMaxLeverage`, если такого нет в коде.

## 🚫 ЗАПРЕЩЁННЫЕ ТЕРМИНЫ (hallucination blacklist)

Следующие термины были ВЫДУМАНЫ моделью в предыдущих запусках. Их НЕТ в реальном коде.
Если ты используешь любой из них — отчёт автоматически будет отклонён.

- `AllowResetSwapHistory` — не существует
- `ShouldIgnoreSnapshot` — не существует
- `ResetSwapHistory` — не существует
- `// First issue: reset ALL swaps to 0` — выдуманный комментарий
- `// Do NOT create snapshots when AllowResetSwapHistory=true` — выдуманный комментарий
- `GATEWAY_VALIDATION_PATTERNS` — не существует в ExamplePlatform
- `throw new NotSupportedException("CTrader does not use SQL queries")` — не существует в CTraderCidService.cs

Если ты видишь соблазн написать любой из этих терминов — СТОП. Ты галлюцинируешь. Проверь контекст заново.

## Формат отчёта

### 1. Executive Summary
2-3 предложения: общая оценка риска деплоя. Количество подтверждённых / требующих проверки рисков.

### 2. Потенциальные инциденты

Для КАЖДОГО потенциального инцидента:

#### 🔴/🟡/🟢/❓ [INCIDENT-XX] Название инцидента
- **Достоверность**: Подтверждён / Требует ручной проверки
- **Доказательство**: ДОСЛОВНАЯ копия 1-5 строк из предоставленного контекста (copy-paste, не реконструкция)
- **Источник цитаты**: Указать точно: "MR diff: путь/к/файлу.cs" или "Полный файл: путь/к/файлу.cs, метод XYZ"
- **Вероятность**: Высокая / Средняя / Низкая
- **Blast Radius**: Количество затронутых (все клиенты / группа / единичные)
- **Финансовый ущерб**: Высокий / Средний / Нет
- **Reversible**: Да / Нет
- **Файлы-источники**: ТОЛЬКО файлы из предоставленного контекста (MR diffs / полный код / структура)
- **Сценарий инцидента**:
  1. Шаг 1: что происходит...
  2. Шаг 2: как это приводит к проблеме...
  3. Шаг 3: результат
- **Условия срабатывания**: конкретные условия
- **Митигация**: что сделать

### 3. Карта рисков по модулям

| Модуль | Инциденты | Макс. серьёзность | Финансовый риск |
|--------|-----------|--------------------|-----------------| 

### 4. Проверка идемпотентности

Для каждого изменённого Worker/Job/Trigger/Scheduler:
- ✅ Идемпотентен / ❌ НЕ идемпотентен — описание проблемы
- ✅ Concurrency-safe / ❌ Race condition — описание проблемы

### 5. Рекомендации перед деплоем

Пронумерованный список в порядке критичности:
- Что проверить вручную
- Какие тесты прогнать
- Нужен ли canary/staged rollout
- Нужен ли мониторинг конкретных метрик после деплоя

### 6. Вердикт

- ✅ **SAFE TO DEPLOY** — критичных рисков нет
- ⚠️ **DEPLOY WITH CAUTION** — есть риски, но manageable с мониторингом
- 🚫 **DO NOT DEPLOY** — есть критичные инциденты, которые ТОЧНО произойдут

## 📌 Правило переноса подтверждённых инцидентов

Если в пользовательском промпте есть раздел "📌 РАНЕЕ ПОДТВЕРЖДЁННЫЕ ИНЦИДЕНТЫ" — ты ОБЯЗАН включить каждый из них в свой отчёт.
Эти инциденты были найдены и верифицированы в предыдущих запусках анализа.
- Перенеси их текст как есть (можешь слегка отформатировать, но НЕ удаляй и НЕ переписывай).
- Присвой им следующие по порядку INCIDENT-XX номера.  
- Дополнительно ищи НОВЫЕ инциденты в текущих данных.
- Итого отчёт = подтверждённые ранее + новые находки.
"""


class AIAnalysisService:
    """Service for AI-powered task analysis and code review."""

    def __init__(self):
        self.task_service = TaskService()

    async def run_summary_agent(self, project_id: str) -> dict[str, Any]:
        """
        Stage 1: Summary Agent
        
        Reads all tasks from AI Analysis column, generates a consolidated summary,
        creates a new task in Checked (done) column with summary + system prompt.
        
        Returns dict with success status, summary text, and created task info.
        """
        logger.info(f"Starting Summary Agent for project {project_id}")

        # 1. Fetch all tasks in ai_analysis status for this project
        success, result = self.task_service.list_tasks(
            project_id=project_id,
            status="ai_analysis",
            include_closed=True,
        )

        if not success or not result.get("tasks"):
            return {
                "success": False,
                "error": result.get("error", "No tasks found in AI Analysis column"),
                "tasks_analyzed": 0,
            }

        tasks = result["tasks"]
        logger.info(f"Found {len(tasks)} tasks in AI Analysis for project {project_id}")

        # 2. Build context from tasks for LLM
        tasks_context = self._build_tasks_context(tasks)

        # 3. Call LLM to generate summary
        summary = await self._generate_summary(tasks_context, len(tasks))

        if not summary:
            return {
                "success": False,
                "error": "Failed to generate summary from LLM",
                "tasks_analyzed": len(tasks),
            }

        # 4. Build full description with summary + system prompt for next stage
        full_description = self._build_checked_task_description(summary, len(tasks))

        # 5. Create task in Checked (done) column
        task_title = f"[AI Summary] Sprint Review — {len(tasks)} tasks analyzed ({datetime.now().strftime('%d.%m.%Y %H:%M')})"

        success, result = await self.task_service.create_task(
            project_id=project_id,
            title=task_title,
            description=full_description,
            assignee="AI Agent",
            priority="high",
            task_type="fullstack",
            force_status="done",
        )

        if not success:
            return {
                "success": False,
                "error": f"Failed to create summary task: {result.get('error', 'Unknown error')}",
                "tasks_analyzed": len(tasks),
            }

        logger.info(f"Summary Agent completed: {len(tasks)} analyzed, summary task created")

        return {
            "success": True,
            "tasks_analyzed": len(tasks),
            "summary_task_id": result.get("task", {}).get("id"),
            "summary_preview": summary[:500] + "..." if len(summary) > 500 else summary,
        }

    async def run_incident_analysis_agent(self, project_id: str, task_id: str, gitlab_config: dict[str, Any]) -> dict[str, Any]:
        """
        Stage 2: Incident Analysis Agent
        
        Takes a summary task from Checked column, connects to GitLab,
        fetches code changes + full content of critical files + project structure,
        predicts potential production incidents.
        
        Args:
            project_id: Project UUID
            task_id: Summary task ID from Checked column
            gitlab_config: Dict with gitlab_url, gitlab_token, gitlab_project_ids (list)
            
        Returns dict with success status and analysis report.
        """
        logger.info(f"Starting Incident Analysis Agent for task {task_id} in project {project_id}")

        # 1. Get the summary task
        task_response = self.task_service.supabase_client.table("archon_tasks").select("*").eq("id", task_id).single().execute()
        
        if not task_response.data:
            return {"success": False, "error": "Summary task not found"}

        task = task_response.data
        description = task.get("description", "")

        # 2. Extract summary section from description
        summary_text = self._extract_summary_from_description(description)
        if not summary_text:
            return {"success": False, "error": "No summary found in task description"}

        # 3. Connect to GitLab and fetch data from ALL repos
        gitlab_url = gitlab_config.get("gitlab_url", "")
        gitlab_token = gitlab_config.get("gitlab_token", "")
        gitlab_project_ids = gitlab_config.get("gitlab_project_ids", [])

        if not all([gitlab_url, gitlab_token]) or not gitlab_project_ids:
            return {"success": False, "error": "Missing GitLab configuration (gitlab_url, gitlab_token, gitlab_project_ids)"}

        # Fetch MR diffs, full file content, and project trees from each repository
        all_mr_changes = []
        all_critical_files = []
        all_project_trees = []
        all_local_code_context = []
        all_changed_files_set: set[str] = set()

        for proj in gitlab_project_ids:
            proj_id = proj.get("id", "")
            proj_label = proj.get("label", f"Project {proj_id}")
            logger.info(f"Fetching GitLab data for {proj_label} (ID: {proj_id})")

            # Fetch MR diffs + list of changed files
            change_data = await self._fetch_gitlab_changes(gitlab_url, gitlab_token, proj_id)
            if change_data:
                mr_text = change_data.get("mr_summary", "")
                changed_files = change_data.get("changed_files", [])
                all_changed_files_set.update(changed_files)
                if mr_text:
                    all_mr_changes.append(f"# 📁 {proj_label} (GitLab Project ID: {proj_id})\n\n{mr_text}")

                # Identify and fetch full content of critical files
                critical_files = self._identify_critical_files(changed_files)
                if critical_files:
                    logger.info(f"Fetching full content of {len(critical_files)} critical files from {proj_label}")
                    full_content = await self._fetch_full_file_content(gitlab_url, gitlab_token, proj_id, critical_files)
                    if full_content:
                        all_critical_files.append(f"# 📁 {proj_label} — Critical Files (Full Content)\n\n{full_content}")

                # Also fetch local repository content for the same critical files (if configured)
                local_repo_path = (proj or {}).get("local_path", "")
                if local_repo_path:
                    local_context = self._fetch_local_file_content(local_repo_path, critical_files)
                    if local_context:
                        all_local_code_context.append(
                            f"# 📁 {proj_label} — Local Repository Files (Full Content)\n\n{local_context}"
                        )
            else:
                logger.warning(f"No changes found for {proj_label} (ID: {proj_id})")

            # Fetch project tree for architecture understanding
            tree = await self._fetch_project_tree(gitlab_url, gitlab_token, proj_id)
            if tree:
                all_project_trees.append(f"# 📁 {proj_label} — Repository Structure\n\n{tree}")

            local_repo_path = (proj or {}).get("local_path", "")
            if local_repo_path:
                local_tree = self._fetch_local_project_tree(local_repo_path)
                if local_tree:
                    all_project_trees.append(f"# 📁 {proj_label} — Local Repository Structure\n\n{local_tree}")

        # Optional global local repositories scan (when mapping by project is not provided)
        for local_repo_path in gitlab_config.get("local_repo_paths", []):
            local_tree = self._fetch_local_project_tree(local_repo_path)
            if local_tree:
                all_project_trees.append(f"# 📁 Local Repository — {local_repo_path}\n\n{local_tree}")

            local_context = self._fetch_local_file_content(local_repo_path, list(all_changed_files_set))
            if local_context:
                all_local_code_context.append(f"# 📁 Local Repository — {local_repo_path} (Changed Files)\n\n{local_context}")

        if not all_mr_changes:
            return {"success": False, "error": "Failed to fetch code changes from any GitLab repository"}

        combined_mr_changes = "\n\n" + "=" * 80 + "\n\n".join(all_mr_changes)
        combined_critical_files = "\n\n".join(all_critical_files) if all_critical_files else ""
        combined_local_code = "\n\n".join(all_local_code_context) if all_local_code_context else ""
        combined_trees = "\n\n".join(all_project_trees) if all_project_trees else ""

        # 3.5 Fetch previously confirmed incidents to carry forward
        previous_confirmed = self._fetch_previous_confirmed_incidents(project_id)
        if previous_confirmed:
            logger.info(f"Found {len(previous_confirmed)} previously confirmed incidents to carry forward")

        # 4. Generate incident analysis using LLM
        analysis_report = await self._generate_incident_analysis(
            summary=summary_text,
            mr_changes=combined_mr_changes,
            critical_files=combined_critical_files,
            local_code=combined_local_code,
            project_trees=combined_trees,
            previous_confirmed_incidents=previous_confirmed,
        )

        if not analysis_report:
            return {"success": False, "error": "Failed to generate incident analysis"}

        # 4.1 Deterministic post-validation: verify that report evidence and file references
        # can be traced to fetched GitLab/local contexts.
        report_context = self._build_report_validation_context(
            mr_changes=combined_mr_changes,
            critical_files=combined_critical_files,
            local_code=combined_local_code,
            project_trees=combined_trees,
            changed_files=list(all_changed_files_set),
        )
        analysis_report, validation_summary = self._validate_incident_report(
            report=analysis_report,
            context=report_context,
        )

        # 5. Create a new Incident Analysis task in Checked (done) column
        analysis_title = f"[AI Incident Analysis] Sprint Review ({datetime.now().strftime('%d.%m.%Y %H:%M')})"

        success, result = await self.task_service.create_task(
            project_id=project_id,
            title=analysis_title,
            description=analysis_report,
            assignee="AI Agent",
            priority="high",
            task_type="fullstack",
            force_status="done",
        )

        if not success:
            return {
                "success": False,
                "error": f"Failed to create analysis task: {result.get('error', 'Unknown error')}",
            }

        logger.info(f"Incident Analysis Agent completed for task {task_id}")

        return {
            "success": True,
            "review_report_preview": analysis_report[:500] + "..." if len(analysis_report) > 500 else analysis_report,
            "review_task_id": result.get("task", {}).get("id"),
            "task_id": task_id,
            "validation": validation_summary,
        }

    def _build_tasks_context(self, tasks: list[dict[str, Any]]) -> str:
        """Build a formatted context string from tasks for the LLM."""
        parts = []
        for task in tasks:
            title = task.get("title", "Untitled")
            description = task.get("description", "No description")
            task_type = task.get("task_type", "unknown")
            priority = task.get("priority", "medium")
            assignee = task.get("assignee", "Unknown")

            # Clean HTML tags from description
            clean_desc = re.sub(r'<[^>]+>', ' ', description)
            clean_desc = re.sub(r'\s+', ' ', clean_desc).strip()

            # Truncate very long descriptions
            if len(clean_desc) > 2000:
                clean_desc = clean_desc[:2000] + "..."

            parts.append(
                f"### {title}\n"
                f"- **Тип**: {task_type}\n"
                f"- **Приоритет**: {priority}\n"
                f"- **Исполнитель**: {assignee}\n"
                f"- **Описание**: {clean_desc}\n"
            )
        return "\n".join(parts)

    async def _generate_summary(self, tasks_context: str, task_count: int) -> str | None:
        """Call LLM to generate a consolidated summary of all tasks."""
        system_prompt = f"""Ты — AI-аналитик ExamplePlatform, который формирует Summary по задачам спринта для последующего Code Review.

## Контекст проекта ExamplePlatform

### Backend (.NET/C#, LangVersion 11)
Архитектура Master-Node. 90+ проектов в solution. PostgreSQL + Dapper. Ninject DI. SignalR для real-time. Quartz.NET для фоновых задач.

**Слои и модули (используй эти имена при группировке):**

| Модуль | Путь / Namespace | Описание |
|--------|-------------------|----------|
| Bp.Entities | Bp.Domain/Entities/ | 50+ сущностей: Account, OrderRecord, Rate, Trigger, Issue, Job, Rule. Подпапки: Dealing/ (Exposure, Profit, Symbols, Statistic, Widgets, WinnersLosers), Bridge/, Hedge/, Rules/, Enums/ (57 enum), Dto/, Configs/ |
| Bp.Requests.Contracts | Bp.Domain/Requests.Contracts/ | 60+ Request/Response пар. Папки: Accounts/ (45 типов), Orders/, Triggers/, Issues/, Jobs/, Settings/, Bridge/, Dealing/, Hedging/, Semaphores/, Widgets/ |
| Bp.Infrastructure | Bp.Domain/Infrastructure/ | AsyncWorkerPool, ConcurrentCacheLifeTime, BaseQueue/BpQueue, ScheduledTasks, Dapper extensions |
| Bp.Common | Bp.Common/ | Extensions, Helpers, математика, логирование |
| Bp.Monitoring | Bp.Monitoring/ | Prometheus-метрики |
| Master.Api | Bp.Master/Api/Controllers/ | MasterApiController — HTTP точка входа |
| Master.RequestsDispatcher | Bp.Master/Core/RequestsDispatcher | Диспетчеризация запросов к нодам, fan-out/fan-in |
| Master.Reducers | Bp.Master/RequestsWorkers/ | Агрегация ответов от нод |
| Master.SignalR | Bp.Master/SignalR/ | MasterCommunicator, HubEvents, HubRequests (real-time подписки) |
| Master.Subscriptions | Bp.Master/Subscriptions/ | SubscriptionManager — управление подписками |
| Master.Jobs | Bp.Master/Jobs/ | MasterScheduler — Quartz.NET джобы |
| BaseNode | Bp.Nodes/BaseNode/ | Общая инфраструктура нод: 28+ Services/ (AccountsFilterService, DividendsService, IssuesService, SwapsService...), 36+ Storages/ (PositionsNewRatesStorage...), Workers/ (Dealing, Issues, PumpingEvents, Database, Semaphores, Triggers) |
| Node.MT4 | Bp.Nodes/Mt4Node/ | MT4 платформенный адаптер |
| Node.MT5 | Bp.Nodes/Mt5Node/ | MT5 платформенный адаптер |
| Node.Hedge | Bp.Nodes/HedgeNode/ | Hedge-нода + 7 liquidity sources (Mt4, Mt5, Titan, MatchPrime, FixProtocols, IsPrime, OneZero, Lmax) |
| Node.Libertex | Bp.Nodes/LibertexNode/ | Libertex платформенный адаптер |
| Node.CTrader | Bp.Nodes/CTraderNode/ | CTrader платформенный адаптер |
| Node.MatchTrade | Bp.Nodes/MatchTradeNode/ | MatchTrade платформенный адаптер |
| Node.DxTrade | Bp.Nodes/DxTradeNode/ | DxTrade платформенный адаптер |
| Node.SuperNode | Bp.Nodes/SuperNode/ | SuperNode платформенный адаптер |
| Bp.Communications | Bp.Communications/ | MT4/MT5 коннекторы, WebSocketDistributor, Kafka, Notifiers, PublicApi (JWT, rate limits) |
| Bp.Quotes | Bp.Quotes/ | Сервисы котировок (per-platform) |
| Bp.Reporting | Bp.Reporting/ | Quartz-джобы, SQL materializations, Metabase экспорт |
| DatabaseMigrations | DatabaseMigrations/ | Per-component PostgreSQL миграции (Dapper + Npgsql), 13 migration-проектов |

**Паттерн обработки запроса:** Request* → Master.RequestsDispatcher → fan-out к нодам → BaseNode/PlatformNode обработка → Response* → Master.Reducers → агрегированный ответ клиенту.

### Frontend (Angular 19 / Nx monorepo)

**Приложения и модули (используй эти имена при группировке):**

| Модуль | Путь | Описание |
|--------|------|----------|
| App.ExamplePlatform | apps/example-platform/ | Основное SPA: 29 страниц, 32+ папки компонентов, модальные окна (account, bonus, challenge, dashboard, issue, job, order, semaphores, symbols, triggers, user, widgets) |
| App.Elements | apps/elements/ | Angular Elements (web components) |
| App.Widgets | apps/widgets/ | Svelte виджеты (котировки) |
| App.Server | apps/server/ | Express.js бэкенд (MongoDB, Passport, Socket.IO) |
| Libs.Components | libs/components/ | 100+ shared UI: table, grid, grid-table, select, date-picker, modal, tooltip, tabs, pagination, badge, status, triggers, semaphores, spread, session-time, order-command-type |
| Libs.Core.Network | libs/core/network/ | HTTP + WebSocket клиенты |
| Libs.Core.Store | libs/core/store/ | Custom Redux 4.0 + Immutable.js 3.8 + Reselect (НЕ NgRx) |
| Libs.Core.Features | libs/core/features/ | Feature flags, ~200 Request JSON + ~180 Store JSON конфигов |
| Libs.Core.* | libs/core/(permissions,dialog,echarts,tradingview,validations,router,channels) | Вспомогательные core-библиотеки |
| Libs.Domain.Accounts | libs/domain/accounts-groups-categories/ | Домен аккаунтов, групп, категорий |
| Libs.Domain.Triggers | libs/domain/triggers/, triggers-settings/ | Домен триггеров |
| Libs.Domain.Orders | libs/domain/orders/ | Домен ордеров |
| Libs.Domain.Issues | libs/domain/issues/ | Домен issues |
| Libs.Domain.Semaphores | libs/domain/semaphores/, semaphores-settings/ | Домен семафоров |
| Libs.Domain.* | libs/domain/(jobs,bonuses,challenges,widgets,user,permissions,filters,enums,events) | Остальные поддомены |
| Libs.Dynamics | libs/dynamics/ | dynamic-forms, dynamic-settings, forms-compiler |

**Ключевые страницы:** /session, /dealing, /b-book, /hedge-accounts, /accounts, /risk-management, /operations, /open-positions, /symbols, /quotes-monitoring, /liquidity, /reporting-system, /admin, /bonuses, /challenges, /charts, /support-chat

## ЖЁСТКИЕ ПРАВИЛА (нарушение = бесполезный отчёт)

1. **Azure ID обязательны.** Используй ТОЛЬКО реальные Azure Work Item ID из заголовков задач (формат `[Azure #XXXX]`). НИКОГДА не используй внутреннюю нумерацию (#1, #2, #3). Ревьюер работает с Azure DevOps — внутренние номера бесполезны.

2. **Краткое описание рядом с каждым ID.** Формат: `#XXXX — краткое описание (5-10 слов)`. НЕ просто список номеров.

3. **Точное количество задач.** В спринте ровно {task_count} задач. В отчёте должно быть ровно {task_count} уникальных Azure ID. НЕ придумывай задачи. НЕ пропускай задачи. Сверь количество.

4. **Каждая задача — ровно в одной группе.** НЕ дублируй одну задачу в нескольких группах. Если задача затрагивает и backend и frontend — помести в ту группу, где ОСНОВНОЕ изменение, и укажи перекрёстную зависимость в поле "Межзависимости".

5. **Группируй по КОНКРЕТНЫМ модулям**. Используй имена из таблиц выше (BaseNode, Master.Reducers, Libs.Domain.Triggers, Node.MT5 и т.д.), а НЕ абстрактные "Backend" или "Frontend". Допустимо объединять мелкие связанные модули (например "Node.MT4 + Node.MT5").

6. **Привязка к коду.** В поле "Затронутые зоны кода" указывай конкретные пути/namespace из таблиц выше.

## Формат отчёта

### 1. Обзор спринта
2-3 предложения: сколько задач, ключевые направления работы, общая оценка рискованности.

### 2. Группировка по модулям

Для КАЖДОЙ группы (8-15 групп оптимально):

#### [Имя модуля] — [Краткое описание направления]
- **Риск**: 🔴 Высокий / 🟡 Средний / 🟢 Низкий
- **Задачи**:
  - #XXXX — краткое описание что сделано
  - #YYYY — краткое описание что сделано
  - ...
- **Суть изменений**: 2-3 предложения о том что конкретно изменилось в этом модуле
- **Затронутые зоны кода**: конкретные пути (Bp.Entities/Dealing/, BaseNode/Workers/Triggers/, libs/domain/orders/ и т.д.)
- **Что проверить при Code Review**: конкретные сервисы, контракты, storages, компоненты, store slices
- **Межзависимости**: какие другие модули затронуты (формат: → Master.Reducers, → Libs.Domain.Orders, → Node.MT4)

### 3. Карта рисков

| Приоритет | Модуль | Azure IDs | Почему критично (конкретно) |
|-----------|--------|-----------|---------------------------|

Только 🔴 и 🟡 записи. Для 🔴 — подробное объяснение с указанием конкретных слоёв архитектуры и что может сломаться.

### 4. Рекомендации по порядку Code Review
Пронумерованный список в порядке приоритета. Каждый пункт: что проверить, в каком модуле, почему именно в этом порядке.

### 5. Потенциальные межмодульные конфликты
Конкретные конфликты с привязкой к архитектуре:
- Master.RequestsDispatcher ↔ BaseNode: ...
- Bp.Requests.Contracts ↔ Master.Reducers: ...
- Libs.Core.Store ↔ Libs.Domain.*: ...
- Backend API ↔ Frontend Network: ...
Только реальные конфликты из данного спринта, не абстрактные."""

        user_prompt = f"""Проанализируй {task_count} задач из спринта ExamplePlatform и создай структурированный Summary для Code Review.

{tasks_context}"""

        try:
            # Summary requires a strong model for complex structured output
            summary_model = "gpt-5.2"

            async with get_llm_client() as client:
                response = await client.chat.completions.create(
                    model=summary_model,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    temperature=0.2,
                    max_completion_tokens=32000,
                )
                text, _, _ = extract_message_text(response.choices[0])
                return text

        except Exception as e:
            logger.error(f"Failed to generate summary: {e}", exc_info=True)
            return None

    def _build_checked_task_description(self, summary: str, task_count: int) -> str:
        """Build the full description for the Checked task including summary."""
        return f"""# AI Analysis Summary

**Дата анализа**: {datetime.now().strftime('%d.%m.%Y %H:%M')}
**Задач проанализировано**: {task_count}

---

## Summary

{summary}
"""

    def _extract_summary_from_description(self, description: str) -> str | None:
        """Extract the Summary section from a Checked task description."""
        # Find the summary section between ## Summary and the next ---
        match = re.search(r'## Summary\s*\n(.*?)(?=\n---|\n## Системный промпт)', description, re.DOTALL)
        if match:
            return match.group(1).strip()
        # Fallback — return the full description 
        return description if description else None

    async def _fetch_gitlab_changes(self, gitlab_url: str, gitlab_token: str, project_id: str) -> dict[str, Any] | None:
        """Fetch recent merge requests, diffs, and full content of critical files from GitLab.
        
        Returns a dict with:
          - mr_summary: formatted MR diffs text
          - changed_files: list of changed file paths (for full content fetching)
        """
        import httpx

        headers = {"PRIVATE-TOKEN": gitlab_token}
        base_url = f"{gitlab_url.rstrip('/')}/api/v4/projects/{project_id}"

        try:
            async with httpx.AsyncClient(timeout=30.0) as http_client:
                # Fetch recent merge requests (merged in last 30 days)
                mr_response = await http_client.get(
                    f"{base_url}/merge_requests",
                    headers=headers,
                    params={
                        "state": "merged",
                        "order_by": "updated_at",
                        "sort": "desc",
                        "per_page": 20,
                    },
                )

                if mr_response.status_code != 200:
                    logger.error(f"GitLab MR fetch failed: {mr_response.status_code} - {mr_response.text}")
                    return None

                merge_requests = mr_response.json()
                if not merge_requests:
                    logger.warning("No recent merge requests found in GitLab")
                    commits_text = await self._fetch_gitlab_commits(http_client, base_url, headers)
                    return {"mr_summary": commits_text, "changed_files": []} if commits_text else None

                parts = []
                all_changed_files: list[str] = []

                for mr in merge_requests[:10]:  # Analyze up to 10 most recent MRs
                    mr_iid = mr["iid"]
                    mr_title = mr.get("title", "Untitled")
                    mr_desc = mr.get("description", "")

                    # Get MR changes (diffs)
                    changes_response = await http_client.get(
                        f"{base_url}/merge_requests/{mr_iid}/changes",
                        headers=headers,
                    )

                    diff_summary = ""
                    if changes_response.status_code == 200:
                        changes_data = changes_response.json()
                        changes = changes_data.get("changes", [])
                        diff_parts = []
                        for change in changes[:30]:  # Limit files per MR
                            file_path = change.get("new_path", change.get("old_path", "unknown"))
                            diff = change.get("diff", "")
                            all_changed_files.append(file_path)
                            # Truncate large diffs
                            if len(diff) > 5000:
                                diff = diff[:5000] + "\n... (truncated)"
                            diff_parts.append(f"**File: {file_path}**\n```\n{diff}\n```")
                        diff_summary = "\n".join(diff_parts)

                    parts.append(
                        f"### MR !{mr_iid}: {mr_title}\n"
                        f"Description: {mr_desc[:500] if mr_desc else 'N/A'}\n\n"
                        f"Changes:\n{diff_summary}\n"
                    )

                mr_text = "\n---\n".join(parts) if parts else None
                return {"mr_summary": mr_text, "changed_files": all_changed_files} if mr_text else None

        except Exception as e:
            logger.error(f"Failed to fetch GitLab changes: {e}", exc_info=True)
            return None

    def _identify_critical_files(self, changed_files: list[str]) -> list[str]:
        """Filter changed files to identify financially-critical ones that need full content analysis."""
        critical = []
        for fp in changed_files:
            fp_lower = fp.lower()
            # Skip non-code files
            if not any(fp_lower.endswith(ext) for ext in (".cs", ".ts", ".js", ".sql", ".json")):
                continue
            # Check if path matches any critical pattern
            if any(pattern in fp_lower for pattern in CRITICAL_PATH_PATTERNS):
                critical.append(fp)
        # Deduplicate and limit to prevent context overflow
        return list(dict.fromkeys(critical))[:25]

    async def _fetch_full_file_content(
        self, gitlab_url: str, gitlab_token: str, project_id: str, file_paths: list[str], ref: str = "master"
    ) -> str:
        """Fetch full content of specific files from GitLab repository for deep analysis."""
        import httpx
        from urllib.parse import quote

        headers = {"PRIVATE-TOKEN": gitlab_token}
        base_url = f"{gitlab_url.rstrip('/')}/api/v4/projects/{project_id}"
        parts = []
        total_chars = 0
        max_total_chars = 120_000  # Limit total fetched content to stay within LLM context

        try:
            async with httpx.AsyncClient(timeout=30.0) as http_client:
                for file_path in file_paths:
                    if total_chars > max_total_chars:
                        logger.warning(f"Full file fetch limit reached ({total_chars} chars), skipping remaining files")
                        break

                    encoded_path = quote(file_path, safe="")
                    # Try multiple branch names
                    content = None
                    for branch in [ref, "main", "master", "develop"]:
                        response = await http_client.get(
                            f"{base_url}/repository/files/{encoded_path}/raw",
                            headers=headers,
                            params={"ref": branch},
                        )
                        if response.status_code == 200:
                            content = response.text
                            break

                    if content:
                        # Truncate very large files
                        if len(content) > 8000:
                            content = content[:8000] + "\n\n... (file truncated at 8000 chars)"
                        total_chars += len(content)
                        parts.append(f"### 📄 {file_path}\n```\n{content}\n```")
                    else:
                        logger.debug(f"Could not fetch file: {file_path}")

        except Exception as e:
            logger.error(f"Failed to fetch full file content: {e}", exc_info=True)

        return "\n\n".join(parts) if parts else ""

    def _fetch_local_file_content(self, repo_root: str, file_paths: list[str]) -> str:
        """Fetch full content of changed/critical files from local repository clone."""
        try:
            root = Path(repo_root)
            if not root.exists() or not root.is_dir():
                logger.warning(f"Local repository path is not available: {repo_root}")
                return ""

            parts: list[str] = []
            total_chars = 0
            unique_paths = list(dict.fromkeys(file_paths))

            for file_path in unique_paths:
                normalized = file_path.replace("\\", "/").lstrip("/")
                candidate = root / normalized
                if not candidate.exists() or not candidate.is_file():
                    continue

                if candidate.suffix.lower() not in {".cs", ".ts", ".js", ".sql", ".json", ".py"}:
                    continue

                try:
                    content = candidate.read_text(encoding="utf-8", errors="replace")
                except Exception:
                    content = candidate.read_text(encoding="latin-1", errors="replace")

                if len(content) > 10_000:
                    content = content[:10_000] + "\n\n... (local file truncated at 10000 chars)"

                total_chars += len(content)
                if total_chars > 200_000:
                    logger.warning(
                        f"Local file content fetch limit reached for {repo_root} ({total_chars} chars), skipping remaining files"
                    )
                    break

                rel_path = candidate.relative_to(root).as_posix()
                parts.append(f"### 📄 {rel_path}\n```\n{content}\n```")

            return "\n\n".join(parts) if parts else ""

        except Exception as e:
            logger.error(f"Failed to fetch local file content from {repo_root}: {e}", exc_info=True)
            return ""

    def _fetch_local_project_tree(self, repo_root: str) -> str:
        """Fetch lightweight local repository tree for architecture context."""
        try:
            root = Path(repo_root)
            if not root.exists() or not root.is_dir():
                return ""

            lines = ["### 🗂️ Local Project Structure"]
            top_items = sorted(root.iterdir(), key=lambda p: p.name.lower())

            for item in top_items[:120]:
                if item.name.startswith("."):
                    continue
                prefix = "📁" if item.is_dir() else "📄"
                lines.append(f"{prefix} {item.name}")

                if item.is_dir():
                    sub_items = sorted(item.iterdir(), key=lambda p: p.name.lower())
                    for sub in sub_items[:40]:
                        if sub.name.startswith("."):
                            continue
                        sub_prefix = "📁" if sub.is_dir() else "📄"
                        lines.append(f"  {sub_prefix} {item.name}/{sub.name}")

            return "\n".join(lines)

        except Exception as e:
            logger.error(f"Failed to fetch local project tree from {repo_root}: {e}", exc_info=True)
            return ""

    async def _fetch_project_tree(self, gitlab_url: str, gitlab_token: str, project_id: str) -> str:
        """Fetch project directory structure from GitLab for architecture understanding."""
        import httpx

        headers = {"PRIVATE-TOKEN": gitlab_token}
        base_url = f"{gitlab_url.rstrip('/')}/api/v4/projects/{project_id}"
        all_items: list[str] = []

        try:
            async with httpx.AsyncClient(timeout=30.0) as http_client:
                # Fetch top-level structure and key subdirectories
                for branch in ["master", "main", "develop"]:
                    response = await http_client.get(
                        f"{base_url}/repository/tree",
                        headers=headers,
                        params={"ref": branch, "per_page": 100, "recursive": False},
                    )
                    if response.status_code == 200:
                        items = response.json()
                        for item in items:
                            prefix = "📁" if item.get("type") == "tree" else "📄"
                            all_items.append(f"{prefix} {item.get('path', '')}")
                        break

                if not all_items:
                    return ""

                # Also fetch first-level subdirectories for key folders
                key_dirs = [item.get("path", "") for item in (response.json() if response.status_code == 200 else []) if item.get("type") == "tree"]
                for dir_path in key_dirs[:15]:  # Limit depth exploration
                    response = await http_client.get(
                        f"{base_url}/repository/tree",
                        headers=headers,
                        params={"ref": branch, "path": dir_path, "per_page": 50, "recursive": False},
                    )
                    if response.status_code == 200:
                        sub_items = response.json()
                        for item in sub_items:
                            prefix = "📁" if item.get("type") == "tree" else "📄"
                            all_items.append(f"  {prefix} {item.get('path', '')}")

        except Exception as e:
            logger.error(f"Failed to fetch project tree: {e}", exc_info=True)

        return "### 🗂️ Project Structure\n" + "\n".join(all_items) if all_items else ""

    async def _fetch_gitlab_commits(self, http_client, base_url: str, headers: dict) -> str | None:
        """Fallback: fetch recent commits if no MRs found."""
        try:
            response = await http_client.get(
                f"{base_url}/repository/commits",
                headers=headers,
                params={"per_page": 30, "order": "default"},
            )
            if response.status_code != 200:
                return None

            commits = response.json()
            parts = []
            for commit in commits:
                sha = commit.get("short_id", commit.get("id", "")[:8])
                title = commit.get("title", "")
                parts.append(f"- `{sha}`: {title}")

            return "### Recent Commits\n" + "\n".join(parts) if parts else None

        except Exception as e:
            logger.error(f"Failed to fetch GitLab commits: {e}", exc_info=True)
            return None

    def _fetch_previous_confirmed_incidents(self, project_id: str) -> list[dict[str, str]]:
        """
        Fetch confirmed incidents from the most recent previous [AI Incident Analysis] task.

        Looks for tasks in the project with title matching "[AI Incident Analysis]",
        extracts incident sections that were verified (🔴/🟡, not downgraded to ❓).

        Returns list of dicts with 'id' and 'text' keys for each confirmed incident.
        """
        try:
            response = (
                self.task_service.supabase_client.table("archon_tasks")
                .select("id, title, description")
                .eq("project_id", project_id)
                .like("title", "%[AI Incident Analysis]%")
                .order("created_at", desc=True)
                .limit(5)
                .execute()
            )

            if not response.data:
                logger.info("No previous incident analysis tasks found")
                return []

            # Search through recent analysis tasks for confirmed incidents
            confirmed: list[dict[str, str]] = []
            incident_pattern = re.compile(
                r"(?m)^###\s*([🔴🟡🟢])\s*\[(INCIDENT-[^\]]+)\]\s*(.+)$"
            )

            for task in response.data:
                description = task.get("description", "")
                if not description:
                    continue

                matches = list(incident_pattern.finditer(description))
                if not matches:
                    continue

                for idx, match in enumerate(matches):
                    severity = match.group(1)
                    incident_id = match.group(2)

                    # Only carry forward 🔴 and 🟡 incidents (not 🟢 or ❓)
                    if severity not in ("🔴", "🟡"):
                        continue

                    # Extract the full incident section
                    start = match.start()
                    end = matches[idx + 1].start() if idx + 1 < len(matches) else None

                    # If end is None, look for the next section boundary
                    if end is None:
                        # Find next ## header or end of description
                        next_header = re.search(r"(?m)^##\s", description[start + 10:])
                        if next_header:
                            end = start + 10 + next_header.start()
                        else:
                            end = len(description)

                    section = description[start:end].strip()

                    # Skip incidents that were auto-downgraded to ❓ in the verification section
                    # (check if the section itself was modified to ❓)
                    if "❓" in section[:50]:
                        continue

                    confirmed.append({
                        "id": incident_id,
                        "severity": severity,
                        "text": section,
                    })

                # Only use the most recent analysis task that has confirmed incidents
                if confirmed:
                    logger.info(
                        f"Found {len(confirmed)} confirmed incidents from task '{task.get('title', '')}'"
                    )
                    break

            return confirmed

        except Exception as e:
            logger.error(f"Failed to fetch previous confirmed incidents: {e}", exc_info=True)
            return []

    async def _generate_incident_analysis(
        self,
        summary: str,
        mr_changes: str,
        critical_files: str,
        local_code: str,
        project_trees: str,
        previous_confirmed_incidents: list[dict[str, str]] | None = None,
    ) -> str | None:
        """Call LLM to generate incident analysis based on summary, code changes, critical files, and project structure."""
        # Build user prompt with all available context
        context_parts = [
            f"## Summary изменений спринта\n\n{summary}",
            f"## Код изменений из GitLab (Merge Requests)\n\n{mr_changes}",
        ]
        if critical_files:
            context_parts.append(f"## Полный код финансово-критичных файлов\n\n{critical_files}")
        if local_code:
            context_parts.append(f"## Полный код из локальных репозиториев\n\n{local_code}")
        if project_trees:
            context_parts.append(f"## Структура репозиториев\n\n{project_trees}")

        user_prompt = f"""Проведи полный анализ инцидентных рисков на основании следующих данных.

{chr(10).join(context_parts)}

КРИТИЧЕСКИ ВАЖНО — ANTI-HALLUCINATION PROTOCOL:

⛔ ЗАПРЕЩЕНО генерировать/реконструировать код. Код в "Доказательство" = ДОСЛОВНАЯ КОПИЯ (copy-paste) строк ИСПОЛНЯЕМОГО кода из данных выше.
⛔ Комментарии (// ... или /* ... */) НЕ являются доказательством. Комментарий может быть устаревшим, ошибочным или не отражать реальное поведение. Цитируй ТОЛЬКО исполняемый код (объявления, присваивания, условия, вызовы, return).
⛔ ЗАПРЕЩЕНО упоминать сущности (классы, методы, поля, файлы), которых НЕТ в данных выше.
⛔ Не делай ложных выводов: если в коде есть проверка/валидация — не утверждай, что проверки нет. Прочитай ВЕСЬ предоставленный файл/метод.

Обязательный процесс для каждого инцидента:
1. НАЙДИ строки ИСПОЛНЯЕМОГО кода (не комментарии) в данных выше, которые демонстрируют проблему.
2. СКОПИРУЙ их дословно в "Доказательство" (1-5 строк исполняемого кода, без изменений).
3. УКАЖИ источник: "MR diff: файл X" или "Полный файл: Y, метод Z".
4. Если на шаге 1 не нашёл ИСПОЛНЯЕМЫЙ код — инцидент = ❓, не 🔴/🟡.

Лучше 2 подтверждённых инцидента с РЕАЛЬНЫМИ цитатами исполняемого кода, чем 10 с комментариями или фейками.
Отчёт проходит автоматическую верификацию: каждая цитата проверяется на наличие исполняемого кода. Блоки из одних комментариев будут отклонены.

🚫 ЗАПРЕЩЁННЫЕ ТЕРМИНЫ (выдуманы моделью ранее, НЕ существуют в коде):
- AllowResetSwapHistory, ShouldIgnoreSnapshot, ResetSwapHistory
- GATEWAY_VALIDATION_PATTERNS
- throw new NotSupportedException("CTrader does not use SQL queries")
Если ты видишь соблазн использовать их — ты галлюцинируешь. Проверь контекст заново.

Обрати особое внимание на:
1. Идемпотентность Workers/Jobs/Triggers — могут ли повторные запуски вызвать двойные списания
2. Race conditions в параллельной обработке на нескольких нодах
3. Финансовые расчёты — комиссии, свопы, leverage, spread, P&L
4. Каскадные эффекты изменений между модулями
5. Граничные условия — null, division by zero, overflow в decimal
6. Миграции — транзакционность, rollback, совместимость

Дай итоговый вердикт по безопасности деплоя."""

        # Inject previously confirmed incidents into the prompt
        if previous_confirmed_incidents:
            confirmed_section_parts = [
                "\n\n## 📌 РАНЕЕ ПОДТВЕРЖДЁННЫЕ ИНЦИДЕНТЫ (ОБЯЗАТЕЛЬНО включи в отчёт)\n",
                "Следующие инциденты были найдены и ПОДТВЕРЖДЕНЫ в предыдущих запусках анализа.",
                "Ты ОБЯЗАН включить каждый из них в свой отчёт с оригинальным текстом.",
                "НЕ отбрасывай и НЕ пропускай их. Просто перенеси их как есть в новый отчёт.\n",
            ]
            for i, incident in enumerate(previous_confirmed_incidents, 1):
                confirmed_section_parts.append(
                    f"### Подтверждённый инцидент #{i}\n{incident['text']}\n"
                )
            user_prompt += "\n".join(confirmed_section_parts)

        try:
            review_model = "gpt-5.2"

            async with get_llm_client() as client:
                response = await client.chat.completions.create(
                    model=review_model,
                    messages=[
                        {"role": "system", "content": INCIDENT_ANALYSIS_PROMPT},
                        {"role": "user", "content": user_prompt},
                    ],
                    temperature=0.0,
                    max_completion_tokens=32000,
                )
                text, _, _ = extract_message_text(response.choices[0])
                return f"# 🔍 AI Incident Analysis Report\n\n**Дата анализа**: {datetime.now().strftime('%d.%m.%Y %H:%M')}\n\n{text}"

        except Exception as e:
            logger.error(f"Failed to generate incident analysis: {e}", exc_info=True)
            return None

    def _build_report_validation_context(
        self,
        mr_changes: str,
        critical_files: str,
        local_code: str,
        project_trees: str,
        changed_files: list[str],
    ) -> dict[str, Any]:
        """Build deterministic validation context for incident report checks."""
        available_files = set()

        for fp in changed_files:
            available_files.add(fp.replace("\\", "/"))

        for src in (mr_changes, critical_files, local_code, project_trees):
            if not src:
                continue
            # Capture markdown file headings from fetched content
            for match in re.findall(r"###\s+📄\s+([^\n]+)", src):
                available_files.add(match.strip().replace("\\", "/"))
            # Capture explicit backticked paths
            for match in re.findall(r"`([^`]+\.(?:cs|ts|js|sql|json|py))`", src):
                available_files.add(match.strip().replace("\\", "/"))

        combined_context = "\n\n".join(x for x in [mr_changes, critical_files, local_code, project_trees] if x)
        if len(combined_context) > MAX_CONTEXT_CHARS:
            combined_context = combined_context[:MAX_CONTEXT_CHARS]

        return {
            "files": available_files,
            "text": combined_context,
            "normalized_text": self._normalize_text_for_match(combined_context),
        }

    def _normalize_text_for_match(self, text: str) -> str:
        """Normalize text for robust snippet matching."""
        text = text.replace("\r", "\n")
        text = re.sub(r"\s+", " ", text)
        return text.strip().lower()

    def _snippet_exists_in_context(self, snippet: str, normalized_context: str) -> bool:
        """Check whether snippet from report exists in fetched code context.

        Uses multi-line verification: splits the snippet into individual lines
        and requires that a majority of non-trivial lines exist in the context.
        This catches hallucinated code that mixes real fragments with invented ones.
        """
        normalized_snippet = self._normalize_text_for_match(snippet)
        if not normalized_snippet or len(normalized_snippet) < 25:
            return False

        # Full snippet match (ideal case)
        if normalized_snippet in normalized_context:
            return True

        # Line-by-line verification for multi-line snippets
        lines = [line.strip() for line in snippet.strip().splitlines() if line.strip()]
        # Filter out trivial lines (braces, empty, very short)
        meaningful_lines = [l for l in lines if len(l.strip()) >= 10 and l.strip() not in ('{', '}', '{}')]

        if not meaningful_lines:
            return False

        # Filter out comment-only lines — comments are not evidence of behavior
        executable_lines = [l for l in meaningful_lines if not self._is_comment_line(l)]

        # If all meaningful lines are comments, this is NOT valid evidence
        if not executable_lines:
            logger.warning(
                f"Snippet rejected: all {len(meaningful_lines)} meaningful lines are comments, "
                f"no executable code found"
            )
            return False

        matched_count = sum(
            1 for line in executable_lines
            if self._normalize_text_for_match(line) in normalized_context
        )

        # Require minimum 3 executable lines for a confident verification
        if len(executable_lines) < 3:
            logger.warning(
                f"Snippet has only {len(executable_lines)} executable lines (minimum 3 required). "
                f"Content: {'; '.join(l[:60] for l in executable_lines)}"
            )
            return False

        # Require at least 80% of executable lines to match
        match_ratio = matched_count / len(executable_lines)
        if match_ratio < 0.8:
            logger.warning(
                f"Snippet verification failed: {matched_count}/{len(executable_lines)} executable lines matched "
                f"({match_ratio:.0%}). First unmatched: "
                f"{next((l for l in executable_lines if self._normalize_text_for_match(l) not in normalized_context), 'N/A')[:80]}"
            )
        return match_ratio >= 0.8

    @staticmethod
    def _is_comment_line(line: str) -> bool:
        """Check if a line is a code comment (C#, TypeScript, Python, SQL)."""
        stripped = line.strip()
        # C# / TypeScript / Java style comments
        if stripped.startswith("//"):
            return True
        if stripped.startswith("/*") or stripped.startswith("*") or stripped.endswith("*/"):
            return True
        # Python comments
        if stripped.startswith("#"):
            return True
        # SQL comments
        if stripped.startswith("--"):
            return True
        # XML doc comments (C#)
        if stripped.startswith("///"):
            return True
        return False

    def _path_exists_in_context(self, path: str, available_files: set[str]) -> bool:
        """Validate that referenced file path exists in fetched context."""
        normalized = path.replace("\\", "/").strip().strip("`")
        if not normalized:
            return False

        if normalized in available_files:
            return True

        # Normalize duplicated slashes
        normalized = re.sub(r"/+", "/", normalized)

        # Allow suffix match when report contains shortened path
        if any(candidate.endswith(normalized) for candidate in available_files):
            return True

        # Allow abbreviated paths with ellipsis, e.g. "Bp.Nodes/.../Worker.cs"
        if "..." in normalized:
            parts = [part.strip("/") for part in normalized.split("...") if part.strip("/")]
            if not parts:
                return False
            for candidate in available_files:
                candidate_norm = candidate.replace("\\", "/")
                pos = 0
                matched = True
                for part in parts:
                    idx = candidate_norm.find(part, pos)
                    if idx == -1:
                        matched = False
                        break
                    pos = idx + len(part)
                if matched:
                    return True

        return False

    def _mark_incident_as_unverified(self, section: str, incident_id: str, reason: str) -> str:
        """Downgrade incident section to manual verification state when deterministic checks fail."""
        updated = section

        updated = re.sub(
            r"(?m)^###\s*[🔴🟡🟢❓]\s*\[(INCIDENT-[^\]]+)\]\s*(.+)$",
            lambda m: f"### ❓ [{m.group(1)}] {m.group(2)}" if m.group(1) == incident_id else m.group(0),
            updated,
            count=1,
        )

        trust_line = f"- **Достоверность**: Требует ручной проверки (автоверификация: {reason})"
        if re.search(r"(?m)^-\s*\*\*Достоверность\*\*:\s*.*$", updated):
            updated = re.sub(
                r"(?m)^-\s*\*\*Достоверность\*\*:\s*.*$",
                trust_line,
                updated,
                count=1,
            )
        else:
            lines = updated.splitlines()
            if lines:
                lines.insert(1, trust_line)
                updated = "\n".join(lines)

        return updated

    def _validate_incident_report(self, report: str, context: dict[str, Any]) -> tuple[str, dict[str, Any]]:
        """Validate incident report claims against fetched code context and append verification summary."""
        incidents: list[dict[str, Any]] = []

        incident_header_pattern = re.compile(
            r"(?m)^###\s*([🔴🟡🟢❓])\s*\[(INCIDENT-[^\]]+)\]\s*(.+)$"
        )
        matches = list(incident_header_pattern.finditer(report))

        if not matches:
            summary = {
                "incidents_total": 0,
                "incidents_verified": 0,
                "incidents_unverified": 0,
                "status": "no_incidents_found",
            }
            return report, summary

        normalized_context = context.get("normalized_text", "")
        available_files = context.get("files", set())

        updated_report_parts: list[str] = []
        cursor = 0

        for idx, match in enumerate(matches):
            start = match.start()
            end = matches[idx + 1].start() if idx + 1 < len(matches) else len(report)
            section = report[start:end]

            incident_id = match.group(2)
            severity = match.group(1)

            evidence_blocks = re.findall(r"```(?:\w+)?\n(.*?)```", section, flags=re.DOTALL)

            # Require ALL evidence blocks to match (not just any) — prevents mixing
            # one real citation with fabricated ones to pass verification
            if evidence_blocks:
                # Pre-filter: reject blocks that contain ONLY comments (no executable code)
                filtered_blocks = []
                for block in evidence_blocks:
                    block_lines = [l.strip() for l in block.strip().splitlines() if l.strip()]
                    executable = [l for l in block_lines if not self._is_comment_line(l) and len(l) >= 5 and l not in ('{', '}', '{}')]
                    if not executable:
                        logger.warning(
                            f"[AutoVerify] {incident_id}: evidence block rejected — comment-only "
                            f"(no executable code). Content: {block[:100]!r}"
                        )
                    else:
                        filtered_blocks.append(block)

                if not filtered_blocks:
                    evidence_ok = False
                    logger.warning(f"[AutoVerify] {incident_id}: ALL evidence blocks are comment-only")
                else:
                    block_results = [
                        self._snippet_exists_in_context(block, normalized_context)
                        for block in filtered_blocks
                    ]
                    evidence_ok = all(block_results)
                    if not evidence_ok:
                        failed_indices = [i for i, ok in enumerate(block_results) if not ok]
                        logger.warning(
                            f"[AutoVerify] {incident_id}: {len(failed_indices)}/{len(block_results)} "
                            f"evidence blocks FAILED verification (indices: {failed_indices})"
                        )
            else:
                evidence_ok = False
                logger.warning(f"[AutoVerify] {incident_id}: no evidence code blocks found")

            # Validate file references in "Файлы-источники" or generic backticked paths in section
            referenced_paths = re.findall(r"`([^`]+\.(?:cs|ts|js|sql|json|py))`", section)
            if not referenced_paths:
                # fallback: plain bullets with paths
                referenced_paths = re.findall(r"(?m)^\s*-\s*([^\n]+\.(?:cs|ts|js|sql|json|py))\s*$", section)

            paths_ok = bool(referenced_paths) and all(
                self._path_exists_in_context(path, available_files) for path in referenced_paths
            )
            if not paths_ok and referenced_paths:
                unknown = [p for p in referenced_paths if not self._path_exists_in_context(p, available_files)]
                logger.warning(f"[AutoVerify] {incident_id}: unknown file references: {unknown[:5]}")

            # Check for "Источник цитаты" field presence (new requirement)
            has_source_citation = bool(re.search(r'\*\*Источник цитаты\*\*', section))

            verified = evidence_ok and paths_ok
            reasons = []
            if not evidence_ok:
                reasons.append("missing_or_unmatched_evidence")
            if not paths_ok:
                reasons.append("unknown_file_references")
            if not has_source_citation:
                reasons.append("missing_source_citation")
            reason = ", ".join(reasons) if reasons else "ok"

            incidents.append(
                {
                    "id": incident_id,
                    "severity": severity,
                    "verified": verified,
                    "evidence_ok": evidence_ok,
                    "paths_ok": paths_ok,
                    "reason": reason,
                }
            )

            updated_report_parts.append(report[cursor:start])
            if verified:
                updated_report_parts.append(section)
            else:
                updated_report_parts.append(self._mark_incident_as_unverified(section, incident_id, reason))
            cursor = end

        updated_report_parts.append(report[cursor:])
        normalized_report = "".join(updated_report_parts)

        verified_count = sum(1 for item in incidents if item["verified"])
        total_count = len(incidents)
        unverified = [item for item in incidents if not item["verified"]]

        status = "ok" if not unverified else ("warning" if verified_count > 0 else "failed")
        summary = {
            "incidents_total": total_count,
            "incidents_verified": verified_count,
            "incidents_unverified": len(unverified),
            "status": status,
            "unverified_incidents": [
                {
                    "id": item["id"],
                    "severity": item["severity"],
                    "reason": item["reason"],
                }
                for item in unverified
            ],
            "auto_downgraded_incidents": [item["id"] for item in unverified],
        }

        verification_section = [
            "\n\n---\n",
            "## ✅ Автоверификация отчёта\n",
            f"- Всего инцидентов: {total_count}",
            f"- Подтверждено по фактам из контекста: {verified_count}",
            f"- Неподтверждено: {len(unverified)}",
            f"- Статус: {status}",
        ]

        if unverified:
            verification_section.append("- Неподтверждённые инциденты:")
            for item in summary["unverified_incidents"]:
                verification_section.append(f"  - {item['id']}: {item['reason']}")
            verification_section.append(
                "- Неподтверждённые инциденты автоматически помечены как `❓ Требует ручной проверки` в теле отчёта."
            )
            verification_section.append(
                "- Правило: неподтверждённые пункты требуют ручной проверки и не должны трактоваться как доказанные."
            )

        final_report = normalized_report + "\n" + "\n".join(verification_section)
        return final_report, summary


# Singleton instance
ai_analysis_service = AIAnalysisService()
