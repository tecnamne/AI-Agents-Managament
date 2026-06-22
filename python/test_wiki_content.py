"""Fetch Sprint 49 content to see the actual markdown format."""
import asyncio
import base64
import os

import httpx

PAT = os.getenv("AZURE_DEVOPS_PAT", "")
ORG = os.getenv("AZURE_DEVOPS_ORG", "")
PROJECT = os.getenv("AZURE_DEVOPS_PROJECT", "")


def get_headers():
    creds = f":{PAT}"
    encoded = base64.b64encode(creds.encode()).decode()
    return {"Authorization": f"Basic {encoded}"}


async def main():
    headers = get_headers()
    base = f"https://dev.azure.com/{ORG}/{PROJECT}/_apis/wiki/wikis/ExamplePlatform.wiki"

    async with httpx.AsyncClient(timeout=30) as client:
        r = await client.get(f"{base}/pages/931?includeContent=true&api-version=7.0", headers=headers)
        if r.status_code == 200:
            content = r.json().get("content", "")
            # Print first 3000 chars to see format
            print(content[:3000])
            print("\n\n--- TOTAL LENGTH:", len(content))
        else:
            print(f"Error: {r.status_code}")


asyncio.run(main())
