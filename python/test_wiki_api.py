"""Quick test script for Azure DevOps Wiki API access."""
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
    return {"Authorization": f"Basic {encoded}", "Content-Type": "application/json"}


async def main():
    headers = get_headers()
    print(f"ORG={ORG}, PROJECT={PROJECT}, PAT_len={len(PAT)}")

    async with httpx.AsyncClient(timeout=30) as client:
        # Test 1: WIQL (should work)
        wiql_url = f"https://dev.azure.com/{ORG}/{PROJECT}/_apis/wit/wiql?api-version=7.0"
        r = await client.post(
            wiql_url,
            headers=headers,
            json={"query": f"SELECT [System.Id] FROM workitems WHERE [System.TeamProject] = '{PROJECT}' ORDER BY [System.ChangedDate] DESC"},
        )
        print(f"WIQL status: {r.status_code}, items: {len(r.json().get('workItems', []))}")

        # Test 2: List wikis
        wiki_list_url = f"https://dev.azure.com/{ORG}/{PROJECT}/_apis/wiki/wikis?api-version=7.0"
        r = await client.get(wiki_list_url, headers=headers)
        print(f"Wiki list status: {r.status_code}")
        if r.status_code == 200:
            for w in r.json().get("value", []):
                print(f"  Wiki: {w.get('name')} | id: {w.get('id')}")
        else:
            print(f"  Error: {r.text[:300]}")

        # Test 3: Get specific wiki page by ID (931 = Sprint 49)
        page_url = f"https://dev.azure.com/{ORG}/{PROJECT}/_apis/wiki/wikis/ExamplePlatform.wiki/pages/931?includeContent=true&api-version=7.0"
        r = await client.get(page_url, headers=headers)
        print(f"Page 931 status: {r.status_code}")
        if r.status_code == 200:
            content = r.json().get("content", "")
            print(f"  Content length: {len(content)}")
            print(f"  First 200 chars: {content[:200]}")
        else:
            print(f"  Error: {r.text[:300]}")

        # Test 4: Try getting page by path
        path_url = f"https://dev.azure.com/{ORG}/{PROJECT}/_apis/wiki/wikis/ExamplePlatform.wiki/pages?path=/Sprint-reviews&recursionLevel=oneLevel&includeContent=false&api-version=7.0"
        r = await client.get(path_url, headers=headers)
        print(f"Sprint-reviews by path status: {r.status_code}")
        if r.status_code == 200:
            subs = r.json().get("subPages", [])
            print(f"  SubPages: {len(subs)}")
            for s in subs[-3:]:
                print(f"  - {s.get('path')} | id: {s.get('id')}")
        else:
            print(f"  Error: {r.text[:300]}")


asyncio.run(main())
