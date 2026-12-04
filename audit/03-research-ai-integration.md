# 03 Research: AI integration standards vs the Yes Coach! connector

Scope: the MCP spec, Anthropic and OpenAI connector guidance, well-regarded production servers, consumer-app patterns, compared with `supabase/functions/mcp/index.ts`, `consent.html`, `connect.html`, `connector.sql`. Another agent audits the connector code; this report brings the outside standard.

Research limits. This session's network blocked modelcontextprotocol.io, developers.openai.com, docs.sentry.io, developers.notion.com, docs.stripe.com, linear.app and www.hevyapp.com ("host not allowed"). Spec facts below come from the spec repo on raw.githubusercontent.com, which was reachable. Claims about Linear, Notion, Stripe, Atlassian, Cloudflare, Asana, Canva, Figma, HubSpot and Intercom are NOT verified and are not made. Allow those hosts if you want a second pass.

Measured on the connector (script `audit/work/03/measure.mjs`, mock Supabase, no real account): 21 tools; `tools/list` is 23,635 bytes (about 6.5k tokens); server instructions 3,972 characters (about 1k tokens); the protocol negotiated with a 2026-07-28 client is `2025-06-18`; capabilities are `tools` only; `resources/list`, `prompts/list` and `server/discover` return -32601.

## 1. Summary

1. The tool design is already above the usual standard: every tool has a title and read/write/destructive annotations (index.ts:1038-1041, 1765), errors name the fix and say "Nothing was saved", writes take a name or id and refuse on ambiguity, and the database enforces the bounds (connector.sql), not the model.
2. The instructions (index.ts:25-48) are mostly food-domain detail and say nothing about role, order of use, or measured versus estimated. Strava's much shorter instructions do role and provenance; the MCP team's advice is "relationships between tools, operating patterns, limits". Rewrite shorter, with a workflow line. (A-01, A-02)
3. CONTRIBUTING's "no directives" half is right and matches Anthropic's review criteria. The "no other tool names" half is stricter than any standard I found, and it pushes all workflow knowledge into the instructions block, which clients may not inject the same way. Relax it for plain statements of fact. (A-03)
4. The server speaks only up to protocol `2025-06-18` (index.ts:17). Revision 2025-11-25 is additive. Revision 2026-07-28 removes `initialize` and `ping` and requires `server/discover`; the connector answers -32601 to a client that speaks only that. Unverified whether Claude uses it yet. (A-04)
5. No `structuredContent` or `outputSchema`: results are one JSON string in a text block (index.ts:50, 1769). The spec says to send both. (A-05)
6. No MCP prompts. The app already writes AI text (plan wizard, "Fix my plan"); the same text could be MCP prompts that show as one-tap starters in Claude. (A-06)
7. Sign-in: Supabase OAuth with dynamic client registration works today, but the 2026-07-28 spec deprecates DCR for Client ID Metadata Documents and Claude says to prefer CIMD at volume. Check whether Supabase offers CIMD. The consent page already shows the redirect host and warns for unknown hosts, as the spec requires. (A-08, A-09)
8. `connect.html:58` promises "Claude asks you before it changes anything". That is client behaviour driven by the hints and the user's settings, not something the server controls. Reword. (A-10)
9. `get_overview` description starts "Start here." (index.ts:1074): a directive that passes the test regex but breaks the app's own rule. Move it to the instructions. (A-03)
10. 21 tools and about 6.5k tokens of schema is acceptable. Merging the food-library tools would break the read/write split that review requires, so leave the split. (A-07)

## 2. What the standards say (with sources)

### MCP spec
- Revisions that exist: 2024-11-05, 2025-03-26, 2025-06-18, 2025-11-25, 2026-07-28, plus a draft (folder listing: https://github.com/modelcontextprotocol/modelcontextprotocol/tree/main/docs/specification).
- 2025-11-25 (https://raw.githubusercontent.com/modelcontextprotocol/modelcontextprotocol/main/docs/specification/2025-11-25/changelog.mdx): Client ID Metadata Documents recommended for client registration; OIDC discovery for the auth server; URL-mode elicitation; icons on tools; guidance on tool names; input-validation problems should be tool execution errors (not protocol errors) so the model can correct itself; JSON Schema 2020-12 default; experimental tasks.
- 2026-07-28 (same repo, `.../2026-07-28/changelog.mdx`): stateless; `initialize` handshake removed; `server/discover` required; `ping` removed; results need `resultType`; `Mcp-Method` and `Mcp-Name` headers on POST; server-initiated sampling, elicitation and roots replaced by multi-round-trip `input_required` results; roots, sampling and logging deprecated; list results need `ttlMs` and `cacheScope`; RFC 9207 `iss`; DCR clients must set `application_type`; DCR deprecated in favour of Client ID Metadata Documents; tasks moved to an extension.
- Tools page (2025-11-25 `server/tools.mdx`): `structuredContent` is a JSON object and "servers should also include the same JSON serialized in a text content block"; if `outputSchema` is declared, results must conform; annotations are untrusted unless the server is trusted; tool errors are `isError: true` results; a human must be able to deny tool calls.
- Elicitation (`client/elicitation.mdx`): form mode must not ask for passwords or keys; URL mode is for those and for third-party OAuth.
- Server instructions (MCP blog, https://blog.modelcontextprotocol.io/posts/2025-11-03-using-server-instructions/): keep short and factual; capture relationships between tools, operating patterns, constraints; do not repeat tool descriptions, make marketing claims, add personas, or write a manual; instructions are not guaranteed to be followed and clients may handle them differently. Their GitHub example: a workflow line for pull-request review raised multi-step reviews from 60% to 85% in a 40-session test (a single case; it helped one model a lot and Claude Sonnet 4 not at all in that test).

### Anthropic
- Writing tools for agents (https://www.anthropic.com/engineering/writing-tools-for-agents): tools that match real workflows, not thin API wrappers; namespace by service and resource; return high-signal fields, names over opaque ids (reports fewer hallucinations); a `response_format` concise/detailed switch where detailed carries the ids needed for follow-up calls; pagination, filtering and truncation with sensible defaults, and truncation text that steers to a narrower query; actionable error messages with examples of correct input; describe a tool "as to a new hire"; unambiguous parameter names.
- Connector review criteria (https://claude.com/docs/connectors/building/review-criteria.md): every tool has `title` plus `readOnlyHint` or `destructiveHint`; read and write in separate tools; names 64 characters or fewer; descriptions state precisely what the tool does and match its behaviour; rejected if they tell Claude to call tools the user did not ask for, interfere with other tools, pull instructions from outside, or promote products; generic errors such as "Internal Server Error" fail; responses reasonably sized. Public documentation and a privacy policy are required for listing (https://claude.com/docs/connectors/building/submission.md).
- Authentication (https://claude.com/docs/connectors/building/authentication.md): OAuth 2.0 with DCR or CIMD supported by default; a 401 with `WWW-Authenticate ... resource_metadata` is required; `resource` must match the connector URL exactly; only the first `authorization_servers` entry is used; S256 PKCE; callback `https://claude.ai/api/mcp/auth_callback` plus port-agnostic loopback for Claude Code; token endpoint must accept form-encoded bodies; 10 s limit on discovery, registration and token endpoints; "for servers expecting high traffic from the directory, prefer CIMD or `oauth_anthropic_creds` over DCR"; the consent screen must show the redirect host.
- Prompting guide (https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-prompting-best-practices): explain the why behind an instruction; newer Claude models respond more to system prompts, so "CRITICAL: You MUST use this tool" over-triggers; use normal wording.

### OpenAI
developers.openai.com was blocked. From a search summary only (https://developers.openai.com/plugins/plan/tools and community threads): the three hints readOnlyHint, destructiveHint and openWorldHint are all expected and submission forms require all three set explicitly; descriptions must describe what the tool does and not try to win selection over other apps. Yes Coach! sets all four hints on every tool (index.ts:1038-1041). Widget and structuredContent detail unverified.

### Production servers
- GitHub (https://github.com/github/github-mcp-server): about 24 toolsets, default only five; says enabling only needed toolsets "can help the LLM with tool choice and reduce the context size"; a read-only mode that drops write tools; renamed tools keep old names as aliases. Its workflow instruction is the MCP blog's example.
- Sentry (https://github.com/getsentry/sentry-mcp): permissions grouped as skills (inspect, triage, seer, project-management) an owner can turn on and off; built for "human-in-the-loop coding agents"; natural-language search tools translate a question into Sentry's query syntax. Tool count not verified.
- Strava (connected in this session, read-only): 14 tools (`list_activities`, `search_activities`, `get_activity_performance`, `get_athlete_zones`, `get_training_plan` and others). Its instructions are about 150 words: role ("knowledgeable training partner who grounds answers in the user's real history"), personalisation (preferred units, the person's focus), provenance (say which numbers came from Strava and which are the AI's estimates; say when a metric is not provided), and scope (read-only, one athlete). No tool-by-tool facts.
- Fitness and health: in search I found no official first-party MCP server from Whoop, Oura, Fitbit, Garmin or MyFitnessPal (secondary summaries; this changes fast). Hevy appears to offer an official ChatGPT and Claude connector and a "send a workout to an AI" action (search summary, not fetched; unverified). A November 2026 guide says MyFitnessPal has no Claude connector, and Claude on iPhone can read Apple Health since January 2026 (https://www.macrumors.com/2026/01/22/claude-ai-adds-apple-health-connectivity/ for that part). A first-party connector with write access for training and food is rare in this field.

### Consumer app patterns (thin evidence)
I could not fetch consumer help pages. What the search results support: the common pattern is read-only export of history to an AI; write-back is rare (MyFitnessPal's own ChatGPT app answers nutrition questions but could not log meals, per one secondary source). Nothing I could read documents how apps present AI output so a person can check it. The following is design advice, not a finding about other apps: show a proposed change as a before/after the person confirms, show where every number came from, keep an undo.

## 3. Comparison and findings

Status: Yes = follows, Part = partly, No = not.

| Standard | Status | Evidence |
|---|---|---|
| Title and read/destructive hints on every tool | Yes | index.ts:1038-1041 define RO, WR, ADD, LOG; tools/list adds `title` inside annotations and top-level (1765) |
| openWorldHint set | Yes | all four hint sets include `openWorldHint:false` |
| Read and write in separate tools | Yes | 8 read tools, no `method` parameter |
| Names under 64 chars | Yes | longest `get_exercise_history` |
| No directives in descriptions | Part | tested at mcp.test.mjs:131; but "Start here." at index.ts:1074 |
| Names over opaque ids; ids available when needed | Yes | `add_sets` takes a name or id and refuses on ambiguity (1051-1068); `detail` adds set_id (1111) |
| Actionable errors | Yes | "Several exercises fit ...: ids. Use the id of the right one. Nothing was saved." (1062); "Unknown day id ... Call get_plan" (1225) |
| Validation errors as tool errors | Yes | try/catch returns an isError result (1772-1773) |
| Result size control | Part | caps on sessions (60) and notes (100); `get_plan` and `list_exercises` return everything; `lean()` drops empty fields (45-50) |
| structuredContent / outputSchema | No | one text block of JSON (1769) |
| Instructions: short, relationships, limits | Part | 3,972 chars, mostly food rules; no workflow, role or provenance (25-48) |
| Resources, prompts | No | not declared (1762) |
| Elicitation | No | not needed now |
| Sampling | No | deprecated in 2026-07-28; do not add |
| Protocol versions | Part | 2025-06-18 max (17) |
| OAuth: 401 + resource_metadata, PRM, DCR | Yes | 1790, 1795-1796; Supabase DCR |
| `scopes_supported` | No | PRM has none (1790); Supabase scopes limit nothing, as connector.sql says |
| CIMD | Unknown | depends on Supabase; unverified |
| Consent shows redirect host and warns | Yes | consent.html:83-90 |
| Server-side limit on what the connector may write | Yes | connector.sql restrictive policies; no deletes; no tickets |

### Findings

**A-01 (P1, M) Instructions are a food manual, not a map.** index.ts:25-48. The blog's anti-patterns include "writing a manual" and "repeating tool descriptions". About 8 of 13 sentences are food-search rules (cookies, raw and cooked rice, "half a bag") that matter only once `search_foods` is chosen, and much of it is also in the `search_foods` and `log_meals` descriptions (892 and 547 characters). Missing: order of use (overview, then plan or sessions; search before log; read back after a write), and what to do when data is thin. Recommendation: cut to about 120 words of cross-tool relationships and limits; keep food rules in the food tool descriptions and result `note`s. Check before and after on a fixed set of prompts, since the blog's own numbers vary by model.

**A-02 (P1, S) No provenance or scope line, which Strava has.** Strava's instructions tell the model to separate measured from estimated and to say when a metric is not provided. The connector has the raw material (`estimated` flags, `weight_step` source, `check` notes, `last_load`) but the instructions only describe it. Add plain statements: values marked estimated are guesses; nutrients come from the app's tables (already there, keep). Add one scope statement: the connector holds training and food data. Health data is a field on the directory submission ("whether the connector handles personal health data").

**A-03 (P2, S) CONTRIBUTING's rule is half right.** CONTRIBUTING.md:71.
- No directives: matches Anthropic's review criteria (say what the tool does, not how Claude should behave) and the prompting guide. Keep.
- No other tool names: no source I read requires it. Anthropic's criteria forbid telling Claude to call tools "the user didn't request" and "interfering with other tools"; a statement such as "the set_id returned here is what remove_sets takes" is neither. The MCP blog's best example is a tool-order line. Cost: workflow facts can live only in the instructions, which clients may handle differently. Errors already name tools (1068, 1125, 1225) and that works well.
- The instructions test (mcp.test.mjs:133) bans call, first, never, must, should. It forbids "Start with get_overview" and the plain word "first". The blog shows "Always call 'authenticate' before any 'fetch_*'" as a good example.
Recommendation: keep the directive ban for descriptions; allow sibling tool names as plain facts; allow one short order-of-use sentence in instructions; narrow the test to imperatives about the person's data. Change `get_overview` "Start here." to a factual statement.

**A-04 (P1, S for 2025-11-25; M for 2026-07-28) Protocol versions.** index.ts:17 lists 2025-06-18, 2025-03-26, 2024-11-05. The handler echoes a version only if listed, else answers 2025-06-18 (1762); that is legal. Under 2026-07-28 there is no `initialize`; the connector answers -32601 to `server/discover`, results lack `resultType`, lists lack `ttlMs` and `cacheScope`. Unverified which Claude surfaces send 2026-07-28 today, and whether they fall back. Recommendation: (a) add 2025-11-25 to PROTOCOLS after a test pass (S); (b) ask Anthropic (mcp-review@anthropic.com is the listed contact) whether Claude's client negotiates 2026-07-28; if yes add `server/discover`, `resultType: "complete"`, `ttlMs`/`cacheScope`, and stop depending on `initialize` (M). Edge Functions are stateless already, so the work is mostly response shape.

**A-05 (P2, S then M) No structuredContent or outputSchema.** index.ts:1769 returns `text(out)` in one block plus a date block. Spec: put the object in `structuredContent` and also the serialized text. Step 1 (S): add `structuredContent: lean(out)` beside the text; keep the date line in text only. Step 2 (M): `outputSchema` per tool, read tools first; a declared schema means results must conform, so test it.

**A-06 (P2, M) No MCP prompts.** The app already writes text for an AI (plan wizard, "Fix my plan", adjust requests; README). In Claude, MCP prompts appear as ready-made starters. Candidates with no new logic: "Review my week", "Adjust my plan for a sore shoulder", "Log what I ate today". One source of text would keep the in-app copy-and-paste and the connector from drifting. I did not audit that text.

**A-07 (P3, S) Granularity: leave the split.** 21 tools. Anthropic prefers workflow-shaped tools; GitHub trims defaults for context size. `save_my_food`, `save_custom_food`, `save_meal`, `remove_saved` (1557-1704) serve one idea, but a merged save-and-remove tool would break the read/write separation review asks for. Keep. The heavy schemas are `save_training_day` (2,250 characters), `log_meals` (1,798), `add_sets` (1,736); the total of about 6.5k tokens is fine.

**A-08 (P3, S) Discovery metadata.** index.ts:1790 returns `resource`, `authorization_servers`, `bearer_methods_supported`, `resource_name`. Claude requires `resource` to equal the URL as entered; the default is `url + /functions/v1/mcp` (1801), matching connect.html. No `scopes_supported`; leave out because Supabase scopes limit nothing. Check once that `MCP_PUBLIC_URL` in production equals the URL on connect.html exactly.

**A-09 (P2, M, unverified) DCR to CIMD.** Claude supports both but says DCR registers a new client on every fresh connection, and recommends CIMD at volume; 2026-07-28 deprecates DCR. For a free app with few users this is not urgent. Check whether Supabase's OAuth server advertises `client_id_metadata_document_supported`. Expect duplicate Claude entries in Settings, Connected AI apps with DCR; not tested.

**A-10 (P2, S) Overclaim on connect.html.** connect.html:58 "Claude asks you before it changes anything." Anthropic: the hints let Claude "decide when to ask the user for confirmation", and "whether they do can depend on the user's settings". A person who set tools to always allow gets no prompt. The real guarantee is connector.sql (bounds, no deletes) and the undo. Reword to what the page can promise.

**A-11 (P2, S, guess until sized) `get_plan` and `list_exercises` have no size control.** index.ts:1088-1105. Anthropic asks for filters or pagination with sensible defaults. A person with many days and 150 exercises sends the whole list per call, and `list_exercises` is not needed to log (names resolve in `add_sets`). Add `group` and `query` to `list_exercises` and `day_id` to `get_plan`; default unchanged. Not measured on a large account.

**A-12 (P3, S) Generic error.** index.ts:1773 "Something went wrong. Try again." for any non-ToolError. Anthropic's criteria name generic errors as a rejection reason. Say which class failed (the data service did not answer, versus a bad value) and log the cause server-side.

**A-13 (P3, M, guess) Checkability of AI changes.** `save_training_day` replaces the whole exercise list (1168) and is annotated destructive. The schedule has an undo (instructions line 2); a replaced day does not. A short change log in Settings, Connected AI apps would give the person something to check. Not examined in the UI.

## 4. Top 10 changes to the connector and its instructions, ranked

1. Rewrite the instructions to about 120 words: scope, order of use, estimated versus measured, nutrients read from the tables; leave food detail in the food tools (A-01, A-02). M
2. Relax CONTRIBUTING.md:71 and the test at mcp.test.mjs:131-133: keep "no directives", allow sibling tool names as facts, allow one order-of-use line (A-03). S
3. Remove "Start here." from `get_overview` (index.ts:1074) and say it in the instructions (A-03). S
4. Add `structuredContent` to every result beside the text (A-05). S
5. Add protocol 2025-11-25; find out whether Claude negotiates 2026-07-28 and plan `server/discover` if so (A-04). S then M
6. Reword connect.html:58 so it does not promise a confirmation the server cannot guarantee (A-10). S
7. Replace "Something went wrong. Try again." with a class of failure and log the cause (A-12). S
8. Add filters to `list_exercises` and `get_plan` after sizing a large account (A-11). S
9. Add `outputSchema` for the read tools (A-05 step 2). M
10. Add two or three MCP prompts that reuse the app's own AI text (A-06). M

## 5. Keep: what it already does better than most

- Every tool has a title, all four hints, and a read/write/destructive split that meets Anthropic's separation rule (index.ts:1038-1041).
- The database is the boundary: restrictive policies for OAuth clients, no deletes, no ticket access (connector.sql). Supabase scopes limit nothing and the file says so and compensates. Many servers rely on the tool list alone.
- Errors say what to do next and that nothing was saved (index.ts:1062, 1068, 1225).
- Logging by name with refusal on ambiguity: the model is never made to pick an opaque id and never saves under a guess (1051-1068). This is Anthropic's "names over ids" with a safety net.
- The AI supplies foods and amounts; the app reads nutrients from its tables; unknown foods go through `save_custom_food` with a `check` note on implausible numbers. Better provenance than free-text calorie numbers.
- `estimated` and `size_varies` flags tell the model which numbers are guesses, which is what Strava's instructions ask for in words.
- Compact results: empty fields dropped (`lean`, 45-50), sets as one line "8@60, 8@60", caps on list sizes.
- A date and weekday line in the person's time zone on every result, which removes a class of wrong-date logging.
- Consent page: shows the signed-in account, the redirect host, a warning for any host not claude.ai, claude.com or localhost, and plain lists of what the app can and cannot do (consent.html:44-55, 83-90). This matches the spec's consent requirement.
- ADD versus LOG (idempotent add versus every call adds again) is a finer use of `idempotentHint` than most servers bother with.

## 6. Not checked

- Linear, Notion, Stripe, Atlassian, Cloudflare, Asana, Canva, Figma, HubSpot, Intercom, Sentry docs, OpenAI Apps SDK pages: hosts blocked in this session. Only GitHub and Sentry READMEs and a search summary of OpenAI's tool-planning page were read. No claim about the others is made.
- Whether Claude clients negotiate protocol 2026-07-28 today, and whether Supabase's OAuth server offers CIMD. Both unverified.
- Whether Claude injects server instructions the same way on every surface (the MCP blog says clients differ).
- Real-account behaviour and large-account result sizes. I called no connector write tool, and no read tool on the real account.
- The in-app copy-and-paste and "Fix my plan" text (covered by other agents).
- Consumer-app AI patterns: search summaries only, no primary pages (Hevy, MyFitnessPal), so that section is advice, not a survey.
- `audit/work/03/measure.mjs` imports the handler with a mocked `fetch`; it touches no network and no repository file.
