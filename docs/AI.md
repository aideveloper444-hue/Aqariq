# AI analyst: design, configuration and evaluation

## Pipeline

```
User → /ai/chat → quota check → Claude (Messages API, tool use)
                                   │  intent detection + tool selection
                                   ▼
             read-only tools (validated input, capped output, sources attached)
             search_properties · get_property_details · compare_properties · list_areas
             get_area_insights · calculate_investment · search_market_reports · get_developer
                                   │
                                   ▼
             Claude composes the answer → stored with sources, property IDs, tool calls, tokens, latency
```

Code: `backend/app/services/ai/assistant.py` (loop, system prompt) and `tools.py` (tools).

- Model: `claude-opus-5-5`, adaptive thinking, effort `medium` by default (both editable in Admin → AI configuration).
- Server-side refusal fallback is enabled (`fallbacks: "default"`, beta `server-side-fallback-2026-07-01`): if the primary
  model declines on a safety classifier, the API retries on a fallback model in the same call. Remove it in
  `assistant.py` if you don't want it.
- Prompt caching (`cache_control`) is on; the system prompt and tool list are stable, so repeat turns are cheaper.
- Errors (rate limit, API error, network) map to a user-facing 503. Refusals are stored with `status=refused`.

## Grounding rules (system prompt)

The model must ground every figure in tool output from the current conversation, use the calculator for all returns,
only name listings the tools returned, label verified, estimated and historical figures, never forecast or guarantee
returns, and state missing or demo data. Admins can **append** guidance; they cannot remove these rules.

## RAG approach

Retrieval goes through structured tools over PostgreSQL (listings, area metric time series, rental evidence,
developers, published reports) rather than embedding search. Every number then carries its source and date, which
vector chunks do not provide reliably. `search_market_reports` does keyword retrieval over report text. To add
semantic search over long-form research, add a `pgvector` column on `market_reports` with an embedding provider, and
expose it as another tool that returns source references in the same format.

## Monitoring & evaluation

Admin → AI performance shows answers, the share with sources, latency, token usage, tool usage, status breakdown,
thumbs feedback, and a flagged-answers queue (negative feedback or non-OK status). Users can report an answer, which
creates a support ticket linked to the message.

Before launch, build an evaluation set (recommended 100+ questions across search, area analysis, comparisons,
calculations, off-topic and adversarial prompts) and score answers for grounding (every figure traceable to a tool
result), calculation correctness and refusal behaviour. Run it whenever the model, effort or prompt changes.

## Future enhancements in the brief

Predictive rent/price models, anomaly detection, multilingual answers and voice input are not implemented. Predictions
must be validated on held-out data and shown with uncertainty before exposure to users.
