"""
Upload codebase files to Archon Knowledge Base.
Handles frontend (Angular/NX) and backend (.NET) projects.
"""
import os
import sys
import json
import time
import requests
from pathlib import Path
from typing import List, Set

ARCHON_API_URL = "http://localhost:8181"

# File extensions to include
CODE_EXTENSIONS = {
    # Frontend
    ".ts", ".tsx", ".js", ".jsx",
    ".html", ".css", ".scss", ".less",
    ".json", ".yaml", ".yml",
    # Backend (.NET)
    ".cs", ".csproj", ".sln",
    ".sql",
    # Config
    ".config", ".xml",
    # Documentation
    ".md",
}

# Directories to skip
SKIP_DIRS = {
    "node_modules", ".git", "dist", "build", "bin", "obj",
    ".angular", ".nx", "coverage", ".vs", ".idea",
    "packages", "TestResults", ".nuget",
    "__pycache__", ".pytest_cache",
}

# Files to skip
SKIP_FILES = {
    "package-lock.json", "yarn.lock", "pnpm-lock.yaml",
    ".DS_Store", "Thumbs.db",
}

# Max file size (500KB)
MAX_FILE_SIZE = 500 * 1024


def should_include_file(filepath: Path) -> bool:
    """Check if file should be uploaded."""
    # Check extension
    if filepath.suffix.lower() not in CODE_EXTENSIONS:
        return False
    
    # Check filename
    if filepath.name in SKIP_FILES:
        return False
    
    # Check size
    try:
        if filepath.stat().st_size > MAX_FILE_SIZE:
            return False
        if filepath.stat().st_size == 0:
            return False
    except:
        return False
    
    return True


def get_code_files(base_dir: Path) -> List[Path]:
    """Recursively get all code files."""
    files = []
    
    for root, dirs, filenames in os.walk(base_dir):
        # Skip unwanted directories
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        
        for filename in filenames:
            filepath = Path(root) / filename
            if should_include_file(filepath):
                files.append(filepath)
    
    return files


def upload_file(filepath: Path, base_dir: Path, tags: List[str], knowledge_type: str) -> bool:
    """Upload a single code file."""
    url = f"{ARCHON_API_URL}/api/documents/upload"
    
    # Get relative path for better organization
    relative_path = str(filepath.relative_to(base_dir))
    
    try:
        with open(filepath, "rb") as f:
            file_content = f.read()
        
        # Determine content type
        ext = filepath.suffix.lower()
        if ext in {".ts", ".tsx", ".js", ".jsx"}:
            content_type = "text/javascript"
        elif ext in {".cs"}:
            content_type = "text/x-csharp"
        elif ext in {".html"}:
            content_type = "text/html"
        elif ext in {".css", ".scss", ".less"}:
            content_type = "text/css"
        elif ext in {".json"}:
            content_type = "application/json"
        elif ext in {".md"}:
            content_type = "text/markdown"
        else:
            content_type = "text/plain"
        
        files = {
            "file": (filepath.name, file_content, content_type)
        }
        
        data = {
            "tags": json.dumps(tags),
            "knowledge_type": knowledge_type,
            "extract_code_examples": "true",
            "relative_path": relative_path,
        }
        
        response = requests.post(url, files=files, data=data, timeout=120)
        return response.status_code == 200
        
    except Exception as e:
        print(f"      Error: {e}")
        return False


def upload_codebase(base_dir: Path, project_name: str, tags: List[str], knowledge_type: str = "technical"):
    """Upload entire codebase."""
    print(f"\n{'='*60}")
    print(f"📂 Project: {project_name}")
    print(f"📍 Path: {base_dir}")
    print(f"{'='*60}\n")
    
    if not base_dir.exists():
        print(f"❌ Directory not found: {base_dir}")
        return
    
    # Get all code files
    print("🔍 Scanning for code files...")
    files = get_code_files(base_dir)
    print(f"📄 Found {len(files)} code files\n")
    
    if not files:
        print("No files to upload")
        return
    
    # Show file type breakdown
    ext_counts = {}
    for f in files:
        ext = f.suffix.lower()
        ext_counts[ext] = ext_counts.get(ext, 0) + 1
    
    print("File types:")
    for ext, count in sorted(ext_counts.items(), key=lambda x: -x[1]):
        print(f"  {ext}: {count}")
    print()
    
    # Confirm
    input(f"Press Enter to upload {len(files)} files (Ctrl+C to cancel)...")
    print()
    
    success = 0
    failed = 0
    
    for i, filepath in enumerate(files, 1):
        relative = filepath.relative_to(base_dir)
        print(f"[{i}/{len(files)}] {relative}", end=" ")
        
        if upload_file(filepath, base_dir, tags, knowledge_type):
            print("✓")
            success += 1
        else:
            print("✗")
            failed += 1
        
        # Small delay to avoid overwhelming the API
        if i % 10 == 0:
            time.sleep(0.5)
    
    print(f"\n{'='*60}")
    print(f"✅ Uploaded: {success}")
    print(f"❌ Failed: {failed}")
    print(f"{'='*60}\n")


def main():
    # Check server
    try:
        health = requests.get(f"{ARCHON_API_URL}/health", timeout=5)
        if health.status_code != 200:
            print("❌ Server not healthy")
            sys.exit(1)
        print("✅ Server is healthy")
    except Exception as e:
        print(f"❌ Cannot connect: {e}")
        sys.exit(1)
    
    # Define projects
    base_path = Path(__file__).parent.parent
    
    projects = [
        {
            "path": base_path / "example-platform-frontend-develop",
            "name": "ExamplePlatform Frontend",
            "tags": ["example-platform", "frontend", "angular", "typescript"],
            "knowledge_type": "technical",
        },
        {
            "path": base_path / "example-platform-backend-develop", 
            "name": "ExamplePlatform Backend",
            "tags": ["example-platform", "backend", "dotnet", "csharp"],
            "knowledge_type": "technical",
        },
    ]
    
    print("\n🚀 ExamplePlatform Codebase Uploader")
    print("================================\n")
    print("Projects to upload:")
    for i, p in enumerate(projects, 1):
        print(f"  {i}. {p['name']}")
    print("  3. Both")
    print()
    
    choice = input("Select (1/2/3): ").strip()
    
    if choice == "1":
        upload_codebase(projects[0]["path"], projects[0]["name"], projects[0]["tags"], projects[0]["knowledge_type"])
    elif choice == "2":
        upload_codebase(projects[1]["path"], projects[1]["name"], projects[1]["tags"], projects[1]["knowledge_type"])
    elif choice == "3":
        for p in projects:
            upload_codebase(p["path"], p["name"], p["tags"], p["knowledge_type"])
    else:
        print("Invalid choice")


if __name__ == "__main__":
    main()
