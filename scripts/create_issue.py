"""Quick script to create an Issue in Azure DevOps"""
import os
import base64
import requests
from dotenv import load_dotenv

load_dotenv("c:/games/archon-demo-team-main/.env")

org = os.getenv("AZURE_DEVOPS_ORG")
pat = os.getenv("AZURE_DEVOPS_PAT")
project = "AI Boards"

creds = f":{pat}"
encoded = base64.b64encode(creds.encode()).decode()
headers = {
    "Authorization": f"Basic {encoded}",
    "Content-Type": "application/json-patch+json"
}

# Create Issue (not Task) so it shows on the board
url = f"https://dev.azure.com/{org}/{project.replace(' ', '%20')}/_apis/wit/workitems/$Issue?api-version=7.0"
print(f"URL: {url}")

body = [
    {"op": "add", "path": "/fields/System.Title", "value": "Test Issue for Kanban Board"}
]

resp = requests.post(url, headers=headers, json=body)
print(f"Status: {resp.status_code}")

if resp.status_code in [200, 201]:
    data = resp.json()
    print(f"✓ Created Issue #{data['id']}: {data['fields']['System.Title']}")
else:
    print(f"Error: {resp.text[:500]}")
