"""Fetch Done work items from Silver team board, Sprint 48."""
import os
import base64
import json
from urllib.request import Request, urlopen

org = os.environ["AZURE_DEVOPS_ORG"]
pat = os.environ["AZURE_DEVOPS_PAT"]
project = os.environ["AZURE_DEVOPS_PROJECT"]

creds = base64.b64encode((":" + pat).encode()).decode()
headers = {"Authorization": "Basic " + creds, "Content-Type": "application/json"}


def api_post(url, body):
    req = Request(url, headers=headers, data=json.dumps(body).encode(), method="POST")
    resp = urlopen(req)
    return json.loads(resp.read())


def api_get(url):
    req = Request(url, headers=headers)
    resp = urlopen(req)
    return json.loads(resp.read())


# Query Done items filtered by Area=Silver, Iteration=Sprint 48
wiql = {
    "query": (
        "SELECT [System.Id], [System.Title], [System.State], [System.WorkItemType] "
        "FROM WorkItems "
        "WHERE [System.TeamProject] = 'ExamplePlatform' "
        "AND [System.AreaPath] UNDER 'ExamplePlatform\\Silver' "
        "AND [System.IterationPath] = 'ExamplePlatform\\Sprints\\Sprint 48' "
        "AND [System.State] = 'Done' "
        "ORDER BY [System.ChangedDate] DESC"
    )
}

print("Querying: Area=ExamplePlatform\\Silver, Iteration=Sprint 48, State=Done")
result = api_post(
    f"https://dev.azure.com/{org}/{project}/_apis/wit/wiql?api-version=7.0", wiql
)

work_item_ids = [wi["id"] for wi in result.get("workItems", [])]
print(f"Found {len(work_item_ids)} Done items\n")

if work_item_ids:
    ids_str = ",".join(str(i) for i in work_item_ids[:50])
    items = api_get(
        f"https://dev.azure.com/{org}/{project}/_apis/wit/workitems?ids={ids_str}"
        f"&fields=System.Id,System.Title,System.State,System.WorkItemType,"
        f"System.AssignedTo,System.AreaPath,System.IterationPath"
        f"&api-version=7.0"
    )
    for item in items["value"]:
        f = item["fields"]
        assignee = f.get("System.AssignedTo", {})
        name = assignee.get("displayName", "Unassigned") if isinstance(assignee, dict) else "Unassigned"
        print(
            f"  #{item['id']} [{f.get('System.WorkItemType', '?')}] "
            f"{f.get('System.Title', '')} | {name}"
        )
