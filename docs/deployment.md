# Deployment

## Railway

1. Create a new Railway project from the GitHub repo.
2. Set environment variables:
   - `API_KEY`
   - `OPENAI_API_KEY` or `ANTHROPIC_API_KEY`
   - `LANGFUSE_PUBLIC_KEY`
   - `LANGFUSE_SECRET_KEY`
3. Railway will use `railway.toml` and the Dockerfile.
4. Health check path: `/health`.

## Fly.io

```bash
fly launch
fly secrets set API_KEY=your-key
fly deploy
```

## Local API

```bash
uvicorn agent_orchestrator.api:app --reload
curl -X POST http://localhost:8000/v1/tasks \
  -H "x-api-key: dev-agent-key" \
  -H "content-type: application/json" \
  -d '{"task": "Calculate 42 * 7 + 13", "user_id": "demo"}'
```
