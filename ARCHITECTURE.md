# Phases 1 to 3 architecture

```mermaid
flowchart LR
    RESTClient[REST client] --> API[FastAPI REST API]
    MCPClient[MCP client] --> MCP[Streamable HTTP /mcp]
    MCP --> Auth
    MCP --> Catalog
    MCP --> Commerce
    API --> Auth[Auth and profile services]
    API --> Catalog[Catalog service]
    API --> Commerce[Cart and order service]
    Catalog --> Policy[Shared diet, allergen, city and opening-hours policy]
    Commerce --> Policy
    Auth --> DB[(SQLAlchemy database)]
    Catalog --> DB
    Commerce --> DB
    Seed[Dataset JSON] --> DB
```

User records own profiles and hashed, expiring bearer tokens. Restaurants and dishes keep their original dataset identifiers. Carts belong to one authenticated user and contain items from one restaurant. Orders belong to a user and retain a snapshot of the delivery address, total and individual item prices. Confirmations belong to a user and store a hash of the exact cart snapshot and the preview's hard restrictions. Order events record placement and cancellation. Other simulator stages and the tracking timeline are derived from persisted timestamps. The policy intersects requested restrictions with the authenticated profile. Dataset descriptions are discarded during seeding.

## Confirmation and concurrency

The server creates a random confirmation ID after a successful policy-checked preview. A SHA-256 hash covers the sorted item IDs, quantities, prices, restaurant, total and delivery address. The server also stores constraints and a five-minute expiry. Cart or profile changes invalidate pending confirmations. Placement rechecks all policy restrictions and the hash and requires an additional explicit acknowledgment for totals above Rs. 2000.

All commerce mutations and profile changes acquire a per-user database write lock before reading mutable state. The lock is a no-op update of the profile row, which serializes transactions for that user on PostgreSQL and acquires the SQLite writer lock. Catalog rows are read with shared locks on PostgreSQL for placement validation. The placement transaction consumes the confirmation, persists the order and items, clears the cart, and invalidates other pending confirmations. A unique order confirmation foreign key provides a second database-level defense against duplicate placement. A failed transaction rolls back the entire change.

Agent ask-versus-act behavior and evaluation walkthrough follow in later phases.


## MCP trust boundary

The official MCP SDK runs a stateless Streamable HTTP session manager on the same FastAPI application as REST. The HTTP endpoint validates the bearer token using the existing hashed-token and expiry checks before any protocol request is processed. The server attaches the authenticated user ID to the HTTP request context; no input schema accepts a user ID or token. Every tool gets a fresh database session and uses the same catalog or commerce function as its REST counterpart. The database transaction commits only when the tool completes successfully. MCP errors contain the structured policy code, message and suggestion and are marked as tool errors.

Pydantic models define the flat tool inputs, structured outputs and runtime validation. The SDK returns successful structured JSON plus an equivalent text representation for clients without structured-output support. Host and origin allowlists limit DNS rebinding, and the stateless transport prevents reuse of a transport session to cross user identities. Dataset descriptions are omitted at seed time and are unavailable to every tool.
