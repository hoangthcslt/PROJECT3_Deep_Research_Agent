# E2E Tests (Playwright — W5-8)

Automated browser end-to-end tests running the real React/Vite frontend against the
real FastAPI + LangGraph + WebSocket backend wired with deterministic `FakeLLM` doubles
([`scripts/run_demo_backend.py`](../../../scripts/run_demo_backend.py)).

No external API keys or Docker databases are required.

## Prerequisites
```powershell
# 1. Install Playwright Python + Chromium browser
backend\.venv\Scripts\pip install -r backend\requirements-e2e.txt
backend\.venv\Scripts\playwright install chromium

# 2. Ensure frontend dependencies are installed
cd frontend
npm.cmd ci
```

## Run E2E Suite
```powershell
cd backend
.\.venv\Scripts\pytest -m e2e
```

To watch Chromium execute interactively:
```powershell
$env:E2E_HEADED = "1"
.\.venv\Scripts\pytest -m e2e
```

## Covered Flows
- `test_e2e_happy_path_full_workflow`: Form validation, HITL 1 (plan edit), HITL 2 (source curation), HITL 3 (report approval), ReportView (TOC, Citation Popover, `.md`/`.pdf`/`.bib` exports), KnowledgeGraph (canvas, filters, search).
- `test_e2e_cancel_flows_at_hitl1_and_hitl2`: Cancelling at HITL 1 & HITL 2, verifying `CANCELLED` on UI and REST API.
- `test_e2e_rewrite_flow_and_max_limit`: Empty feedback validation, HITL 3 rewrite #1 & #2, max rewrite limit (`2/2` disables rewrite button), publishing revised report.
- `test_e2e_reload_recovers_pending_hitl_state`: Reloading browser at HITL 1 restores modal & session state cleanly.
