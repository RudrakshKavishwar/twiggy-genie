# Phases 1 to 4 architecture

```mermaid
flowchart LR
    RESTClient[REST client] --> API[FastAPI REST API]
    MCPClient[MCP client] --> MCP[Streamable HTTP /mcp]
    ChatClient[Chat client] --> Chat[Streaming /api/chat]
    Chat --> Graph[LangGraph Genie]
    Graph --> LLM[Tool-calling LLM]
    Graph --> MCP
    Graph --> Sessions[(Chat sessions)]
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

User records own profiles and hashed, expiring bearer tokens. Restaurants and dishes keep their original dataset identifiers. Each user has a cart record with items grouped by restaurant. The selected restaurant is the checkout target, and placing its order preserves the other groups. Orders belong to a user and retain a snapshot of the delivery address, total and individual item prices. Confirmations belong to a user and store a hash of the exact selected cart snapshot and the preview's hard restrictions. Order events record placement and cancellation. Other simulator stages and the tracking timeline are derived from persisted timestamps. The policy intersects requested restrictions with the authenticated profile. Dataset descriptions are discarded during seeding.

## Trade-offs

- ETA uses straight-line distance and a fixed travel speed; it is reproducible but does not account for traffic or road routes.
- Order stages are derived from stored timestamps, so they survive serverless restarts; this is a simulator, not a courier feed.
- Each Genie turn opens an MCP client against the same backend. This adds connection overhead but keeps the agent on the same authenticated tools used by external clients.
- Cash, card and UPI in the web checkout are labelled demo choices. The app does not process or store a real payment.

## Confirmation and concurrency

The server creates a random confirmation ID after a successful policy-checked preview. A SHA-256 hash covers the sorted item IDs, quantities, prices, restaurant, total and delivery address. The server also stores constraints and a five-minute expiry. Cart or profile changes invalidate pending confirmations. Placement rechecks all policy restrictions and the hash and requires an additional explicit acknowledgment for totals above Rs. 2000.

All commerce mutations and profile changes acquire a per-user database write lock before reading mutable state. The lock is a no-op update of the profile row, which serializes transactions for that user on PostgreSQL and acquires the SQLite writer lock. Catalog rows are read with shared locks on PostgreSQL for placement validation. The placement transaction consumes the confirmation, persists the order and items, clears the cart, and invalidates other pending confirmations. A unique order confirmation foreign key provides a second database-level defense against duplicate placement. A failed transaction rolls back the entire change.

The evaluation walkthrough follows in a later phase.


## MCP trust boundary

The official MCP SDK runs a stateless Streamable HTTP session manager on the same FastAPI application as REST. The HTTP endpoint validates the bearer token using the existing hashed-token and expiry checks before any protocol request is processed. The server attaches the authenticated user ID to the HTTP request context; no input schema accepts a user ID or token. Every tool gets a fresh database session and uses the same catalog or commerce function as its REST counterpart. The database transaction commits only when the tool completes successfully. MCP errors contain the structured policy code, message and suggestion and are marked as tool errors.

Pydantic models define the flat tool inputs, structured outputs and runtime validation. The SDK returns successful structured JSON plus an equivalent text representation for clients without structured-output support. Host and origin allowlists limit DNS rebinding, and the stateless transport prevents reuse of a transport session to cross user identities. Dataset descriptions are omitted at seed time and are unavailable to every tool.


## Genie graph and confirmation gate

```mermaid
flowchart TD
    Start[New user message] --> Prepare[Load cart through MCP and clear prior pending state]
    Prepare --> HasYes{Clear yes and valid preview?}
    HasYes -->|Yes| Confirm[Check expiry, cart snapshot and session restrictions]
    Confirm --> High{High value first yes?}
    High -->|Yes| Second[Save first yes and ask again]
    High -->|No| Place[Deterministic MCP place_order]
    HasYes -->|No| Reference{Resolvable cart edit or clarification?}
    Reference -->|Yes| Respond[Handle safely or ask one question]
    Reference -->|No| Model[LLM with seven MCP tools]
    Model -->|Tool calls| Tools[Validate arguments and enforce session limits]
    Tools -->|Successful preview| Preview[Save pending ID and display summary]
    Tools -->|Other result| Model
    Model -->|Final reply or limit| End[Persist turn and stream completion]
    Preview --> End
    Second --> End
    Place --> End
    Respond --> End
```

The LangGraph agent obtains an MCP client per chat turn and initializes it with the same user's bearer token. It discovers tool schemas from the remote server and excludes place_order before binding tools to the LLM. The graph's deterministic confirmation path alone can request placement. Its preview snapshot and explicit yes stage are saved in the user's chat session. Taking a new turn clears the persisted previous confirmation before work starts. A short per-session database claim prevents concurrent turns from consuming the same pending state. The commerce transaction still independently prevents duplicate orders and validates its confirmation ID.

The agent reads the live cart via MCP on each turn and keeps recent tool results, cart information, conversation messages and session restrictions in chat_sessions. No direct database catalog, cart or order queries are used by the graph. The session checks prevent choosing unseen dishes, adding an unapproved substitute after a zero-match search, exceeding a hard cart total, or loosening profile diet/allergen restrictions. Preview and placement recheck the backend policy. A missing food signal or unresolved reference gets one question; a resolvable quantity or removal edit acts immediately, while a milder swap looks at safe choices in the same menu and retains the requested quantity.

SSE events stream tool calls, results and live cart changes. The final reply is buffered until the graph determines whether a tool or confirmation is needed. Language model and tool failures leave the authoritative MCP cart available for the next turn. The database stores conversation state and a bounded history, without bearer tokens or provider keys.

## Web app

The Next.js app serves signup, sign-in, profile, chat, cart and order tracking. Browser requests use a same-origin /api rewrite to the configured backend, with the user's bearer token held in session storage for the current browser tab. Chat consumes server-sent events incrementally and renders tool activity and cart updates. Order placement remains in the Genie confirmation flow. The order panel polls the user's selected order until it reaches a terminal status.

## Contextual suggestions

The authenticated suggestions endpoint ranks catalog dishes by an Asia/Kolkata time bucket and current Open-Meteo conditions. City coordinates are averaged from restaurant coordinates. Weather codes and temperatures are cached in `weather_cache` for 15 minutes. A failed request falls back to the time bucket. The shared policy filters city, opening status, diet and allergens, and suggestions respect the profile budget. Discover renders the results as cards. Genie rechecks suggested dishes through MCP and applies session restrictions before displaying cards.

## Shared carts and trust

`group_carts` stores the owner, restaurant, hashed invitation, expiry, version, optional hard limit and inherited chat restrictions. `group_participants` stores a separate hashed guest capability and the guest's declared diet and allergens. `group_items` associates quantities with participants. Raw invitation and participant tokens are returned only at creation or joining. Invitations expire after two hours and can be revoked. Guests have no user bearer identity and cannot access profile, order, address or checkout routes.

Group mutations and owner commerce operations lock the owner's profile row in the same database transaction. Guest changes invalidate pending confirmations and increment the group version. The owner must merge the current version into the normal cart before preview. Every item is checked against the owner, all participants and inherited restrictions, and placement rechecks the merged group and the normal confirmation policy. A changed cart cannot be silently overwritten during merge. A completed order closes the link. Guest access is rate limited using database counters. All authoritative state lives in PostgreSQL on Vercel.

Voice input and output use browser Web Speech APIs. Transcripts remain editable and require a separate send. Speech synthesis is opt-in and only reads selected short application replies. Browser support and speech processing depend on the browser.
