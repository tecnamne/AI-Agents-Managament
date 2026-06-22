"""Find the correct path to Sprint review pages in Azure DevOps Wiki."""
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
    wiki = "ExamplePlatform.wiki"
    base = f"https://dev.azure.com/{ORG}/{PROJECT}/_apis/wiki/wikis/{wiki}"

    async with httpx.AsyncClient(timeout=30) as client:
        # Get root page with subpages
        url = f"{base}/pages?path=/&recursionLevel=oneLevel&includeContent=false&api-version=7.0"
        r = await client.get(url, headers=headers)
        print(f"Root status: {r.status_code}")
        if r.status_code == 200:
            data = r.json()
            print(f"Root path: {data.get('path')}")
            subs = data.get("subPages", [])
            print(f"Top-level pages ({len(subs)}):")
            for s in subs:
                print(f"  id={s.get('id')} | path={s.get('path')}")

        # Also get page 931 parent info
        url2 = f"{base}/pages/931?includeContent=false&api-version=7.0"
        r2 = await client.get(url2, headers=headers)
        print(f"\nPage 931 info status: {r2.status_code}")
        if r2.status_code == 200:
            d = r2.json()
            print(f"  path: {d.get('path')}")
            print(f"  id: {d.get('id')}")
            subs2 = d.get("subPages", [])
            if subs2:
                print(f"  subPages: {len(subs2)}")

        # Get page 75 (Sprint reviews parent from URL)
        url3 = f"{base}/pages/75?includeContent=false&recursionLevel=oneLevel&api-version=7.0"
        r3 = await client.get(url3, headers=headers)
        print(f"\nPage 75 info status: {r3.status_code}")
        if r3.status_code == 200:
            d3 = r3.json()
            print(f"  path: {d3.get('path')}")
            print(f"  id: {d3.get('id')}")
            subs3 = d3.get("subPages", [])
            print(f"  subPages ({len(subs3)}):")
            for s in subs3[-5:]:
                print(f"    id={s.get('id')} | path={s.get('path')}")


asyncio.run(main())
