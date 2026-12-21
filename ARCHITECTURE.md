# Phases 1 and 2 architecture

```mermaid
flowchart LR
    Client --> API[FastAPI REST API]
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
