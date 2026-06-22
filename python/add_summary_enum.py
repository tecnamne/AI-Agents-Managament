"""Add 'summary' to task_status enum in Supabase."""
import os

from supabase import create_client

url = os.getenv("SUPABASE_URL", "")
key = os.getenv("SUPABASE_SERVICE_KEY", "")

client = create_client(url, key)

# Execute ALTER TYPE via Supabase SQL
result = client.postgrest.rpc(
    "exec_sql",
    {"query": "ALTER TYPE task_status ADD VALUE IF NOT EXISTS 'summary' BEFORE 'new';"}
).execute()

print(f"Result: {result}")
