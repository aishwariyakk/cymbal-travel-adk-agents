# Cymbal Travel — Google ADK Multi-Agent Suite

Cymbal Travel's multi-agent system built with the **Google Agent Development Kit (ADK)** and **Gemini 3.8 Flash**. The suite demonstrates three production-oriented ADK patterns—real-time Google Search grounding, strict Pydantic structured output via `InMemoryRunner`, and a sequential fact-checking/revision pipeline—complete with centralized Google Cloud Logging callbacks.

## Agent Suite Overview

| Agent Directory | Travel Persona | Core ADK Pattern | Execution Mode |
| :--- | :--- | :--- | :--- |
| [`my_google_search_agent/`](my_google_search_agent/agent.py) | **Travel Scout** (`google_search_agent`) | Single `Agent` with `google_search` tool & live web grounding | Interactive (`adk web` / `adk run`) |
| [`geo_validator/`](geo_validator/agent.py) | **Destination Verifier** (`geo_validator`) | Programmatic `InMemoryRunner` + `output_schema=CountryCapital` (`disallow_transfer_to_parent=True`, `disallow_transfer_to_peers=True`) | Standalone Python (`python3 geo_validator/agent.py`) |
| [`llm_auditor/`](llm_auditor/agent.py) | **Brochure Auditor** (`llm_auditor`) | `SequentialAgent` pipeline (`critic_agent` with `google_search` → `reviser_agent`) | Interactive (`adk web` / `adk run`) |

> **Supporting modules:** [`callback_logging.py`](callback_logging.py) provides shared `before_model_callback` and `after_model_callback` hooks for Google Cloud Logging, and [`app_agent/`](app_agent/agent.py) provides a baseline `InMemoryRunner` starter template (`trivia_agent`).

## Tech Stack

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Google ADK](https://img.shields.io/badge/Google-ADK-4285F4?logo=google&logoColor=white)
![Gemini 3.8 Flash](https://img.shields.io/badge/Model-Gemini%203.8%20Flash-8E75B2?logo=googlegemini&logoColor=white)
![Pydantic](https://img.shields.io/badge/Schema-Pydantic-E92063?logo=pydantic&logoColor=white)
![Google Search Grounding](https://img.shields.io/badge/Tool-Google%20Search%20Grounding-34A853?logo=google&logoColor=white)
![Google Cloud Logging](https://img.shields.io/badge/Observability-Cloud%20Logging-4285F4?logo=googlecloud&logoColor=white)

- **Python 3.10+** (`asyncio` runtime)
- **Google Agent Development Kit (`google-adk`)** (`Agent`, `SequentialAgent`, `InMemoryRunner`, `google_search`)
- **Gemini 3.8 Flash** (`gemini-3.8-flash`)
- **Pydantic** (`BaseModel` schema enforcement)
- **Google Search Grounding** (live web search & `grounding_metadata` citations)
- **Google Cloud Logging** (`google-cloud-logging` via ADK model callbacks)

## Quickstart

### 1. Prerequisites

- Python **3.10+**
- A Google Cloud project with Vertex AI / Gemini access and Cloud Logging enabled
- Authenticated Google Cloud credentials (e.g., `gcloud auth application-default login` or Cloud Shell)

### 2. Virtual Environment & Dependencies

```bash
python3 -m venv .venv
source .venv/bin/activate   # On Windows: .venv\Scripts\activate

pip install google-adk google-cloud-logging python-dotenv pydantic
pip install -r requirements.txt
```

### 3. Environment Configuration

Copy `.env.example` to `.env` at the repository root (and inside the target agent directory—such as `my_google_search_agent/.env`, `geo_validator/.env`, or `llm_auditor/.env`—when running individual agents or `adk` CLI commands that load directory-scoped `.env` files):

```bash
cp .env.example .env
# Example: also place a copy where geo_validator/agent.py loads its local .env
cp .env.example geo_validator/.env
```

Update the placeholder values in `.env`:

```ini
GOOGLE_GENAI_USE_ENTERPRISE=true
GOOGLE_CLOUD_PROJECT=your-gcp-project-id
GOOGLE_CLOUD_LOCATION=global
MODEL=gemini-3.8-flash
```

### 4. Run the Agents

**Option A — ADK Web UI** (launches interactive dev UI for `my_google_search_agent` and `llm_auditor`):

```bash
adk web
```

**Option B — ADK CLI** (run a specific agent directly in the terminal):

```bash
adk run my_google_search_agent
adk run llm_auditor
```

**Option C — Standalone Programmatic Runner** (`geo_validator`):

```bash
python3 geo_validator/agent.py
```

## Architecture & Documentation

For the full system design, Mermaid sequence/flow diagrams for all three agents, Google Cloud Logging observability details, step-by-step verification runbook, and execution screenshots, see **[ARCHITECTURE.md](ARCHITECTURE.md)**.
