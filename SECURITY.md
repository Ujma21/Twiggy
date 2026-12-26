# Security

Every REST/MCP data operation requires a bearer token. Tokens are random and stored as user keys; order queries include the owning user. Restaurant details are city scoped. Diet, Jain suitability, allergens, restaurant availability, cart budget and order validity are checked in `core.py` regardless of caller.

Order placement requires a live, unused preview ID bound to the same user, cart version and total. Orders above ₹2,000 additionally require `confirm_high_value=true`; Genie sends it only after an explicit confirmation message following a preview. Cancellation is allowed only while status is PLACED or ACCEPTED.

This is a local demo: tokens have no expiry/revocation or password-based signup, SQLite is not configured for production concurrency, and transport security/rate limiting are deployment responsibilities. Do not expose the development server publicly.
