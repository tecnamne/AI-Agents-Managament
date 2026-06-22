"""Test Azure DevOps connection and fetch Done work items."""
import os
import base64
import json
from urllib.request import Request, urlopen

org = os.environ["AZURE_DEVOPS_ORG"]
pat = os.environ["AZURE_DEVOPS_PAT"]
project = os.environ["AZURE_DEVOPS_PROJECT"]

creds = base64.b64encode((":" + pat).encode()).decode()
headers = {"Authorization": "Basic " + creds, "Content-Type": "application/json"}


def api_get(url):
    req = Request(url, headers=headers)
    resp = urlopen(req)
    return json.loads(resp.read())


def api_post(url, body):
    req = Request(url, headers=headers, data=json.dumps(body).encode(), method="POST")
    resp = urlopen(req)
    return json.loads(resp.read())


# 1. Test connection
print(f"Connecting to Azure DevOps: org={org}, project={project}")
data = api_get(f"https://dev.azure.com/{org}/_apis/projects?api-version=7.0")
print(f"Connection OK! Found {data['count']} project(s):")
for p in data["value"]:
    print(f"  - {p['name']}")

# 2. Query work items in Done state
print("\n--- Fetching Done work items ---")
wiql = {
    "query": f"SELECT [System.Id], [System.Title], [System.State], [System.WorkItemType] "
    f"FROM WorkItems "
    f"WHERE [System.TeamProject] = '{project}' "
    f"AND [System.State] = 'Done' "
    f"ORDER BY [System.ChangedDate] DESC"
}

result = api_post(
    f"https://dev.azure.com/{org}/{project}/_apis/wit/wiql?api-version=7.0", wiql
)

work_item_ids = [wi["id"] for wi in result.get("workItems", [])]
print(f"Found {len(work_item_ids)} Done work items")

if work_item_ids:
    # Fetch details (batch of up to 200)
    ids_str = ",".join(str(i) for i in work_item_ids[:50])
    items = api_get(
        f"https://dev.azure.com/{org}/{project}/_apis/wit/workitems?ids={ids_str}"
        f"&fields=System.Id,System.Title,System.State,System.WorkItemType,System.Description"
        f"&api-version=7.0"
    )
    print("\nDone items:")
    for item in items["value"]:
        fields = item["fields"]
        print(
            f"  #{item['id']} [{fields.get('System.WorkItemType', '?')}] "
            f"{fields.get('System.Title', 'No title')} "
            f"(State: {fields.get('System.State', '?')})"
        )
else:
    # Try all states to see what exists
    print("\nNo Done items. Checking all states...")
    wiql_all = {
        "query": f"SELECT [System.Id], [System.Title], [System.State] "
        f"FROM WorkItems "
        f"WHERE [System.TeamProject] = '{project}' "
        f"ORDER BY [System.ChangedDate] DESC"
    }
    result_all = api_post(
        f"https://dev.azure.com/{org}/{project}/_apis/wit/wiql?api-version=7.0",
        wiql_all,
    )
    all_ids = [wi["id"] for wi in result_all.get("workItems", [])]
    print(f"Total work items: {len(all_ids)}")
    if all_ids:
        ids_str = ",".join(str(i) for i in all_ids[:20])
        items = api_get(
            f"https://dev.azure.com/{org}/{project}/_apis/wit/workitems?ids={ids_str}"
            f"&fields=System.Id,System.Title,System.State,System.WorkItemType"
            f"&api-version=7.0"
        )
        for item in items["value"]:
            fields = item["fields"]
            print(
                f"  #{item['id']} [{fields.get('System.WorkItemType', '?')}] "
                f"{fields.get('System.Title', 'No title')} "
                f"(State: {fields.get('System.State', '?')})"
            )
