# geezcodE — Architect-First IDE

Brand: **geezcodE** · Tagline: **Architect · Build · Ship**

A complete local-first IDE for vibe coders with a unique **Architect-First** workflow:

> You don't start with code. You start with an **IDEA**.
> geezcodE's engine pipeline turns that idea into a complete, unambiguous architectural blueprint — then writes real code, reviews it, tests it, documents it, and packages it until the project is **production ready**.

Inspired by the best UX patterns from Cursor, Antigravity and Kiro, with one big differentiator:

> **The Architect Engine.**
> A frontier-model agent that converts a plain-language business idea into an exhaustive blueprint that any engineer — human or another AI — can implement with **zero clarifying questions**.

---

## The Engine Pipeline (everything is engine-based, internally connected)

```
 ┌────────────┐   ┌─────────────┐   ┌────────────┐   ┌────────────┐
 │  Architect │ → │  Builder    │ → │  Review    │ → │  Quality   │
 │ Engine     │   │ Engine      │   │ Engine     │   │ Engine     │
 └────────────┘   └─────────────┘   └────────────┘   └────────────┘
      Idea →            code            enforce            verify
      blueprint         milestone by     correctness        install/lint
                        milestone       + fix-loop          /test/typecheck
      ┌────────────┐   ┌─────────────┐   ┌────────────┐
      │ Docs Engine │   │ Package     │   │ Production │
      │ Engine      │   │ Engine      │   │ Gate       │
      └────────────┘   └─────────────┘   └────────────┘
      README/API/      artifact +        ✓ ready to ship
      architecture docs docker image
```

Each stage streams live progress over a WebSocket to the UI; the orchestrator gates the project until everything passes.

## Features

- **Architect Intake Form** — describe your business idea in words (problem, users, features, business model, constraints, integrations, platform, success criteria).
- **Architect Engine** — designs the complete blueprint: tech stack, system architecture (ASCII diagrams), data flow, directory structure, database schema, full API design, auth/RBAC, security, deployment architecture, core modules with acceptance criteria, and a milestone-based build order.
- **Builder Engine** — an agentic frontier model consumes the blueprint and writes the actual repository: real code, configs, tests, containers, CI. Without an AI key it falls back to a rich offline scaffold engine that still builds a genuinely runnable full-stack app.
- **Review Engine** — deterministic syntax/placeholder checks plus a frontier-model code review; the Builder re-authors files until critical issues are resolved.
- **Quality Engine** — runs the project's own `install` / `lint` / `test` / `build` commands.
- **Docs Engine** — generates `README.md`, `docs/ARCHITECTURE.md`, `docs/API.md`, roadmap.
- **Package Engine** — produces a deployable artifact (Docker image + CI workflow).
- **Production Gate** — a final verdict that the project is ready to ship.
- **Multi-provider AI** — OpenAI, Anthropic, Google Gemini, OpenRouter, Ollama (local), or any OpenAI-compatible endpoint. Keys stay on your machine (stored in `data/settings.json`).
- **Full IDE** — file explorer, Monaco editor, tabs, integrated terminal, live pipeline feed, and a system canvas.

## Requirements

- Python 3.11+ (tested on 3.14)
- Node 20+ (tested on 22)
- Internet for AI providers (optional — offline Architect/Builder works without it)

## Quick Start

```bat
start.bat
```

or

```bat
python -m uvicorn server.main:app --host 127.0.0.1 --port 8000
```

Then open http://127.0.0.1:8000

If you want a fresh frontend build (after editing the UI):

```bat
cd frontend
npm install
npm run build
```

## First run

1. Open the app → click **Start a project**.
2. Fill in the business idea form (the more detail, the better the blueprint).
3. Click **Run Architect Engine** — your blueprint is generated and saved in the IDE.
4. Review the blueprint (modules, milestones, schema, API design) or jump straight to **Build this project**.
5. Watch the engine pipeline run live until the **Production Gate** passes.
6. Open the generated code in the explorer/editor, use the terminal, and ship it.

## Project layout

```
geezcodE/
├── server/            # FastAPI backend + engines
│   ├── main.py        # API + WebSockets
│   ├── engines/       # Architect, Builder, Review, Quality, Docs, Orchestrator
│   │   └── scaffold.py# Offline scaffold engine (no-AI fallback)
│   ├── providers.py   # OpenAI / Anthropic / Gemini / Ollama / OpenRouter adapters
│   └── storage.py     # Project + settings persistence
├── frontend/          # React + Vite + Monaco + xterm.js UI
└── workspace/         # Generated projects land here
```

## Adding a provider

Settings gear in the top bar → pick a provider → paste your API key → save.

- **OpenRouter** (default) — one key gives you Claude, GPT, Gemini and more.
- **OpenAI** — `https://api.openai.com/v1`, e.g. `gpt-4o`.
- **Anthropic** — `https://api.anthropic.com`, e.g. `claude-sonnet-4-5`.
- **Google** — `https://generativelanguage.googleapis.com/v1beta`, e.g. `gemini-3.1-pro-preview`.
- **Ollama** — `http://localhost:11434/v1`, e.g. `qwen2.5-coder:32b` (fully local and free).

## License/Credits

Built as a demonstration of an engine-driven, architect-first product-development loop. Third-party code is MIT/Apache licensed and attributed where applicable.