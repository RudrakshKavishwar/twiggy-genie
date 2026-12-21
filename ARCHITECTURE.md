# Phase 1 architecture

```mermaid
flowchart LR
    Client --> API[FastAPI REST API]
    API --> Auth[Auth and profile services]
    API --> Catalog[Catalog service]
    Catalog --> Policy[Shared diet, allergen, city and opening-hours policy]
    Auth --> DB[(SQLAlchemy database)]
    Catalog --> DB
    Seed[Dataset JSON] --> DB
```

User records own profiles and hashed expiring bearer tokens. Restaurants and dishes keep their original dataset identifiers. Cart, order, confirmation, event and chat-session tables are defined for subsequent phases. The policy intersects search restrictions with the authenticated profile. Dataset descriptions are discarded during seeding.

The confirmation table anticipates a user-bound, expiring, single-use server-side confirmation. Placement and atomic consumption will be implemented with the commerce phase. Agent ask-versus-act behavior and evaluation walkthrough are deferred until those phases.
