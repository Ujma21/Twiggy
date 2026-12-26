# Walkthrough

1. Start the server and open `http://127.0.0.1:8000`.
2. Choose diet, city, allergens and budget; click Start session.
3. Ask for a dish or cuisine with price, spice or ETA constraints. Genie searches through MCP and displays returned dishes.
4. Reply with the exact dish name; use cart +/- controls as needed.
5. Select Preview order, inspect items and total, then type `confirm` to place it. The order ID appears in chat.
6. Use the order panel to track or request cancellation.

The tool trace panel shows MCP tool names, arguments and results. The seeded dataset and availability hours affect what can be ordered at the current time.
