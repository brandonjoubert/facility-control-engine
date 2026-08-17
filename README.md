# Facility Control Engine

Evidence-based facility control framework. Web application that:

- Accepts a facility type (select from known, free-text, or add brand new)
- Checks a robust PostgreSQL database first
- If data exists → returns the complete structured model
- If new → uses LLM (real or mock) to perform **Standards & Operational Guidelines Analysis**:
  - Identifies applicable standards/guidelines (evidence + falsification)
  - Extracts **all controls**
  - Extracts **dependencies**
  - Applies falsification and evidence criteria to ensure exhaustiveness
- Saves the result permanently to the database
- Displays rich hierarchical view with evidence, strength, and falsification notes

## Requirements
- Docker + Docker Compose (recommended)
- (Optional) OpenAI API key for real LLM mode

## Quick Start (with Docker)

```bash
# 1. Copy env
cp .env.example .env

# 2. Start (uses mock LLM by default)
docker compose up --build

# Open http://localhost:8000
```

## Using a Real LLM

```bash
# Edit .env
LLM_MODE=real
OPENAI_API_KEY=sk-...
OPENAI_MODEL=gpt-4o-mini
```

Then `docker compose up --build`

The app supports any OpenAI-compatible endpoint (set `OPENAI_BASE_URL`).

## Architecture Highlights
- **PostgreSQL** — robust, production-capable database with proper indexes for large record volumes
- Normalized schema: `facility_types` → `control_domains` → `control_objectives` → `specific_controls` + `control_dependencies` + evidence JSON
- Clean separation: LLM client (mock vs real) + generator service
- All outputs strictly follow evidence + falsification principles from the specification

## Development

Local without Docker:
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
# Start postgres manually or use docker for db only
DATABASE_URL=... uvicorn app.main:app --reload
```

## Notes
- Mock mode produces high-quality, realistic evidence-based output for development.
- Real mode sends structured JSON requests and expects the LLM to return data that matches the engine's evidence rules.
- The system never bypasses evidence requirements for new facility types.
