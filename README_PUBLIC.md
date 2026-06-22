# Archon Public Demo

Public, sanitized demo build based on Archon: an AI coding command center with a React/Vite UI, Python services, MCP integration, project/task management, knowledge base tooling, and optional agent work orders.

This snapshot is prepared for portfolio/public review. It does not include production credentials, private Supabase keys, Azure DevOps PATs, local API dumps, database backups, runtime caches, or private company-specific data.

## Structure

- `archon-ui-main/` - React/Vite frontend.
- `python/` - Python backend, MCP, agent, and work-order services.
- `migration/` - public setup/migration SQL scripts.
- `scripts/` - utility scripts with placeholder configuration.
- `docker-compose.yml` - local multi-service development stack.

## Local setup

1. Copy the environment template:

```powershell
Copy-Item .env.example .env
```

2. Fill in your own Supabase values:

```env
SUPABASE_URL=
SUPABASE_SERVICE_KEY=
```

3. Start the stack:

```powershell
docker compose up
```

4. Open the UI:

```text
http://localhost:3737
```

## Security notes

- Real API keys and service tokens are intentionally omitted.
- Azure DevOps integration is optional and uses placeholder environment variables.
- Local temp API responses and database backup files were excluded from this public snapshot.
- Use `.env.example` as the source of truth for required configuration.
