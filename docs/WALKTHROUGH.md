# Twiggy Genie walkthrough

## Why does confirmation live in code?

The model can suggest food, but it never receives `place_order`. The graph stores the server-issued preview ID and only a deterministic, separate `yes` message can consume it. A total above Rs. 2000 needs another separate yes.

## When does Genie ask instead of act?

It acts when a dish or cart reference is grounded by search/menu results. It asks exactly one question when there is no food signal or an unresolvable reference. If a dish is already in the cart, it reports the quantity and asks whether to change it before mutating the cart.

## How are dataset injections handled?

Descriptions are removed during seeding and never returned by catalog/MCP tools or inserted into the model prompt. Tool arguments are validated and every cart/order/profile operation is scoped to the bearer-token user.

## Phone authentication

The web flow is phone -> OTP -> six-digit PIN; signup then collects name and preferences. OTPs are hashed, expire in five minutes, allow five attempts, and use a resend cooldown. `DEMO_OTP` shows the code in the UI for local testing. A production sender must replace that seam.

## A real evaluation failure

In the Phase 6 five-intent run, intent 2 returned the model's temporary-unavailable response and prepared no cart, so the evaluator recorded `no_order_prepared_despite_matches` rather than calling it a pass. The fix was operational rather than intent-specific: keep the cart intact on model/provider errors, add a delay between free-tier calls, and report the unavailable case honestly instead of fabricating a result. The evaluator continues through the remaining intents and preserves the failure in its JSON/Markdown output.
