"""
Скрипт для загрузки конкретных модулей в Archon Knowledge Base.
Использование: python upload_module.py <module_path>

Примеры:
  python upload_module.py libs/domain/orders
  python upload_module.py libs/core/permissions
  python upload_module.py apps/example-platform/src/app/services
"""

import os
import sys
import time
import requests
from pathlib import Path
from io import BytesIO

# Конфигурация
ARCHON_API = "http://localhost:8181/api"
FRONTEND_ROOT = r"C:\Users\Anlematy\example-platform-frontend-develop"

# Расширения файлов для загрузки
CODE_EXTENSIONS = {'.ts', '.html', '.json', '.scss', '.css'}

# Исключаемые паттерны
EXCLUDE_PATTERNS = {
    'node_modules', '.git', 'dist', 'coverage', 
    '.spec.ts', '.test.ts', '.e2e.ts', '__mocks__'
}

def should_include(path: str) -> bool:
    """Проверяет, нужно ли включать файл"""
    path_lower = path.lower()
    for pattern in EXCLUDE_PATTERNS:
        if pattern in path_lower:
            return False
    return True

def scan_module(module_path: str) -> list:
    """Сканирует модуль и возвращает список файлов"""
    full_path = os.path.join(FRONTEND_ROOT, module_path)
    
    if not os.path.exists(full_path):
        print(f"❌ Путь не найден: {full_path}")
        return []
    
    files = []
    for root, dirs, filenames in os.walk(full_path):
        # Исключаем ненужные директории
        dirs[:] = [d for d in dirs if d not in {'node_modules', '.git', 'dist'}]
        
        for filename in filenames:
            filepath = os.path.join(root, filename)
            ext = os.path.splitext(filename)[1].lower()
            
            if ext in CODE_EXTENSIONS and should_include(filepath):
                files.append(filepath)
    
    return files

def get_relative_path(filepath: str) -> str:
    """Получает относительный путь для отображения"""
    return os.path.relpath(filepath, FRONTEND_ROOT)

def wait_for_completion(progress_id: str, timeout: int = 120) -> bool:
    """Ждёт завершения обработки файла"""
    start = time.time()
    while time.time() - start < timeout:
        try:
            resp = requests.get(f"{ARCHON_API}/crawl-progress/{progress_id}", timeout=10)
            if resp.status_code == 200:
                data = resp.json()
                status = data.get("status", "")
                if status == "completed":
                    return True
                elif status in ("failed", "error"):
                    return False
            time.sleep(1)
        except Exception:
            time.sleep(1)
    return False

def upload_file(filepath: str) -> bool:
    """Загружает один файл в Archon через /api/documents/upload"""
    try:
        with open(filepath, 'rb') as f:
            file_content = f.read()
        
        if not file_content.strip():
            return False
        
        relative_path = get_relative_path(filepath)
        filename = os.path.basename(filepath)
        
        # Multipart upload
        files = {
            'file': (relative_path, BytesIO(file_content), 'text/plain')
        }
        data = {
            'knowledge_type': 'technical',
            'relative_path': relative_path
        }
        
        response = requests.post(
            f"{ARCHON_API}/documents/upload",
            files=files,
            data=data,
            timeout=60
        )
        
        if response.status_code in [200, 201]:
            result = response.json()
            progress_id = result.get("progressId")
            if progress_id:
                # Ждём завершения обработки
                return wait_for_completion(progress_id)
            return True
        
        return False
        
    except Exception as e:
        print(f"  ❌ Ошибка: {e}")
        return False

def main():
    if len(sys.argv) < 2:
        print(__doc__)
        print("\nДоступные модули:")
        print("  libs/domain/*          - Бизнес-логика")
        print("  libs/core/*            - Ядро системы")
        print("  libs/components/*      - UI компоненты")
        print("  apps/example-platform/src/app/*  - Главное приложение")
        return
    
    module_path = sys.argv[1].replace('\\', '/')
    
    # Проверка сервера
    try:
        health = requests.get(f"{ARCHON_API.replace('/api', '')}/health", timeout=5)
        if health.status_code != 200:
            print("❌ Archon сервер недоступен")
            return
    except Exception as e:
        print(f"❌ Не могу подключиться к Archon: {e}")
        return
    
    print(f"📂 Сканирую модуль: {module_path}")
    files = scan_module(module_path)
    
    if not files:
        print("❌ Файлы не найдены")
        return
    
    # Группируем по типам
    by_type = {}
    for f in files:
        ext = os.path.splitext(f)[1]
        by_type[ext] = by_type.get(ext, 0) + 1
    
    print(f"\n📊 Найдено {len(files)} файлов:")
    for ext, count in sorted(by_type.items()):
        print(f"  {ext}: {count}")
    
    # Подтверждение
    response = input(f"\n⚡ Загрузить {len(files)} файлов? (y/n): ")
    if response.lower() != 'y':
        print("Отменено")
        return
    
    print(f"\n📤 Загрузка модуля: {module_path}")
    
    success = 0
    failed = 0
    
    for i, filepath in enumerate(files, 1):
        rel_path = get_relative_path(filepath)
        print(f"  [{i}/{len(files)}] {rel_path}...", end=" ", flush=True)
        
        if upload_file(filepath):
            print("✓")
            success += 1
        else:
            print("✗")
            failed += 1
    
    print(f"\n✅ Загружено: {success}")
    if failed:
        print(f"❌ Ошибок: {failed}")

if __name__ == "__main__":
    main()
