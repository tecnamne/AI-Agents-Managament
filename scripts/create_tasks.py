import requests

project_id = '8b1ec495-19cb-4f7c-8b65-388775c968e1'
api = 'http://localhost:8181/api/tasks'

tasks = [
    {
        'title': 'Изучить архитектуру Orders модуля', 
        'description': 'Проанализировать libs/domain/orders - модели, сервисы, state management', 
        'status': 'todo', 
        'assignee': 'ai_ide_agent'
    },
    {
        'title': 'Документировать API контракты', 
        'description': 'Создать документацию по API между frontend и backend', 
        'status': 'todo', 
        'assignee': 'ai_ide_agent'
    },
    {
        'title': 'Оптимизировать загрузку ордеров', 
        'description': 'Исследовать возможности оптимизации запросов к API ордеров', 
        'status': 'todo', 
        'assignee': 'ai_ide_agent'
    },
]

for task in tasks:
    task['project_id'] = project_id
    r = requests.post(api, json=task)
    status = '✓' if r.status_code == 200 else '✗'
    print(f"{status} {task['title']}")
