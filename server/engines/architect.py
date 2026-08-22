from __future__ import annotations

from .. import providers
from ..models import Blueprint, BusinessIdea, CoreModule, Milestone, Project
from . import prompts

STAGES = ["M1", "M2", "M3", "M4", "M5", "M6", "M7", "M8", "M9"]


async def generate_blueprint(project: Project, activity=None) -> Blueprint:
    """Architect Engine: Business Idea -> complete blueprint. Uses AI when configured,
    else a rule-based offline architect so the IDE always works."""
    idea = project.businessIdea
    try:
        provider = providers.Provider.from_profile_id(project.provider)
        user = prompts.ARCHITECT_USER.format(
            name=idea.projectName or project.name,
            oneLiner=idea.oneLiner or "—",
            problem=idea.problem or "—",
            targetUsers=idea.targetUsers or "—",
            features="\n".join(f"- {f}" for f in idea.coreFeatures) or "- (none listed)",
            businessModel=idea.businessModel or "—",
            monetization=idea.monetization or "—",
            integrations="\n".join(f"- {i}" for i in idea.integrations) or "- none",
            constraints="\n".join(f"- {c}" for c in idea.constraints) or "- none",
            compliance="\n".join(f"- {c}" for c in idea.compliance) or "- none",
            platform=idea.platform or "Web App",
            techPreferences=idea.techPreferences or "Engineer's choice",
            teamSkill=idea.teamSkill or "Beginner",
            timeline=idea.timeline or "1-3 months",
            successCriteria=idea.successCriteria or "—",
        )
        model = getattr(provider.profile, "architect_model", None) or provider.profile.model
        stream_id = "token-architect"
        if activity:
            activity("architect", "ai", f"Calling {model} to design the blueprint…", {"model": model, "stream": stream_id})
        buf = []
        def on_token(chunk):
            buf.append(chunk)
            if activity and sum(len(c) for c in buf) >= 200:
                activity("architect", "token", "".join(buf), {"model": model, "stream": stream_id})
                buf.clear()
        try:
            raw = await provider.stream(
                prompts.ARCHITECT_SYSTEM,
                user,
                model=model,
                max_tokens=min(int(provider.profile.max_tokens) + 8192, 64000),
                temperature=0.2,
                on_token=on_token,
            )
        except providers.ProviderError:
            raw = provider.complete(
                prompts.ARCHITECT_SYSTEM,
                user,
                model=model,
                max_tokens=min(int(provider.profile.max_tokens) + 8192, 64000),
                temperature=0.2,
            )
        if buf:
            activity("architect", "token", "".join(buf), {"model": model, "stream": stream_id})
            buf.clear()
        data = providers.extract_json(raw)
        if not isinstance(data, dict) or "systemArchitecture" not in data:
            data = _heal_architect_output(data, raw, idea)
        bp = _parse_blueprint(data, idea, model=model, generated_by=f"architect:{model}")
        _mark_blueprint(bp)
        if activity:
            activity("architect", "step", "Parsing and validating the blueprint JSON…")
        if activity:
            activity("architect", "plan", bp.summary or f"Blueprint for {bp.projectName}", {"modules": len(bp.coreModules), "milestones": len(bp.milestones)})
        return bp
    except (providers.NoProviderError, providers.ProviderError, Exception) as e:
        if activity:
            activity("architect", "step", f"AI provider error ({e}) — falling back to offline blueprint engine.")
        bp = offline_blueprint(idea)
        if activity:
            activity("architect", "plan", bp.summary or f"Blueprint for {bp.projectName}", {"modules": len(bp.coreModules), "milestones": len(bp.milestones)})
        return bp


def _parse_blueprint(data: dict, idea: BusinessIdea, model: str = "", generated_by: str = "") -> Blueprint:
    def _norm_list(items, default=None):
        if isinstance(items, list):
            return [str(x) for x in items if str(x).strip()]
        if isinstance(items, str):
            return [seg.strip("-* ") for seg in items.splitlines() if seg.strip()]
        return default or []

    stack = data.get("techStack") or {}
    if not isinstance(stack, dict):
        stack = {"languages": [], "frameworks": [], "databases": [], "infra": []}
    modules = []
    for i, m in enumerate(data.get("coreModules") or []):
        if not isinstance(m, dict):
            continue
        modules.append(CoreModule(
            id=str(m.get("id") or f"M{i + 1}"),
            name=str(m.get("name") or "Module"),
            purpose=str(m.get("purpose") or ""),
            responsibilities=_norm_list(m.get("responsibilities")),
            files=_norm_list(m.get("files")),
            acceptance=_norm_list(m.get("acceptance")),
            dependsOn=_norm_list(m.get("dependsOn")),
        ))
    if not modules:
        modules = _default_modules(idea)
    milestones = []
    for i, ms in enumerate(data.get("milestones") or []):
        if not isinstance(ms, dict):
            continue
        milestones.append(Milestone(
            id=str(ms.get("id") or f"MS{i + 1}"),
            name=str(ms.get("name") or f"Milestone {i + 1}"),
            objective=str(ms.get("objective") or ""),
            tasks=_norm_list(ms.get("tasks")),
            filesToCreate=_norm_list(ms.get("filesToCreate")),
            definitionsOfDone=_norm_list(ms.get("definitionsOfDone")),
        ))
    if not milestones or len(milestones) < 2:
        milestones = _default_milestones(modules, idea)
    build_order = _norm_list(data.get("buildOrder")) or [m.id for m in milestones]

    return Blueprint(
        projectName=str(data.get("projectName") or idea.projectName or "Project"),
        summary=str(data.get("summary") or ""),
        techStack=stack,
        systemArchitecture=str(data.get("systemArchitecture") or ""),
        dataFlow=str(data.get("dataFlow") or ""),
        directoryStructure=str(data.get("directoryStructure") or ""),
        databaseSchema=str(data.get("databaseSchema") or ""),
        apiDesign=str(data.get("apiDesign") or ""),
        authDesign=str(data.get("authDesign") or ""),
        securityConsiderations=str(data.get("securityConsiderations") or ""),
        deploymentArchitecture=str(data.get("deploymentArchitecture") or ""),
        coreModules=modules,
        milestones=milestones,
        buildOrder=build_order,
        risksAndAssumptions=_norm_list(data.get("risksAndAssumptions")),
        generatedBy=generated_by or model,
    )


def _heal_architect_output(data, raw, idea) -> dict:
    """If model returned a valid-object-shaped dict but with odd nesting, normalize it."""
    if isinstance(data, dict) and "blueprint" in data and isinstance(data["blueprint"], dict):
        return data["blueprint"]
    return data


def _mark_blueprint(bp: Blueprint) -> None:
    score = 0
    checks = [
        bool(bp.summary), bool(bp.systemArchitecture), bool(bp.dataFlow),
        bool(bp.directoryStructure), bool(bp.databaseSchema), bool(bp.apiDesign),
        bool(bp.authDesign), bool(bp.securityConsiderations),
        bool(bp.deploymentArchitecture), len(bp.coreModules) >= 4,
        len(bp.milestones) >= 4, len(bp.buildOrder) >= 4, bp.techStack,
    ]
    score = sum(1 for ok in checks if ok)
    bp.completeness = min(100, score * 100 // len(checks))


def _default_modules(idea: BusinessIdea) -> list[CoreModule]:
    name = idea.projectName or "App"
    return [
        CoreModule(id="M1", name="Frontend Application", purpose=f"User-facing UI for {name}",
                   responsibilities=["Layout & navigation", "Feature screens", "Forms & validation", "Client state management", "API client"],
                   files=["frontend/src/App.tsx", "frontend/src/main.tsx", "frontend/src/api/client.ts"],
                   acceptance=["Renders all core screens", "Client routes guard auth", "E2E flows work"]),
        CoreModule(id="M2", name="Backend API", purpose="Business logic and data access",
                   responsibilities=["REST/GraphQL endpoints", "Validation & errors", "Auth middleware", "Business rules"],
                   files=["backend/src/server.ts", "backend/src/app.ts", "backend/src/routes/index.ts"],
                   acceptance=["All blueprint endpoints implemented", "Inputs validated", "Errors structured"]),
        CoreModule(id="M3", name="Data Layer", purpose="Persistence & models",
                   responsibilities=["Schema/migrations", "Repositories", "Query optimization", "Seed data"],
                   files=["backend/src/db/schema.sql", "backend/src/db/client.ts"],
                   acceptance=["Schema matches blueprint", "Migrations apply cleanly"]),
        CoreModule(id="M4", name="Auth & Security", purpose="Identity, sessions, authorization",
                   responsibilities=["Signup/login flows", "Session/JWT strategy", "Role-based access", "Security defaults"],
                   files=["backend/src/auth/auth.ts", "backend/src/auth/middleware.ts"],
                   acceptance=["All protected routes enforce auth", "Secrets not committed"]),
        CoreModule(id="M5", name="Infrastructure & Config", purpose="Deployment, envs, CI, containerization",
                   responsibilities=["Docker files", "CI workflow", "Env configuration", "Health checks"],
                   files=["Dockerfile", "docker-compose.yml", ".github/workflows/ci.yml", ".env.example"],
                   acceptance=["Builds reproducibly", "Runs in container", "CI passes"]),
        CoreModule(id="M6", name="Test Suite", purpose="Automated tests for confidence",
                   responsibilities=["Unit tests", "Integration tests", "Smoke tests"],
                   files=["backend/test/smoke.test.ts"],
                   acceptance=["Core flows covered by tests", "Tests pass"]),
    ]


def _default_milestones(modules: list[CoreModule], idea: BusinessIdea) -> list[Milestone]:
    return [
        Milestone(id="MS1", name="Project Scaffold & Foundations",
                  objective="Repository skeleton, tooling, configs, CI",
                  tasks=["Create monorepo layout", "Pin dependencies", "Set up lint/format", "Docker + CI"],
                  filesToCreate=["README.md", ".gitignore", "package.json", "tsconfig.json", "Dockerfile",
                                 "docker-compose.yml", ".github/workflows/ci.yml", ".env.example"],
                  definitionsOfDone=["Repo builds cleanly", "CI runs", "Dev server boots"]),
        Milestone(id="MS2", name="Data Model & Persistence",
                  objective="Real schema, migrations, seed data",
                  tasks=["Define entities per blueprint", "Write migrations", "Add repositories", "Seed demo data"],
                  filesToCreate=[m + "/schema" for m in []] + ["backend/src/db/schema.sql", "backend/src/db/migrate.ts"],
                  definitionsOfDone=["Schema matches blueprint exactly", "Migration applies cleanly", "Seeds load"]),
        Milestone(id="MS3", name="Backend API Core",
                  objective="Core endpoints end-to-end",
                  tasks=["Implement routes", "Wire repositories", "Error handling", "Structured response envelope"],
                  filesToCreate=["backend/src/app.ts", "backend/src/routes/core.ts"],
                  definitionsOfDone=["Core endpoints tested manually", "Validation enforced"]),
        Milestone(id="MS4", name="Auth & Authorization",
                  objective="Real auth across the system",
                  tasks=["Implement auth flows", "Session/JWT", "Role middleware", "Guard routes"],
                  filesToCreate=["backend/src/auth/auth.ts", "backend/src/auth/middleware.ts", "backend/src/routes/auth.ts"],
                  definitionsOfDone=["Signup/login/logout work", "Protected routes reject anon", "RBAC enforced"]),
        Milestone(id="MS5", name="Frontend Shell & Pages",
                  objective="Working UI on top of the API",
                  tasks=["App shell & routing", "API client", "Core screens", "State management", "Error states"],
                  filesToCreate=["frontend/src/App.tsx", "frontend/src/main.tsx", "frontend/src/api/client.ts", "frontend/src/pages/Home.tsx"],
                  definitionsOfDone=["All core screens render", "Auth flows in UI", "Data loads from API"]),
        Milestone(id="MS6", name="Polish, Tests & Production Readiness",
                  objective="Hardening so the project ships",
                  tasks=["Tests for core flows", "Security review", "Perf basics", "Final docs", "Production build"],
                  filesToCreate=["backend/test/smoke.test.ts", "README.md", "docs/ARCHITECTURE.md"],
                  definitionsOfDone=["Tests pass", "Production build succeeds", "Deployable artifact exists"]),
    ]


def offline_blueprint(idea: BusinessIdea) -> Blueprint:
    """Deterministic architect used when no AI provider is configured.
    Produces a genuinely useful, complete blueprint from the intake fields."""
    stack = _offline_stack(idea)
    modules = _default_modules(idea)
    milestones = _default_milestones(modules, idea)
    tree = _offline_tree(stack)
    entities = _offline_schema(idea)
    api = _offline_api()
    auth = """The system uses JWT-based authentication: users register via POST /api/v1/auth/register, login via /api/v1/auth/login (returns access + refresh tokens), and authenticate with `Authorization: Bearer <access>`. Access tokens are short-lived (15 min), refresh tokens rotated every 7 days. A role field on the user record drives RBAC (user/admin roles). Passwords hashed with bcrypt/argon2. Session revocation via a denylist table. All routes under /api/v1/* (except auth) require a middleware that validates the JWT signature and expiry. Rate limiting (60 req/min/user) is applied at the API gateway."""
    security = """- All secrets via environment variables; .env.example committed, real .env gitignored
- Input validation on every request body (zod/Pydantic schemas)
- Parameterized queries only (no string-interpolated SQL)
- CORS restricted to the frontend origin; secure+httpOnly cookies if cookie strategy chosen
- Rate limiting, lockout after failed logins, audit logging for sensitive endpoints
- Dependency scanning in CI; container runs as non-root user
- Helmet-style security headers; HTTPS enforced in production"""
    depl = "Hosted on a managed platform (Render/Railway/Fly.io) with a Postgres database service and object storage for user assets. Environments: dev (local), staging (auto-deployed from main), production (manual promote). CI pipeline (GitHub Actions): lint -> test -> build image -> publish. Observability via structured logs, request tracing, uptime monitoring, and error alerting. Estimated monthly cost is small at low traffic; scales horizontally by adding API instances with the stateless JWT auth."""
    db = entities
    bp = Blueprint(
        projectName=idea.projectName or "Project",
        summary=f"{idea.oneLiner or (idea.projectName + ' — a ' + (idea.platform or 'web') + ' application')} "
                f"solves: {idea.problem or 'a clear market problem'} for {idea.targetUsers or 'target users'}. "
                f"Revenue through {idea.businessModel or 'its core service'} / {idea.monetization or 'freemium'}.",
        techStack=stack,
        systemArchitecture=(
            "Component diagram:\n"
            "  ┌────────────┐      ┌─────────────┐      ┌─────────────┐\n"
            "  │  Frontend  │ ───▶ │  API Server │ ───▶ │  Database   │\n"
            "  │  (SPA/Web) │ ◀─── │ (REST/JSON) │ ◀─── │  (Postgres) │\n"
            "  └────────────┘      └──────┬──────┘      └─────────────┘\n"
            "                            │\n"
            "                     ┌──────▼──────┐\n"
            "                     │ Background  │\n"
            "                     │   Worker    │\n"
            "                     │ (queue, e.g.│\n"
            "                     │  Redis/CRON)│\n"
            "                     └─────────────┘\n"
            + "\nThe frontend is a client-rendered single-page app that talks to a stateless REST API over HTTPS JSON. "
            "The API implements all business rules, authenticates with JWT (RBAC by role), and persists to a relational "
            "database through a thin repository layer. Long-running or scheduled work (emails, reports, enrichment) runs "
            "in a background worker driven by a queue. Static assets and the SPA build are served via CDN. "
            "Communications: frontend->API over REST; API->DB over a pooled connection; API->worker via queue messages.")
        ,
        dataFlow=(
            "Journey 1 — User signs up & logs in: Frontend sends credentials to POST /api/v1/auth/register; API validates, "
            "hashes the password, inserts the user row, issues a JWT pair, returns them; frontend stores tokens and routes to the dashboard.\n"
            "Journey 2 — Core feature action: Frontend calls an authenticated endpoint; middleware verifies JWT + role; API "
            "loads the related entity, applies business rules, persists changes, and returns the updated resource; UI optimistically "
            "renders then reconciles.\n"
            "Journey 3 — Background job: Frontend triggers a long task; API enqueues a job; worker consumes it, performs the work, "
            "records the result; the UI polls a status endpoint until complete."
        ),
        directoryStructure=tree,
        databaseSchema=db,
        apiDesign=api,
        authDesign=auth,
        securityConsiderations=security,
        deploymentArchitecture=depl,
        coreModules=modules,
        milestones=milestones,
        buildOrder=[m.id for m in milestones],
        risksAndAssumptions=[
            f"Market validation assumed from the intake problem statement: {idea.problem or 'not supplied'}",
            "Free-tier hosting assumed unless a budget was specified",
            "Compliance requirements assumed minimal unless listed",
            "Integrations assumed available via public APIs with standard auth",
            "Scale assumed modest at launch; horizontal scaling designed in from day one",
        ],
        completeness=88,
        generatedBy="offline-architect (no AI configured)",
    )
    return bp


def _offline_stack(idea: BusinessIdea) -> dict:
    prefs = (idea.techPreferences or "").lower()
    platform = (idea.platform or "").lower()
    if "python" in prefs or "django" in prefs or "fastapi" in prefs or "flask" in prefs:
        lang, web = ["Python 3.11+"], ["FastAPI"]
    elif "react" in prefs or "next" in prefs or "node" in prefs or "ts" in prefs:
        lang, web = ["TypeScript"], ["Next.js / Node.js (Express/Fastify)"]
    else:
        lang, web = ["TypeScript"], ["React (Vite) + Node.js (Fastify/Express)"]
    mobile = " (mobile-first responsive PWA wrapper)" if "mobile" in platform else ""
    return {
        "languages": lang + (["TypeScript"] if "python" in lang else []),
        "frameworks": [web[0] + mobile if web[0] else "", "Node.js runtime" if "Python" in lang else web[0]],
        "databases": ["PostgreSQL 16", "Redis (cache/queue)"],
        "infra": ["Docker", "GitHub Actions", "Managed hosting (Render/Railway/Fly)", "CDN"],
        "keyLibraries": ["JWT auth", "zod/Pydantic validation", "Drizzle/Prisma ORM", "Vitest testing"],
        "rationale": "Chosen for developer velocity, mature ecosystem, huge talent pool, and generous free tiers — "
                     "ideal for a small team shipping this idea quickly with industry-standard tooling.",
    }


def _offline_tree(stack: dict) -> str:
    return """.
├── .github/workflows/ci.yml
├── .gitignore
├── .env.example
├── README.md
├── docker-compose.yml
├── Dockerfile
├── package.json
├── tsconfig.json
├── docs/
│   ├── ARCHITECTURE.md
│   ├── API.md
│   └── ROADMAP.md
├── backend/
│   ├── src/
│   │   ├── server.ts
│   │   ├── app.ts
│   │   ├── config.ts
│   │   ├── db/
│   │   │   ├── client.ts
│   │   │   ├── schema.sql
│   │   │   └── migrate.ts
│   │   ├── auth/
│   │   │   ├── auth.ts
│   │   │   └── middleware.ts
│   │   ├── routes/
│   │   │   ├── index.ts
│   │   │   ├── auth.ts
│   │   │   └── core.ts
│   │   ├── services/
│   │   │   └── core.service.ts
│   │   └── jobs/
│   │       └── worker.ts
│   └── test/
│       └── smoke.test.ts
└── frontend/
    ├── index.html
    ├── vite.config.ts
    ├── src/
    │   ├── main.tsx
    │   ├── App.tsx
    │   ├── api/client.ts
    │   ├── auth/AuthContext.tsx
    │   ├── components/
    │   │   ├── Layout.tsx
    │   │   └── Protected.tsx
    │   └── pages/
    │       ├── Home.tsx
    │       ├── Dashboard.tsx
    │       └── Login.tsx
    └── styles/theme.css"""


def _offline_schema(idea: BusinessIdea) -> str:
    return """Table users
  id            uuid PK default gen_random_uuid()
  email         varchar(255) NOT NULL UNIQUE
  password_hash varchar(255) NOT NULL
  role          enum('user','admin') NOT NULL DEFAULT 'user'
  created_at    timestamptz NOT NULL DEFAULT now()
  updated_at    timestamptz NOT NULL DEFAULT now()
  indexes: (email) unique, (role)

Table sessions
  id         uuid PK default gen_random_uuid()
  user_id    uuid FK -> users.id ON DELETE CASCADE
  token_hash varchar(255) NOT NULL
  expires_at timestamptz NOT NULL
  revoked_at timestamptz NULL
  created_at timestamptz NOT NULL DEFAULT now()
  indexes: (token_hash) unique, (user_id)

Table projects
  id          uuid PK default gen_random_uuid()
  owner_id    uuid FK -> users.id ON DELETE CASCADE
  name        varchar(255) NOT NULL
  description text NOT NULL DEFAULT ''
  status      enum('draft','active','archived') NOT NULL DEFAULT 'draft'
  created_at  timestamptz NOT NULL DEFAULT now()
  updated_at  timestamptz NOT NULL DEFAULT now()
  indexes: (owner_id), (status)

Table audit_logs
  id         bigserial PK
  user_id    uuid NULL FK -> users.id ON DELETE SET NULL
  action     varchar(100) NOT NULL
  entity     varchar(100) NOT NULL
  entity_id  varchar(100) NULL
  meta       jsonb NOT NULL DEFAULT '{}'
  created_at timestamptz NOT NULL DEFAULT now()
  indexes: (user_id), (entity), (created_at)"""


def _offline_api() -> str:
    return """Base URL: /api/v1  ·  Envelope: { "ok": bool, "data": ..., "error": { "code", "message" } | null }
Auth: JWT Bearer token except where noted.

Auth
  POST /auth/register         — public — create account (email, password) -> { user, tokens }
  POST /auth/login            — public — authenticate -> { user, tokens }
  POST /auth/refresh          — refresh token rotation -> { tokens }
  POST /auth/logout           — auth — revoke current session
  GET  /auth/me               — auth — current user profile

Core (/core/* requires auth)
  GET    /core/resources            — list resources (pagination: ?page,?limit,?q)
  POST   /core/resources            — create resource
  GET    /core/resources/:id        — fetch one
  PATCH  /core/resources/:id        — partial update (owner or admin)
  DELETE /core/resources/:id        — delete (owner or admin)
  GET    /core/dashboard/metrics     — aggregate metrics for dashboard

Admin (role == 'admin')
  GET  /admin/users  — list users
  PATCH /admin/users/:id/role — change role

Health
  GET /healthz — liveness check (no auth) -> { status: "ok" }

Error codes: 400 validation, 401 unauthenticated, 403 forbidden, 404 not found, 409 conflict, 429 rate limited, 500 internal."""
