# System Architecture & Verification Runbook

This document covers the technical architecture, orchestration flows, observability wiring, and verification results for Cymbal Travel's Google ADK multi-agent suite.

## Table of Contents

1. [Repository Structure](#repository-structure)
2. [Agent Architectures](#agent-architectures)
   - [a) Travel Scout (`my_google_search_agent`)](#a-travel-scout-my_google_search_agent)
   - [b) Destination Verifier (`geo_validator`)](#b-destination-verifier-geo_validator)
   - [c) Brochure Auditor (`llm_auditor`)](#c-brochure-auditor-llm_auditor)
3. [Observability & Cloud Logging (`callback_logging.py`)](#observability--cloud-logging-callback_loggingpy)
4. [Verification Runbook & Sample Outputs](#verification-runbook--sample-outputs)

---

## Repository Structure

```text
cymbal-travel-adk-agents/
├── .env.example                       # Environment template (GCP project, location, model)
├── .gitignore                         # Excludes .env, __pycache__, *.pyc, .venv, .DS_Store, *.bak, .adk/
├── ARCHITECTURE.md                    # Deep technical documentation & verification runbook
├── README.md                          # High-level project overview & quickstart
├── callback_logging.py                # Shared ADK model callbacks wired to Google Cloud Logging
├── requirements.txt                   # Additional Python package pins
├── my_google_search_agent/            # Travel Scout: single Agent + google_search grounding
│   ├── __init__.py
│   └── agent.py
├── geo_validator/                     # Destination Verifier: InMemoryRunner + Pydantic output_schema
│   ├── __init__.py
│   └── agent.py
├── llm_auditor/                       # Brochure Auditor: SequentialAgent (critic -> reviser)
│   ├── __init__.py
│   ├── agent.py
│   └── sub_agents/
│       ├── __init__.py
│       ├── critic/
│       │   ├── __init__.py
│       │   ├── agent.py
│       │   └── prompt.py
│       └── reviser/
│           ├── __init__.py
│           ├── agent.py
│           └── prompt.py
├── app_agent/                         # Baseline InMemoryRunner starter agent (trivia_agent)
│   ├── __init__.py
│   └── agent.py
└── docs/
    └── images/                        # Execution & editor screenshots referenced below
```

---

## Agent Architectures

### a) Travel Scout (`my_google_search_agent`)

**Purpose:** Answers up-to-date travel queries (such as major seasonal events, festivals, and schedules) by grounding Gemini responses with live Google Search results.

- **Implementation:** [`my_google_search_agent/agent.py`](my_google_search_agent/agent.py)
- **Root Agent Name:** `google_search_agent`
- **Tools:** `[google_search]` (`google.adk.tools.google_search`)
- **Callbacks:** `before_model_callback=log_query_to_model`, `after_model_callback=log_model_response`

```mermaid
flowchart LR
    User["User Query"] -->|"ADK Web / CLI"| Agent["Agent: google_search_agent"]
    Agent -->|"before_model_callback"| LogIn["log_query_to_model (Cloud Logging)"]
    LogIn --> LLM["Gemini 3.8 Flash"]
    LLM -->|"Invokes tool"| Search["Tool: google_search"]
    Search -->|"Live web snippets & grounding metadata"| LLM
    LLM -->|"after_model_callback"| LogOut["log_model_response (Cloud Logging)"]
    LogOut -->|"Grounded travel response"| User
```

![Travel Scout in ADK Web UI](docs/images/travel-scout-web-ui.png)
*Figure 1: Travel Scout (`my_google_search_agent`) executing in the ADK Web UI, showing the `google_search_agent` → `google_search` execution graph and grounded response for 2025 Tokyo events.*

---

### b) Destination Verifier (`geo_validator`)

**Purpose:** Enforces deterministic, machine-readable JSON output for geographic reference checks so downstream travel booking and itinerary services can parse responses without post-processing heuristics.

- **Implementation:** [`geo_validator/agent.py`](geo_validator/agent.py)
- **Runner:** `InMemoryRunner(agent=root_agent, app_name='geo_validator_app')` with async session creation via `runner.session_service.create_session(...)`
- **Schema Enforcement:** `output_schema=CountryCapital` (`pydantic.BaseModel` with `capital: str`)
- **Transfer Guardrails:** `disallow_transfer_to_parent=True` and `disallow_transfer_to_peers=True` isolate the agent so it strictly emits structured output conforming to `CountryCapital` rather than delegating away.
- **Callbacks:** `before_model_callback=log_query_to_model`, `after_model_callback=log_model_response`

```mermaid
sequenceDiagram
    autonumber
    participant Script as "geo_validator/agent.py (asyncio.run)"
    participant Runner as "InMemoryRunner (geo_validator_app)"
    participant Session as "SessionService (user1)"
    participant Agent as "Agent (geo_validator)"
    participant Logging as "Google Cloud Logging"
    participant LLM as "Gemini 3.8 Flash"

    Script->>Runner: Initialize InMemoryRunner(root_agent)
    Script->>Session: create_session(app_name, user_id_1)
    Script->>Runner: run_async(user_id, session_id, Content)
    Runner->>Agent: Dispatch prompt
    Note over Agent: output_schema=CountryCapital<br/>disallow_transfer_to_parent=True<br/>disallow_transfer_to_peers=True
    Agent->>Logging: before_model_callback (log_query_to_model)
    Agent->>LLM: Request constrained to CountryCapital JSON
    LLM-->>Agent: '{"capital":"Paris"}'
    Agent->>Logging: after_model_callback (log_model_response)
    Agent-->>Runner: Event stream with JSON text part
    Runner-->>Script: Print event.content.parts[0].text
    Script->>Logging: cloud_logging_client.close()
```

![Destination Verifier JSON Output](docs/images/geo-validator-json.png)
*Figure 2: Running `python3 geo_validator/agent.py` programmatically via `InMemoryRunner`, emitting schema-validated JSON (`{"capital":"Paris"}`) and flushing pending Cloud Logging entries.*

---

### c) Brochure Auditor (`llm_auditor`)

**Purpose:** Fact-checks draft travel copy and LLM-generated claims against live web sources, then minimally rewrites inaccuracies while preserving the original tone and structure.

- **Root Orchestrator:** [`llm_auditor/agent.py`](llm_auditor/agent.py) defines `SequentialAgent(name='llm_auditor', sub_agents=[critic_agent, reviser_agent])`.
- **Stage 1 — Critic (`critic_agent`):** [`llm_auditor/sub_agents/critic/agent.py`](llm_auditor/sub_agents/critic/agent.py)
  - Extracts individual claims from the input text, evaluates each using `google_search`, and assigns verdicts (`Accurate`, `Inaccurate`, `Disputed`, `Unsupported`, or `Not Applicable`) alongside an overall assessment.
  - Uses `before_model_callback=log_query_to_model` and `after_model_callback=_render_reference`, which extracts `grounding_metadata.grounding_chunks` (`web` or `retrieved_context`) and appends a `Reference:` Markdown link list directly to the response.
- **Stage 2 — Reviser (`reviser_agent`):** [`llm_auditor/sub_agents/reviser/agent.py`](llm_auditor/sub_agents/reviser/agent.py)
  - Consumes the original claim and the Critic's findings in shared conversation context and minimally edits the text according to the verdicts.
  - Instructed to terminate its revision with `---END-OF-EDIT---`; uses `before_model_callback=log_query_to_model` and `after_model_callback=_remove_end_of_edit_mark` to strip the sentinel delimiter cleanly before returning the final text.

```mermaid
flowchart TD
    Input["Draft Travel Claim / Q&A Pair"] --> Seq["SequentialAgent: llm_auditor"]
    Seq -->|"Step 1"| Critic["Agent: critic_agent"]
    Critic -->|"before_model_callback"| LogC["log_query_to_model"]
    Critic <-->|"Fact verification queries"| Search["Tool: google_search"]
    Critic -->|"after_model_callback"| Ref["_render_reference (appends grounding_chunks URLs)"]
    Ref -->|"Findings + Overall Verdict"| Reviser["Agent: reviser_agent"]
    Seq -->|"Step 2"| Reviser
    Reviser -->|"before_model_callback"| LogR["log_query_to_model"]
    Reviser -->|"after_model_callback"| Trim["_remove_end_of_edit_mark (strips ---END-OF-EDIT---)"]
    Trim --> Output["Audited & Minimally Revised Copy"]
```

![Brochure Auditor Agent Structure Graph](docs/images/auditor-graph.png)
*Figure 3: ADK Web UI Agent Structure view showing the `llm_auditor` `SequentialAgent` orchestrating `critic_agent` (with `google_search`) followed by `reviser_agent`.*

---

## Observability & Cloud Logging (`callback_logging.py`)

All agents integrate with [`callback_logging.py`](callback_logging.py) to emit structured audit logs to **Google Cloud Logging** without cluttering core agent definitions:

- **`log_query_to_model(callback_context: CallbackContext, llm_request: LlmRequest)`** (`before_model_callback`):
  - Initializes `google.cloud.logging.Client().setup_logging()`.
  - Inspects `llm_request.contents[-1]`; when the latest turn has `role == 'user'` and text content, logs:
    `[query to <agent_name>]: <last_user_message>`
- **`log_model_response(callback_context: CallbackContext, llm_response: LlmResponse)`** (`after_model_callback`):
  - Initializes `google.cloud.logging.Client().setup_logging()`.
  - Iterates over `llm_response.content.parts` and logs:
    - `[response from <agent_name>]: <part.text>` for generated text parts
    - `[function call from <agent_name>]: <part.function_call.name>` when the model invokes a tool

> **Note on `llm_auditor` callback composition:** Both `critic_agent` and `reviser_agent` attach `log_query_to_model` as `before_model_callback`, while their `after_model_callback` hooks handle response post-processing (`_render_reference` and `_remove_end_of_edit_mark`, respectively). [`llm_auditor/agent.py`](llm_auditor/agent.py) also initializes `google.cloud.logging.Client().setup_logging()` at module startup.

![Callback Logging Implementation](docs/images/callback-logging.png)
*Figure 4: `callback_logging.py` defining `log_query_to_model` and `log_model_response` alongside the workspace module layout.*

---

## Verification Runbook & Sample Outputs

Ensure your virtual environment is active and `.env` is configured from `.env.example` before running the checks below.

### 1. Verify Travel Scout (`my_google_search_agent`)

1. Start the ADK Web UI from the repository root:
   ```bash
   adk web
   ```
2. Select **`my_google_search_agent`** from the agent dropdown.
3. Submit a time-sensitive travel query:
   ```text
   What are some major events in Tokyo in 2025
   ```
4. **Expected Behavior:** The invocation graph shows `google_search_agent` invoking `google_search`, returning grounded 2025 events (e.g., *World Athletics Championships Tokyo 25*, *Tokyo Marathon 2025*, *Kanda Matsuri*, *Sanja Matsuri*) with grounding citations.

---

### 2. Verify Destination Verifier (`geo_validator`)

1. Confirm `geo_validator/.env` exists (copied from `.env.example` with your `GOOGLE_CLOUD_PROJECT` and `MODEL=gemini-3.8-flash`).
2. Run the standalone runner:
   ```bash
   python3 geo_validator/agent.py
   ```
3. **Observed Sample Output:**
   ```text
   ** User says: {'parts': [{'text': 'What is the capital of France?'}], 'role': 'user'}
   ** geo_validator: {"capital":"Paris"}
   Waiting up to 5 seconds.
   Sent all pending logs.
   ```

---

### 3. Verify Brochure Auditor (`llm_auditor`)

1. Launch the ADK Web UI (or CLI via `adk run llm_auditor`):
   ```bash
   adk web
   ```
2. Select **`llm_auditor`** and submit a factually flawed travel claim:
   ```text
   Double check this: You can take a direct train from Hawaii to Japan.
   ```
3. **Observed Pipeline Execution:**
   - **Step 1 (`critic_agent`):** Extracts Claim 1 (*"You can take a direct train from Hawaii to Japan."*), executes Google Search queries (`train between hawaii and japan`, `distance hawaii to japan`), assigns **Overall Verdict: Inaccurate**, and appends clickable grounding references (`simify.com`, `mundotrip.com`, `rome2rio.com`) via `_render_reference`.
   - **Step 2 (`reviser_agent`):** Minimally revises the claim to **`You cannot take a direct train from Hawaii to Japan.`** and strips the trailing `---END-OF-EDIT---` marker via `_remove_end_of_edit_mark`.

![Brochure Auditor Critic Step](docs/images/auditor-critic-step.png)
*Figure 5: `critic_agent` active in the ADK Web UI, breaking down Claim 1, verifying geographic evidence, and issuing `Overall Verdict: Inaccurate`.*

![Brochure Auditor Reviser Step](docs/images/auditor-reviser-step.png)
*Figure 6: `reviser_agent` completing the `SequentialAgent` pipeline with grounded search sources and the clean final correction: `"You cannot take a direct train from Hawaii to Japan."`*
