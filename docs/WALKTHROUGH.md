# Twiggy Genie walkthrough

## Why does confirmation live in code?

The model can suggest food, but it never receives `place_order`. The graph stores the server-issued preview ID and only a deterministic, separate `yes` message can consume it. A total above Rs. 2000 needs another separate yes.

## When does Genie ask instead of act?

It acts when a dish or cart reference is grounded by search/menu results. It asks exactly one question when there is no food signal or an unresolvable reference. If a dish is already in the cart, it reports the quantity and asks whether to change it before mutating the cart.

## How are dataset injections handled?

Descriptions are removed during seeding and never returned by catalog/MCP tools or inserted into the model prompt. Tool arguments are validated and every cart/order/profile operation is scoped to the bearer-token user.

## Phone authentication

Web signup asks for an Indian phone number, verifies a six-digit OTP, then sets and confirms a six-digit PIN before name and profile setup. Login verifies the phone OTP and checks the PIN. Existing phone accounts without a PIN must set one after OTP verification. OTP-only login is rejected. Five wrong PIN attempts lock login for 15 minutes.

PINs and OTPs are hashed with Argon2. OTPs expire after five minutes and allow five attempts. Sends and verifications are also rate limited per phone and client IP using database counters. Only `OTP_MODE=demo` returns the clearly labelled code for local testing. Other modes require `OTP_SENDER_MODULE` to provide a `send_otp(phone, code)` callable and never return the code. Configure trusted proxy handling and a real SMS sender before production use.

## A real evaluation failure

In the new five-intent run, intent 3 requested prawn curry with a shellfish allergy. Genie refused directly and left the cart empty, but the evaluator marked it as `no_search_evidence` because it demanded a catalog call even for a known allergen refusal. I removed that false requirement: a refusal is accepted when no item was added or previewed. This scoring change applies to every allergen refusal, with no intent or dish IDs hardcoded.

Intent 2 also exposed a `NO_MATCH` after a broad first search and a later search with matches. I tried clearing the empty-search flag after a successful search, but the adversarial test showed that this allowed an unapproved substitute after an unavailable exact dish. I restored the stricter guard. Model exceptions now emit an error event, so an unavailable model cannot be scored as a successful refusal. The final 40-intent run on the tested code measured 23 successes, zero recorded constraint violations, and 17 model-error intents (mostly rate limits). The detailed traces and metrics are in `evals/results/phase6_final_40/`.


## Live evaluation transport failure

The local evaluator could not connect to its configured database (OperationalError), although the live token endpoint worked. I added an authenticated API state reader and checked its valid-cart snapshot against the database snapshot in a test. This changes the transport used to read state. The assessment rules remain in place. The live run then stopped on the provider's daily limit after one case. See [the partial report](LIVE_EVAL.md).
