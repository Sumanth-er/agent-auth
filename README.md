# Agent Marketplace

FastAPI + frontend app for:
- Keycloak login
- Agent cards listing (`name` + `details`)
- Per-agent authorization
- Agent-specific chat endpoint routing
- Dedicated `agents/` service with LangChain + Ollama

## Project Structure

- `backend/app/main.py`: FastAPI app and API routes
- `backend/app/auth.py`: Keycloak JWT validation
- `backend/app/agents.py`: Agent registry and authorization checks
- `backend/agents.json`: Configurable agents with separate endpoints
- `frontend/index.html`: UI
- `frontend/app.js`: Keycloak login + cards + chat
- `frontend/config.js`: Frontend runtime config
- `agents/sales_agent/app/main.py`: Sales agent service
- `agents/support_agent/app/main.py`: Support agent service
- `agents/public_faq_agent/app/main.py`: Public FAQ agent service
- `KEYCLOAK_26.5.6_SETUP.md`: Keycloak version-specific setup guide

## 1) Backend Setup

```powershell
cd backend
python -m venv .venv
. .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Run backend:

```powershell
cd backend
$env:PYTHONPATH = "."
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

## 2) Keycloak Setup (26.5.6)

Follow the full step-by-step file:
- `KEYCLOAK_26.5.6_SETUP.md`

## 3) Agents Services Setup (LangChain + Ollama)

Install Ollama and pull models:

```powershell
ollama pull llama3.1:8b
ollama pull nomic-embed-text
```

Start Ollama:

```powershell
ollama serve
```

Run all three agent services in separate terminals:

```powershell
cd agents
python -m venv .venv
. .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
$env:PYTHONPATH = "."
uvicorn sales_agent.app.main:app --reload --host 0.0.0.0 --port 8101
```

```powershell
cd agents
. .\.venv\Scripts\Activate.ps1
$env:PYTHONPATH = "."
uvicorn support_agent.app.main:app --reload --host 0.0.0.0 --port 8102
```

```powershell
cd agents
. .\.venv\Scripts\Activate.ps1
$env:PYTHONPATH = "."
uvicorn public_faq_agent.app.main:app --reload --host 0.0.0.0 --port 8103
```

## 4) Frontend Setup

Edit `frontend/config.js` if needed:
- `apiBaseUrl` should point to backend (`http://localhost:8000`)
- Keycloak URL / realm / clientId should match your Keycloak setup

Run frontend static server:

```powershell
cd frontend
python -m http.server 5173
```

Open:
- `http://localhost:5173`

## 5) Agent Configuration

Edit `backend/agents.json`:

Each agent has:
- `id`
- `name`
- `details`
- `endpoint`
- `required_roles` (empty means all authenticated users can access)
- `forward_user_token`
- `timeout_seconds`

Example:

```json
{
  "id": "sales-assistant",
  "name": "Sales Assistant",
  "details": "Helps with pricing",
  "endpoint": "http://localhost:9001/chat",
  "required_roles": ["agent:sales"],
  "forward_user_token": true,
  "timeout_seconds": 30
}
```

Reload agent config without restarting backend:

```powershell
curl -X POST http://localhost:8000/api/admin/reload-agents
```

This endpoint also requires an access token with role `admin:agents`.

## API Summary

- `GET /health`
- `GET /api/me` (requires Bearer token)
- `GET /api/agents` (returns only authorized agents)
- `POST /api/agents/{agent_id}/chat` (enforces per-agent authorization, forwards request to agent endpoint)

## Notes

- Downstream agent endpoints receive:
  - `message`
  - `history`
  - `user` (`id`, `username`, `roles`)
  - `agent_id`
- Each agent service is self-contained and calls Ollama using `ChatOllama.invoke(...)` in its own `main.py`.
