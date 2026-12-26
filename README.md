# Twiggy + Genie

Local food ordering demo using FastAPI, SQLite, and MCP Streamable HTTP. Requires Python 3.10 or newer (the MCP SDK 1.x dependency is pinned below major version 2).

## Install and run (PowerShell)

From the directory containing `twiggy`:

```powershell
cd .\twiggy
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m uvicorn server:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000. JSON data is read from `data/` at startup; SQLite creates `twiggy.db` automatically. No separate data seed command or frontend server is needed. If PowerShell blocks activation, run `Set-ExecutionPolicy -Scope Process Bypass` in that shell and activate again.

In a second PowerShell window, activate the same environment and run evaluation:

```powershell
cd .\twiggy
.\.venv\Scripts\Activate.ps1
python .\evaluate.py
```

`evaluate.py` sends 25 supplied intents through the actual token and agent REST endpoints. Genie connects to the actual MCP Streamable HTTP server internally. The evaluation is deterministic agent/API coverage, not an LLM evaluation. `python .\verify.py` is an optional MCP smoke check.

## API

- `POST /api/eval/token` JSON `{diet, allergens, city, budget}` issues a token.
- `POST /api/agent/chat` JSON `{message}` with Bearer token runs Genie.
- `POST /api/tools/{tool}` calls one existing backend tool with JSON arguments.
- `GET /api/restaurants/{restaurant_id}` returns city-scoped restaurant details.
- MCP endpoint `/mcp` uses Streamable HTTP and the same Bearer token. Tools: `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`.

See `.env.example`; no environment variable is required for the deterministic agent. Optional `TWIGGY_API` changes the agent's MCP base URL.
