# AI Transformation in LATAM — Google ADK Multi-Agent Podcast Studio

A production-grade, **strictly synthetic** multi-agent system built with the **Google Agent Development Kit (ADK)** that plans, scripts, illustrates, self-evaluates, synthesizes audio for, and publishes a biweekly executive podcast on **"AI Transformation in LATAM"**.

> **Public-Repo Safety Notice:** All episodes, companies (`AndesRetail`, `SolFin`), calendar entries, cover artwork, and audio tracks are 100% synthetic/illustrative. Zero internal data, private URLs, or hardcoded API keys exist in this repository.

---

## Multi-Agent Architecture

![Google ADK Agent Hierarchy](docs/agent_hierarchy.png)

```mermaid
flowchart TD
    U[Producer / User Prompt] --> P[podcast_production_pipeline<br/>ADK SequentialAgent]
    P --> A1[1. calendar_planner_agent<br/>Gemini 2.5 Pro]
    A1 -->|26 biweekly episodes| A2[2. scriptwriter_agent<br/>Gemini 2.5 Pro]
    A2 -->|15-min scripts: Ep 1 & 2 ONLY| PAR[3. creative_and_qa_stage<br/>ADK ParallelAgent]
    PAR --> A3[3a. cover_art_agent<br/>Gemini 2.5 Flash + Imagen 3 / PIL]
    PAR --> A4[3b. editorial_self_eval_agent<br/>Gemini 2.5 Flash]
    A3 --> A5[4. producer_publisher_agent<br/>Gemini 2.5 Flash]
    A4 --> A5
    A5 -->|TTS / PCM WAV| HITL{Human-in-the-Loop<br/>ToolContext.request_confirmation}
    HITL -->|Approved| WEB[Podcast Web Portal<br/>site/index.html + site/data/episodes.json]

    subgraph Cross-Cutting ADK App Layer
      G[PodcastPolicyGuardrailPlugin<br/>Prompt Safety + 2-Ep Cap]
      O[IntentOutcomeObservabilityPlugin<br/>Structlog JSON + OTel + PII Redactor]
      M[EventsCompactionConfig + SQLite Vector Memory<br/>+ AsyncMemoryPlugin]
    end
```

### Deliverables Generated in This Repo
- **Full 1-Year Biweekly Calendar (`site/data/calendar.json`)**: 26 episodes across 52 weeks covering Mexico, Brazil, Colombia, Chile, Argentina, Peru, Uruguay, Costa Rica, Panama, and Pan-LATAM.
- **Strictly 2 Full Episodes Produced (`MAX_EPISODES_TO_GENERATE=2`)**:
  - **Episode 01**: *Del Piloto a Producción: Por Qué el 70% de los Proyectos de IA en LATAM se Estancan* ([script](site/scripts/episode_01.md), [cover](site/assets/images/episode_01_cover.png), [audio](site/assets/audio/episode_01.wav))
  - **Episode 02**: *Banca y FinTech en Tiempo Real: Agentes de IA para Crédito Inclusivo y Prevención de Fraude* ([script](site/scripts/episode_02.md), [cover](site/assets/images/episode_02_cover.png), [audio](site/assets/audio/episode_02.wav))
- **Interactive Podcast Web Portal (`site/index.html`)**: Displays published episodes, playable HTML5 audio, cover art + color palette, Spanish graphic descriptions (*Descripción Gráfica*), expandable 15-minute scripts, editorial self-eval scores, and the searchable 26-episode annual calendar.

---

## AgentOps Assessment Rubric Compliance Matrix (95 / 95)

| Category | Criterion | Implementation Evidence |
| --- | --- | --- |
| **1. Tool & Interface Design** | Comprehensive Tool Docstrings | Google-style docstrings on every tool in `podcast_swarm/tools/*.py` |
| | Descriptive Naming | `save_biweekly_podcast_calendar`, `load_podcast_calendar_episode`, `save_fifteen_minute_podcast_script`, `evaluate_podcast_script_quality`, `generate_episode_cover_artwork`, `synthesize_podcast_episode_audio`, `request_human_publish_approval`, `publish_podcast_portal_episode` |
| | Explicit JSON Schemas | Strict Pydantic v2 models (`ConfigDict(extra="forbid")`) in `podcast_swarm/schemas.py` |
| | Guided Error Handling | `ToolErrorResponse` with `error_code`, `message`, `recovery_instructions`, `retryable` |
| **2. Context & Memory** | Robust System Instructions | Shared Constitution + per-agent instructions in `podcast_swarm/prompts.py` |
| | History Compaction | Native ADK `EventsCompactionConfig` + token-budget compactor in `podcast_swarm/memory/compaction.py` |
| | Persistent Session State | ADK `DatabaseSessionService` (`podcast_swarm/agent.py`) + SQLite semantic vector store (`podcast_swarm/memory/vector_memory_store.py`) |
| | Async Memory Operations | Background `asyncio.create_task` consolidator & `AsyncMemoryPlugin` (`podcast_swarm/memory/async_memory.py`) |
| **3. Orchestration & Logic** | Multi-Agent Patterns | ADK `SequentialAgent` + `ParallelAgent` + 5 specialized `LlmAgent`s (`podcast_swarm/agent.py`) |
| | Strategic Model Routing | `select_model_for_task()` routes Gemini 2.5 Pro for planning/scripting and Gemini 2.5 Flash for art direction, eval, and publishing (`podcast_swarm/config.py`) |
| | Guardrails & Policy Plugins | `PodcastPolicyGuardrailPlugin` (`podcast_swarm/guardrails/policy_plugin.py`) + `editorial_self_eval_agent` |
| | Human-in-the-Loop Hooks | Native ADK `ToolContext.request_confirmation()` in `request_human_publish_approval` + mandatory `human_approved=True` check in `publish_podcast_portal_episode` |
| **4. Observability & Tracing** | Structured JSON Logging | `structlog` JSON renderer with OTel `trace_id`/`span_id` (`podcast_swarm/observability/logging_config.py`) |
| | Intent vs. Outcome Capture | `IntentOutcomeObservabilityPlugin` logging `tool_action_intent` before and `tool_action_outcome` after with `correlation_id` (`podcast_swarm/observability/intent_outcome.py`) |
| | Distributed Tracing | OpenTelemetry `TracerProvider` + OTLP / InMemory exporter (`podcast_swarm/observability/tracing.py`) |
| | PII Redaction | `PIIRedactor` (optional Google Cloud DLP + deterministic regex scrubber for EMAIL, PHONE, MX CURP, BR CPF, API keys, cards) applied to logs, prompts, and memory (`podcast_swarm/observability/pii_redactor.py`) |
| **5. Infrastructure & CI/CD** | Automated Evaluation Suites | Golden dataset (`eval/golden_dataset.json`) + `pytest` suite (`tests/test_eval_suite.py`) + GitHub Actions (`.github/workflows/ci.yml`) |
| | Infrastructure as Code | Terraform (`infra/terraform/*.tf`), `Dockerfile`, and `Makefile` provisioning APIs, IAM SA, Secret Manager, GCS, Artifact Registry, and Cloud Run |
| | Secure Secret Management | `GoogleSecretManagerProvider` with env fallback (`podcast_swarm/security/secrets.py`), `.env.example`, zero hardcoded keys |

---

## Quickstart

### 1. Install
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

### 2. Run Offline Governed Demo & Preview the Web Portal
```bash
podcast-swarm run --mode demo --auto-approve
podcast-swarm serve --port 8080
# Open http://127.0.0.1:8080 in your browser
```

### 3. Run Live with Google ADK & Gemini
```bash
cp .env.example .env
# Add your GOOGLE_API_KEY (or configure Vertex AI + Secret Manager)
adk web .
# or run via CLI:
podcast-swarm run --mode live
```

### 4. Run Automated Tests & Evaluation Suite
```bash
ruff check podcast_swarm tests
pytest -v
```
