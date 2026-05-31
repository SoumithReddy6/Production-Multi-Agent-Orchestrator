# Deployment Policy

Production deployments require API key authentication, rate limiting, structured JSON logs, health checks, and request trace IDs.

The service should expose:

- `GET /health` for uptime checks.
- `POST /v1/tasks` for orchestrated agent requests.
- `GET /v1/metrics` for latency, error rate, cost, and guardian-block metrics.

The deployment can run on Railway or Fly.io using Docker. Secrets should be configured through the platform environment, not committed to the repository.
