# Keycloak 26.5.6 Setup Guide (Exact for This Project)

This guide is for **Keycloak 26.5.6** and matches this project exactly:
- Realm: `agent-market`
- Frontend client: `agent-market-frontend` (public)
- Required realm roles: `agent:sales`, `agent:support`, `admin:agents`
- Frontend URL: `http://localhost:5173`
- Backend URL: `http://localhost:8000`
- Sales agent URL: `http://localhost:8101`
- Support agent URL: `http://localhost:8102`
- Public FAQ agent URL: `http://localhost:8103`

## 1) Start Keycloak 26.5.6

Use Docker:

```powershell
docker run --name keycloak-2656 `
  -p 8080:8080 `
  -e KEYCLOAK_ADMIN=admin `
  -e KEYCLOAK_ADMIN_PASSWORD=admin `
  quay.io/keycloak/keycloak:26.5.6 `
  start-dev
```

Open:
- `http://localhost:8080`

Login with:
- Username: `admin`
- Password: `admin`

## 2) Create Realm

1. Top-left realm dropdown -> **Create realm**
2. Realm name: `agent-market`
3. Click **Create**

Make sure you are now inside realm `agent-market`.

## 3) Create Frontend Client

1. Left menu -> **Clients**
2. Click **Create client**
3. Client type: **OpenID Connect**
4. Client ID: `agent-market-frontend`
5. Click **Next**
6. Set:
   - Client authentication: **Off** (public client)
   - Authorization: **Off**
   - Standard flow: **On**
   - Direct access grants: **Off**
7. Click **Next**
8. Set:
   - Valid redirect URIs: `http://localhost:5173/*`
   - Valid post logout redirect URIs: `http://localhost:5173/*`
   - Web origins: `http://localhost:5173`
9. Click **Save**

## 4) Create Realm Roles

1. Left menu -> **Realm roles**
2. Click **Create role**
3. Create these roles one by one:
   - `agent:sales`
   - `agent:support`
   - `admin:agents`

## 5) Create a Test User

1. Left menu -> **Users**
2. Click **Create new user**
3. Fill:
   - Username: `demo-user`
   - Email verified: optional
   - Enabled: **On**
4. Click **Create**

Set password:
1. Open `demo-user`
2. Go to **Credentials**
3. Set password (for example `Demo@123`)
4. Temporary: **Off**
5. Click **Set password**

Assign roles:
1. Open `demo-user`
2. Go to **Role mapping**
3. Click **Assign role**
4. In filter, choose realm roles and assign:
   - `agent:sales`
   - `agent:support`
5. Optionally assign `admin:agents` if this user should reload backend agent config.

## 6) Token Role Checklist (Important)

This project authorizes using roles from access token claims:
- `realm_access.roles`
- and fallback `resource_access[agent-market-frontend].roles`

To avoid role mismatch:
1. In **Clients** -> `agent-market-frontend` -> **Settings**
2. Keep **Full scope allowed** = **On** (recommended for this setup)
3. Save if you changed anything.

## 7) Update Project Config Files

### Backend `.env` (`backend/.env`)

```env
KEYCLOAK_SERVER_URL=http://localhost:8080
KEYCLOAK_REALM=agent-market
KEYCLOAK_CLIENT_ID=agent-market-frontend
KEYCLOAK_VERIFY_AUD=false
```

### Agents `.env` (`agents/.env`)

```env
KEYCLOAK_SERVER_URL=http://localhost:8080
KEYCLOAK_REALM=agent-market
KEYCLOAK_CLIENT_ID=agent-market-frontend
KEYCLOAK_VERIFY_AUD=false
```

### Frontend config (`frontend/config.js`)

```js
window.APP_CONFIG = {
  apiBaseUrl: "http://localhost:8000",
  keycloak: {
    url: "http://localhost:8080",
    realm: "agent-market",
    clientId: "agent-market-frontend"
  }
};
```

## 8) Run All Services

1. Start Keycloak (Step 1)
2. Start Ollama and pull models
3. Start sales agent on `8101`
4. Start support agent on `8102`
5. Start public FAQ agent on `8103`
6. Start backend on `8000`
7. Start frontend on `5173`

Then open:
- `http://localhost:5173`

Login as `demo-user`.

## 9) Authorization Behavior You Should See

1. Backend only lists cards for agents user can access.
2. Backend enforces role check before forwarding chat.
3. Agents service verifies Keycloak JWT again and enforces role check per endpoint.

This means agent access is protected at both layers.

## 10) Troubleshooting (Quick)

1. `401 Unauthorized` from backend/agents:
   - Check token is present in requests.
   - Check `KEYCLOAK_REALM`, `KEYCLOAK_SERVER_URL`, `KEYCLOAK_CLIENT_ID`.
2. `403 Forbidden`:
   - User is missing required role (`agent:sales` or `agent:support`).
3. No agent cards:
   - Roles not assigned to user in Keycloak.
4. Chat fails with upstream error:
   - One or more agent services not running (`8101`, `8102`, `8103`).
5. LLM errors:
   - Ensure `ollama serve` is running and models are pulled.

## References

- Keycloak 26.5.6 release: https://www.keycloak.org/2026/03/keycloak-2656-released
- Keycloak documentation hub (26.5.x): https://www.keycloak.org/documentation
- Server administration guide: https://www.keycloak.org/docs/latest/server_admin/index.html
- Securing applications and services: https://www.keycloak.org/docs/latest/securing_apps/index.html
