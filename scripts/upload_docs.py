"""
Upload documentation files with proper UTF-8 encoding for Cyrillic filenames.
"""
import os
import sys
import json
import time
import requests
from pathlib import Path

ARCHON_API_URL = "http://localhost:8181"
DOCS_DIR = Path(__file__).parent.parent / "ai-support-bot" / "docs"

def upload_file(filepath: Path):
    """Upload a single file with proper UTF-8 handling."""
    url = f"{ARCHON_API_URL}/api/documents/upload"
    
    # Read file content
    with open(filepath, "rb") as f:
        file_content = f.read()
    
    # Get proper filename
    filename = filepath.name
    
    # Prepare multipart form data
    files = {
        "file": (filename, file_content, "text/markdown; charset=utf-8")
    }
    
    data = {
        "tags": json.dumps(["example-platform", "documentation"]),
        "knowledge_type": "business",
        "extract_code_examples": "true",
    }
    
    print(f"Uploading: {filename}")
    
    try:
        response = requests.post(url, files=files, data=data, timeout=120)
        
        if response.status_code == 200:
            print(f"   OK")
            return True
        else:
            print(f"   FAILED: {response.status_code}")
            return False
    except Exception as e:
        print(f"   ERROR: {e}")
        return False


def main():
    # Check server
    try:
        health = requests.get(f"{ARCHON_API_URL}/health", timeout=5)
        if health.status_code != 200:
            print("Server not healthy")
            sys.exit(1)
        print("Server OK\n")
    except Exception as e:
        print(f"Cannot connect: {e}")
        sys.exit(1)
    
    # Get files
    if not DOCS_DIR.exists():
        print(f"Directory not found: {DOCS_DIR}")
        sys.exit(1)
    
    md_files = sorted(DOCS_DIR.glob("*.md"))
    print(f"Found {len(md_files)} files\n")
    
    success = 0
    failed = 0
    
    for i, filepath in enumerate(md_files, 1):
        print(f"[{i}/{len(md_files)}] ", end="")
        if upload_file(filepath):
            success += 1
        else:
            failed += 1
        time.sleep(1)
    
    print(f"\nDone: {success} OK, {failed} failed")


if __name__ == "__main__":
    main()
