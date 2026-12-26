# Architecture

FastAPI (`server.py`) exposes REST routes and mounts the existing MCP Streamable HTTP service. `core.py` owns SQLite persistence and all commerce validation; MCP and REST call the same functions. `agent.py` is a per-token conversational orchestrator that connects as an MCP client and returns each tool call/result for the UI. `static/index.html` is a no-build responsive client.

User profile tokens key carts, previews and orders. An order flow is search/menu → validated cart → preview confirmation ID → explicit chat confirmation → place_order → track/cancel. Preview IDs expire after ten minutes and bind to user, cart version and total. Data is loaded from `data/*.json`; SQLite is created automatically.

The agent parser is deterministic. It is not an LLM and has limited language coverage; ambiguous requests should be clarified by the user.
