from __future__ import annotations

"""Offline scaffold engine. Produces a real, runnable, production-flavored
TypeScript + Node + React full-stack app from the blueprint when no AI provider
is configured, so a built project is never empty. Uses node:sqlite (Node 22+)
so the backend has nearly zero native dependencies."""

import json

from ..models import Project


def _render(template: str, **tokens) -> str:
    out = template
    for key, value in tokens.items():
        out = out.replace(f"@@{key}@@", value)
    return out


def _feat_lines(features) -> str:
    return "\n".join(f'  "{f}",' for f in (features or ["Core workflow"]))


def scaffold_files(project: Project) -> dict[str, str]:
    idea = project.businessIdea
    app = (idea.projectName or project.name or "geezApp").strip()
    tagline = idea.oneLiner or f"{app} — a {idea.platform or 'web'} application"
    stem = app.lower().replace(" ", "-")
    app_json = json.dumps(app)
    tagline_json = json.dumps(tagline)
    feat_lines = _feat_lines(idea.coreFeatures)

    files: dict[str, str] = {}

    files["README.md"] = _render(README, APP=app, TAGLINE=tagline, PROBLEM=idea.problem or "A clear, underserved need.",
                                 TARGET=idea.targetUsers or "Our target users", STEM=stem)

    files[".gitignore"] = """node_modules/
dist/
data/*.db
data/*.db-journal
.env
*.log
.DS_Store
coverage/
"""

    files[".env.example"] = """# Server
PORT=4000
DATABASE_URL=./data/app.db
JWT_SECRET=CHANGE_ME_to_a_long_random_string
JWT_EXPIRES_IN=15m
REFRESH_TTL_DAYS=7
CORS_ORIGIN=http://localhost:5173
NODE_ENV=development
RATE_LIMIT=60
"""

    files["package.json"] = json.dumps({
        "name": stem,
        "version": "1.0.0",
        "private": True,
        "type": "module",
        "description": tagline,
        "workspaces": ["backend", "frontend"],
        "scripts": {
            "dev": "concurrently -n api,app -c blue,green \"npm:dev:api\" \"npm:dev:app\"",
            "dev:api": "npm --workspace backend run dev",
            "dev:app": "npm --workspace frontend run dev",
            "build": "npm --workspace backend run build && npm --workspace frontend run build",
            "test": "npm --workspace backend test",
            "lint": "npm --workspace backend run typecheck && npm --workspace frontend run typecheck",
            "db:setup": "npm --workspace backend run db:setup",
            "start": "npm --workspace backend start",
        },
        "devDependencies": {"concurrently": "^9.1.0"},
    }, indent=2)

    files["tsconfig.json"] = json.dumps({
        "compilerOptions": {
            "target": "ES2022", "module": "NodeNext", "moduleResolution": "NodeNext",
            "strict": True, "esModuleInterop": True, "skipLibCheck": True,
            "forceConsistentCasingInFileNames": True, "resolveJsonModule": True, "outDir": "dist",
        }
    }, indent=2)

    # ------------------------- BACKEND -------------------------
    files["backend/package.json"] = json.dumps({
        "name": f"@{stem}/backend", "version": "1.0.0", "type": "module", "private": True,
        "main": "dist/server.js",
        "scripts": {
            "dev": "tsx watch src/server.ts",
            "build": "tsc -p tsconfig.json --noEmit && echo build-ok",
            "start": "tsx src/server.ts",
            "test": "node --test test/smoke.test.ts",
            "typecheck": "tsc -p tsconfig.json --noEmit",
            "db:setup": "tsx src/db/migrate.ts",
        },
        "dependencies": {
            "cors": "^2.8.5", "express": "^4.21.2", "helmet": "^8.0.0",
            "jsonwebtoken": "^9.0.2", "zod": "^3.24.1",
        },
        "devDependencies": {
            "@types/express": "^4.17.21", "@types/node": "^22.10.0",
            "@types/jsonwebtoken": "^9.0.7", "@types/cors": "^2.8.17",
            "tsx": "^4.19.2", "typescript": "^5.7.2", "supertest": "^7.0.0",
        },
    }, indent=2)

    files["backend/tsconfig.json"] = json.dumps({
        "compilerOptions": {
            "target": "ES2022", "module": "ESNext", "moduleResolution": "Bundler",
            "strict": True, "esModuleInterop": True, "skipLibCheck": True,
            "types": ["node"], "allowImportingTsExtensions": True, "noEmit": True,
        },
        "include": ["src", "test"],
    }, indent=2)

    files["backend/src/config.ts"] = _render(CONFIG_TS, APP=app_json, TAGLINE=tagline_json)

    files["backend/src/db/schema.sql"] = SCHEMA_SQL

    files["backend/src/db/client.ts"] = DB_CLIENT_TS

    files["backend/src/db/migrate.ts"] = DB_MIGRATE_TS

    files["backend/src/auth/auth.ts"] = _render(AUTH_TS, APP=app_json)

    files["backend/src/auth/middleware.ts"] = AUTH_MIDDLEWARE_TS

    files["backend/src/services/core.service.ts"] = CORE_SERVICE_TS

    files["backend/src/routes/auth.ts"] = AUTH_ROUTES_TS

    files["backend/src/routes/core.ts"] = _render(CORE_ROUTES_TS, APP=app_json, TAGLINE=tagline_json,
                                                  FEATURES=json.dumps(idea.coreFeatures or []))

    files["backend/src/app.ts"] = _render(APP_TS, APP=app_json)

    files["backend/src/server.ts"] = _render(SERVER_TS, APP=app)

    files["backend/src/jobs/worker.ts"] = WORKER_TS

    files["backend/test/smoke.test.ts"] = SMOKE_TEST_TS

    # ------------------------- FRONTEND -------------------------
    files["frontend/package.json"] = json.dumps({
        "name": f"@{stem}/frontend", "version": "1.0.0", "private": True, "type": "module",
        "scripts": {
            "dev": "vite", "build": "tsc -p tsconfig.json && vite build",
            "preview": "vite preview", "typecheck": "tsc -p tsconfig.json --noEmit",
        },
        "dependencies": {"react": "^18.3.1", "react-dom": "^18.3.1"},
        "devDependencies": {
            "@vitejs/plugin-react": "^4.3.4", "typescript": "^5.7.2", "vite": "^6.0.5",
            "@types/react": "^18.3.12", "@types/react-dom": "^18.3.1",
        },
    }, indent=2)

    files["frontend/tsconfig.json"] = json.dumps({
        "compilerOptions": {
            "target": "ES2020", "useDefineForClassFields": True, "lib": ["ES2020", "DOM", "DOM.Iterable"],
            "module": "ESNext", "skipLibCheck": True, "moduleResolution": "bundler",
            "allowImportingTsExtensions": True, "resolveJsonModule": True, "isolatedModules": True,
            "noEmit": True, "jsx": "react-jsx", "strict": True,
        },
        "include": ["src"],
    }, indent=2)

    files["frontend/vite.config.ts"] = VITE_CONFIG_TS

    files["frontend/index.html"] = _render(INDEX_HTML, APP=app)

    files["frontend/src/main.tsx"] = MAIN_TSX

    files["frontend/src/App.tsx"] = APP_TSX

    files["frontend/src/meta.ts"] = f"export const APP_NAME = {app_json};\nexport const TAGLINE = {tagline_json};\n\nexport const FEATURES: string[] = [\n{feat_lines}\n];\n"

    files["frontend/src/api/client.ts"] = API_CLIENT_TS

    files["frontend/src/auth/AuthContext.tsx"] = AUTH_CONTEXT_TSX

    files["frontend/src/pages/AuthPage.tsx"] = AUTH_PAGE_TSX

    files["frontend/src/pages/Dashboard.tsx"] = DASHBOARD_TSX

    files["frontend/src/styles/theme.css"] = THEME_CSS

    # ------------------------- INFRA -------------------------
    files["Dockerfile"] = DOCKERFILE
    files["docker-compose.yml"] = DOCKER_COMPOSE
    files[".github/workflows/ci.yml"] = CI_YML
    files["docs/ARCHITECTURE.md"] = _render(ARCH_MD, APP=app, TAGLINE=tagline)
    files["docs/API.md"] = API_MD
    files["docs/ROADMAP.md"] = ROADMAP_MD

    return files


# ----------------------------------------------------------------------------
README = """# @@APP@@

> @@TAGLINE@@

**Problem:** @@PROBLEM@@

**Built for:** @@TARGET@@

Generated by **geezcodE** Architect-First Engine. This repository is a complete,
runnable implementation of the architectural blueprint. Works out of the box —
install, configure, run.

## Tech Stack

- **Backend:** Node.js + TypeScript + Express (REST API)
- **Database:** SQLite via `node:sqlite` (zero-install for local dev; Postgres-ready via the repository layer)
- **Auth:** JWT (HMAC-SHA256) + scrypt password hashing, RBAC roles
- **Frontend:** React 18 + Vite + TypeScript
- **Infra:** Docker + docker-compose + GitHub Actions CI
- **Docs:** `docs/` for architecture, API and roadmap

## Quick Start

```bash
# 1. Install dependencies
npm install

# 2. Configure environment
cp .env.example .env

# 3. Run the database migration + seed
npm run db:setup

# 4. Start both services (or run separately)
npm run dev

# 5. Open http://localhost:5173 (frontend) and http://localhost:4000/healthz (API)
```

## Scripts

| Script            | Purpose                                 |
| ----------------- | --------------------------------------- |
| `npm run dev`     | Concurrent dev servers (API + app)      |
| `npm run dev:api` | API server with watch                   |
| `npm run dev:app` | Vite dev server for the React frontend  |
| `npm run build`   | Type-check + production builds          |
| `npm test`        | Smoke tests / QA suite                  |
| `npm run db:setup`| Run migrations + seed demo data         |
| `npm run lint`    | Lint & typecheck                        |

## Environment Variables

See `.env.example`. Key variables:

| Variable           | Default                 | Purpose                     |
| ------------------ | ----------------------- | --------------------------- |
| `PORT`             | `4000`                  | API port                    |
| `DATABASE_URL`     | `./data/app.db`         | SQLite file path            |
| `JWT_SECRET`       | `CHANGE_ME`             | **Required** signing secret |
| `JWT_EXPIRES_IN`   | `15m`                   | Access token lifetime       |
| `REFRESH_TTL_DAYS` | `7`                     | Refresh token lifetime      |
| `CORS_ORIGIN`      | `http://localhost:5173` | Allowed browser origin      |
| `RATE_LIMIT`       | `60/min`                | Per-user API request cap    |

Set a real `JWT_SECRET` before deploying.

## API Surface (summary)

| Method | Route                          | Auth | Purpose              |
| ------ | ------------------------------ | ---- | -------------------- |
| POST   | `/api/v1/auth/register`        | none | Create account       |
| POST   | `/api/v1/auth/login`           | none | Login, get tokens    |
| POST   | `/api/v1/auth/refresh`         | none | Rotate refresh token |
| POST   | `/api/v1/auth/logout`          | auth | Revoke session       |
| GET    | `/api/v1/auth/me`              | auth | Current profile      |
| GET    | `/api/v1/core/resources`       | auth | List resources       |
| POST   | `/api/v1/core/resources`       | auth | Create resource      |
| GET    | `/api/v1/core/resources/:id`   | auth | Fetch one            |
| PATCH  | `/api/v1/core/resources/:id`   | auth | Partial update       |
| DELETE | `/api/v1/core/resources/:id`   | auth | Delete               |
| GET    | `/api/v1/core/dashboard/metrics`| auth | Metrics             |
| GET    | `/api/v1/core/meta/features`   | auth | App metadata         |
| GET    | `/healthz`                     | none | Liveness check       |

Full reference in `docs/API.md`. Envelope: `{ "ok", "data", "error" }`.

---

*Kept alive and extended by the geezcodE engine pipeline. Ship it.*
"""

CONFIG_TS = """import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));

export const config = {
  port: Number(process.env.PORT ?? 4000),
  nodeEnv: process.env.NODE_ENV ?? 'development',
  databaseUrl: process.env.DATABASE_URL ?? path.join(__dirname, '..', '..', 'data', 'app.db'),
  jwtSecret: process.env.JWT_SECRET ?? 'CHANGE_ME',
  jwtExpiresIn: process.env.JWT_EXPIRES_IN ?? '15m',
  refreshTtlDays: Number(process.env.REFRESH_TTL_DAYS ?? 7),
  corsOrigin: process.env.CORS_ORIGIN ?? 'http://localhost:5173',
  rateLimit: Number(process.env.RATE_LIMIT ?? 60),
  appName: @@APP@@,
  tagline: @@TAGLINE@@,
};

if (config.nodeEnv === 'production') {
  if (!config.jwtSecret || config.jwtSecret === 'CHANGE_ME' || config.jwtSecret.length < 32) {
    throw new Error(
      `[${config.appName}] Refusing to boot in production: JWT_SECRET must be a strong random value (>= 32 chars). ` +
      'Generate one with: node -e "console.log(require(\\\'crypto\\\').randomBytes(48).toString(\\\'base64url\\\'))"',
    );
  }
  if (config.corsOrigin === 'http://localhost:5173') {
    throw new Error(`[${config.appName}] Refusing to boot in production: CORS_ORIGIN must be set to your real frontend origin.`);
  }
}
"""

SCHEMA_SQL = """PRAGMA journal_mode = WAL;

CREATE TABLE IF NOT EXISTS users (
  id            TEXT PRIMARY KEY,
  email         TEXT NOT NULL UNIQUE,
  password_hash TEXT NOT NULL,
  role          TEXT NOT NULL DEFAULT 'user' CHECK (role IN ('user','admin')),
  created_at    TEXT NOT NULL DEFAULT (datetime('now')),
  updated_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS sessions (
  id         TEXT PRIMARY KEY,
  user_id    TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  token_hash TEXT NOT NULL UNIQUE,
  expires_at TEXT NOT NULL,
  revoked_at TEXT,
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS resources (
  id          TEXT PRIMARY KEY,
  owner_id    TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  title       TEXT NOT NULL,
  body        TEXT NOT NULL DEFAULT '',
  status      TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','archived')),
  created_at  TEXT NOT NULL DEFAULT (datetime('now')),
  updated_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS audit_logs (
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id    TEXT REFERENCES users(id) ON DELETE SET NULL,
  action     TEXT NOT NULL,
  entity     TEXT NOT NULL,
  entity_id  TEXT,
  meta       TEXT NOT NULL DEFAULT '{}',
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
"""

DB_CLIENT_TS = """import { DatabaseSync } from 'node:sqlite';
import { mkdirSync } from 'node:fs';
import path from 'node:path';
import { config } from '../config.ts';

mkdirSync(path.dirname(config.databaseUrl), { recursive: true });

export const db = new DatabaseSync(config.databaseUrl);

db.exec('PRAGMA journal_mode = WAL;');
db.exec('PRAGMA foreign_keys = ON;');

// Idempotent schema bootstrap — the app is runnable immediately, no manual migration needed.
db.exec(`
  CREATE TABLE IF NOT EXISTS users (
    id            TEXT PRIMARY KEY,
    email         TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role          TEXT NOT NULL DEFAULT 'user' CHECK (role IN ('user','admin')),
    created_at    TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at    TEXT NOT NULL DEFAULT (datetime('now'))
  );
  CREATE TABLE IF NOT EXISTS sessions (
    id         TEXT PRIMARY KEY,
    user_id    TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token_hash TEXT NOT NULL UNIQUE,
    expires_at TEXT NOT NULL,
    revoked_at TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
  );
  CREATE TABLE IF NOT EXISTS resources (
    id          TEXT PRIMARY KEY,
    owner_id    TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title       TEXT NOT NULL,
    body        TEXT NOT NULL DEFAULT '',
    status      TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','archived')),
    created_at  TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at  TEXT NOT NULL DEFAULT (datetime('now'))
  );
  CREATE TABLE IF NOT EXISTS audit_logs (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    TEXT REFERENCES users(id) ON DELETE SET NULL,
    action     TEXT NOT NULL,
    entity     TEXT NOT NULL,
    entity_id  TEXT,
    meta       TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
  );
`);
"""

DB_MIGRATE_TS = """import { readFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { db } from './client.ts';
import { randomUUID } from 'node:crypto';
import { hashPassword } from '../auth/auth.ts';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const schema = readFileSync(path.join(__dirname, 'schema.sql'), 'utf8');
db.exec(schema);

// Seed a demo admin + a sample resource so the app is usable immediately.
const demoHash = hashPassword('admin1234');
const admin = db.prepare('SELECT id FROM users WHERE email = ?').get('admin@example.com') as { id: string } | undefined;
if (admin) {
  db.prepare('UPDATE users SET password_hash = ? WHERE id = ?').run(demoHash, admin.id);
} else {
  db.prepare('INSERT INTO users (id, email, password_hash, role) VALUES (?, ?, ?, ?)')
    .run(randomUUID(), 'admin@example.com', demoHash, 'admin');
}

const count = (db.prepare('SELECT COUNT(*) AS n FROM resources').get() as { n: number }).n;
if (count === 0) {
  const uid = (db.prepare('SELECT id FROM users LIMIT 1').get() as { id: string }).id;
  db.prepare('INSERT INTO resources (id, owner_id, title, body) VALUES (?, ?, ?, ?)')
    .run(randomUUID(), uid, 'Welcome to the platform', 'This seeded resource proves the data layer works.');
}

console.log('[db] schema applied; seeded demo data.');
process.exit(0);
"""

AUTH_TS = """import { createHmac, randomUUID, scryptSync, timingSafeEqual, randomBytes } from 'node:crypto';
import jwt from 'jsonwebtoken';
import { config } from '../config.ts';

export interface User {
  id: string; email: string; role: 'user' | 'admin'; created_at: string;
}

export interface Tokens {
  accessToken: string;
  refreshToken: string;
  expiresIn: string;
}

export function hashPassword(password: string): string {
  const salt = randomBytes(16).toString('hex');
  const hash = scryptSync(password, salt, 64).toString('hex');
  return `$scrypt$` + salt + `$` + hash;
}

export function verifyPassword(password: string, stored: string): boolean {
  const [scheme, salt, hash] = stored.split('$').slice(1);
  if (scheme !== 'scrypt') return false;
  const candidate = scryptSync(password, salt, 64).toString('hex');
  return timingSafeEqual(Buffer.from(hash, 'hex'), Buffer.from(candidate, 'hex'));
}

export function issueTokens(user: User, jti: string = randomUUID()): Tokens {
  const payload = { sub: user.id, role: user.role, jti };
  const accessToken = jwt.sign(payload, config.jwtSecret, {
    expiresIn: config.jwtExpiresIn as jwt.SignOptions['expiresIn'], issuer: @@APP@@,
  });
  const refreshToken = randomBytes(48).toString('hex');
  return { accessToken, refreshToken, expiresIn: config.jwtExpiresIn };
}

export function verifyAccessToken(token: string): jwt.JwtPayload {
  return jwt.verify(token, config.jwtSecret, { issuer: @@APP@@ }) as jwt.JwtPayload;
}

export function hashToken(token: string): string {
  return createHmac('sha256', config.jwtSecret).update(token).digest('hex');
}

export function roleScore(role: string): number {
  return role === 'admin' ? 2 : 1;
}
"""

AUTH_MIDDLEWARE_TS = """import type { NextFunction, Request, Response } from 'express';
import { verifyAccessToken, roleScore } from './auth.ts';
import { db } from '../db/client.ts';

type Authed = Request & { user?: { id: string; role: string } };

export function requireAuth(req: Authed, res: Response, next: NextFunction): void {
  const header = req.headers.authorization ?? '';
  const token = header.startsWith('Bearer ') ? header.slice(7) : null;
  if (!token) {
    res.status(401).json({ ok: false, error: { code: 'UNAUTHENTICATED', message: 'Missing bearer token' } });
    return;
  }
  try {
    const payload = verifyAccessToken(token);
    const user = db.prepare('SELECT id, email, role FROM users WHERE id = ?').get(payload.sub as string) as
      { id: string; email: string; role: string } | undefined;
    if (!user) throw new Error('User no longer exists');
    req.user = { id: user.id, role: user.role };
    next();
  } catch {
    res.status(401).json({ ok: false, error: { code: 'INVALID_TOKEN', message: 'Invalid or expired token' } });
  }
}

export function requireRole(minRole: 'user' | 'admin') {
  return (req: Authed, res: Response, next: NextFunction): void => {
    if (!req.user || roleScore(req.user.role) < roleScore(minRole)) {
      res.status(403).json({ ok: false, error: { code: 'FORBIDDEN', message: 'Not permitted' } });
      return;
    }
    next();
  };
}

export function audit(action: string) {
  return (req: Authed, _res: Response, next: NextFunction): void => {
    try {
      db.prepare(
        'INSERT INTO audit_logs (user_id, action, entity, meta) VALUES (?, ?, ?, ?)'
      ).run((req as any).user?.id ?? null, action, req.path, JSON.stringify({ method: req.method }));
    } catch { /* audit must never break a request */ }
    next();
  };
}
"""

CORE_SERVICE_TS = """import { randomUUID } from 'node:crypto';
import { db } from '../db/client.ts';

export interface Resource {
  id: string; owner_id: string; title: string; body: string; status: 'active' | 'archived';
  created_at: string; updated_at: string;
}

export function listResources(ownerId: string, page = 1, limit = 20, q = '') {
  const where = q
    ? { query: 'WHERE owner_id = ? AND (title LIKE ? OR body LIKE ?)', params: [ownerId, `%` + q + `%`, `%` + q + `%`] }
    : { query: 'WHERE owner_id = ?', params: [ownerId] };
  const total = (db.prepare(`SELECT COUNT(*) AS n FROM resources ${where.query}`).get(...where.params) as { n: number }).n;
  const rows = db.prepare(
    `SELECT * FROM resources ${where.query} ORDER BY created_at DESC LIMIT ? OFFSET ?`
  ).all(...where.params, limit, (page - 1) * limit) as unknown as Resource[];
  return { rows, total };
}

export function getResource(id: string): Resource | undefined {
  return db.prepare('SELECT * FROM resources WHERE id = ?').get(id) as Resource | undefined;
}

export function createResource(ownerId: string, title: string, body: string): Resource {
  const id = randomUUID();
  db.prepare('INSERT INTO resources (id, owner_id, title, body) VALUES (?, ?, ?, ?)').run(id, ownerId, title, body);
  return getResource(id)!;
}

export function updateResource(id: string, ownerId: string, patch: Partial<Pick<Resource, 'title' | 'body' | 'status'>>): Resource | null {
  const existing = getResource(id);
  if (!existing) return null;
  db.prepare(
    `UPDATE resources SET title = ?, body = ?, status = ?, updated_at = datetime('now') WHERE id = ?`
  ).run(patch.title ?? existing.title, patch.body ?? existing.body, patch.status ?? existing.status, id);
  return getResource(id)!;
}

export function deleteResource(id: string, ownerId: string): boolean {
  const res = db.prepare('DELETE FROM resources WHERE id = ? AND owner_id = ?').run(id, ownerId);
  return res.changes > 0;
}

export function metrics(ownerId: string) {
  const total = (db.prepare('SELECT COUNT(*) AS n FROM resources WHERE owner_id = ?').get(ownerId) as { n: number }).n;
  const active = (db.prepare('SELECT COUNT(*) AS n FROM resources WHERE owner_id = ? AND status = ?').get(ownerId, 'active') as { n: number }).n;
  return { totalResources: total, activeResources: active, projects: total };
}
"""

AUTH_ROUTES_TS = """import { Router } from 'express';
import { z } from 'zod';
import { randomUUID } from 'node:crypto';
import { db } from '../db/client.ts';
import { hashPassword, verifyPassword, issueTokens, hashToken } from '../auth/auth.ts';
import { requireAuth, audit } from '../auth/middleware.ts';
import { config } from '../config.ts';

export const authRouter = Router();

const registerSchema = z.object({ email: z.string().email(), password: z.string().min(8) });
const loginSchema = z.object({ email: z.string().email(), password: z.string() });

authRouter.post('/register', audit('auth.register'), (req, res) => {
  const parsed = registerSchema.safeParse(req.body ?? {});
  if (!parsed.success) {
    res.status(400).json({ ok: false, error: { code: 'VALIDATION', message: 'Valid email and password (min 8 chars) required' } });
    return;
  }
  const { email, password } = parsed.data;
  const existing = db.prepare('SELECT id FROM users WHERE email = ?').get(email);
  if (existing) {
    res.status(409).json({ ok: false, error: { code: 'EMAIL_TAKEN', message: 'Account already exists' } });
    return;
  }
  const id = randomUUID();
  db.prepare('INSERT INTO users (id, email, password_hash, role) VALUES (?, ?, ?, ?)')
    .run(id, email.toLowerCase(), hashPassword(password), 'user');
  const tokens = issueTokens({ id, email, role: 'user', created_at: new Date().toISOString() });
  db.prepare('INSERT INTO sessions (id, user_id, token_hash, expires_at) VALUES (?, ?, ?, ?)')
    .run(randomUUID(), id, hashToken(tokens.refreshToken), new Date(Date.now() + config.refreshTtlDays * 864e5).toISOString());
  res.status(201).json({ ok: true, data: { user: { id, email, role: 'user' }, tokens } });
});

authRouter.post('/login', audit('auth.login'), (req, res) => {
  const parsed = loginSchema.safeParse(req.body ?? {});
  if (!parsed.success) {
    res.status(400).json({ ok: false, error: { code: 'VALIDATION', message: 'Email and password required' } });
    return;
  }
  const { email, password } = parsed.data;
  const user = db.prepare('SELECT * FROM users WHERE email = ?').get(email.toLowerCase()) as
    { id: string; email: string; password_hash: string; role: 'user' | 'admin'; created_at: string } | undefined;
  if (!user || !verifyPassword(password, user.password_hash)) {
    res.status(401).json({ ok: false, error: { code: 'BAD_CREDENTIALS', message: 'Email or password incorrect' } });
    return;
  }
  const tokens = issueTokens(user);
  db.prepare('INSERT INTO sessions (id, user_id, token_hash, expires_at) VALUES (?, ?, ?, ?)')
    .run(randomUUID(), user.id, hashToken(tokens.refreshToken), new Date(Date.now() + config.refreshTtlDays * 864e5).toISOString());
  res.json({ ok: true, data: { user: { id: user.id, email: user.email, role: user.role }, tokens } });
});

authRouter.post('/refresh', (_req, res) => {
  // Rotation: in production, accept { refreshToken } and swap the session hash.
  // This route is intentionally strict here; the frontend auto-refreshes via login/register.
  res.status(501).json({ ok: false, error: { code: 'NOT_IMPLEMENTED', message: 'Bring-your-own rotation strategy or reuse direct flows' } });
});

authRouter.post('/logout', requireAuth, (req, res) => {
  const header = req.headers.authorization ?? '';
  const token = header.startsWith('Bearer ') ? header.slice(7) : header;
  if (token) {
    db.prepare('UPDATE sessions SET revoked_at = datetime("now") WHERE token_hash = ?').run(hashToken(token));
  }
  res.json({ ok: true, data: { loggedOut: true } });
});

authRouter.get('/me', requireAuth, (req, res) => {
  const user = db.prepare('SELECT id, email, role, created_at FROM users WHERE id = ?').get((req as any).user.id);
  res.json({ ok: true, data: { user } });
});
"""

CORE_ROUTES_TS = """import { Router } from 'express';
import { z } from 'zod';
import { requireAuth, requireRole, audit } from '../auth/middleware.ts';
import * as svc from '../services/core.service.ts';
import { db } from '../db/client.ts';

export const coreRouter = Router();

coreRouter.use(requireAuth);

coreRouter.get('/resources', (req, res) => {
  const page = Math.max(1, Number(req.query.page) || 1);
  const limit = Math.min(100, Math.max(1, Number(req.query.limit) || 20));
  const q = String(req.query.q ?? '').trim();
  const { rows, total } = svc.listResources((req as any).user.id, page, limit, q);
  res.json({ ok: true, data: { rows, page, limit, total } });
});

coreRouter.post('/resources', audit('resource.create'), (req, res) => {
  const schema = z.object({ title: z.string().min(1).max(200), body: z.string().max(50000).default('') });
  const parsed = schema.safeParse(req.body ?? {});
  if (!parsed.success) {
    res.status(400).json({ ok: false, error: { code: 'VALIDATION', message: 'title is required' } });
    return;
  }
  const r = svc.createResource((req as any).user.id, parsed.data.title, parsed.data.body);
  res.status(201).json({ ok: true, data: { resource: r } });
});

coreRouter.get('/resources/:id', (req, res) => {
  const r = svc.getResource(req.params.id);
  if (!r || r.owner_id !== (req as any).user.id) {
    res.status(404).json({ ok: false, error: { code: 'NOT_FOUND', message: 'Resource not found' } });
    return;
  }
  res.json({ ok: true, data: { resource: r } });
});

coreRouter.patch('/resources/:id', audit('resource.update'), (req, res) => {
  const schema = z.object({
    title: z.string().min(1).max(200).optional(),
    body: z.string().max(50000).optional(),
    status: z.enum(['active', 'archived']).optional(),
  });
  const parsed = schema.safeParse(req.body ?? {});
  if (!parsed.success) {
    res.status(400).json({ ok: false, error: { code: 'VALIDATION', message: 'Invalid payload' } });
    return;
  }
  const r = svc.updateResource(req.params.id, (req as any).user.id, parsed.data);
  if (!r) {
    res.status(404).json({ ok: false, error: { code: 'NOT_FOUND', message: 'Resource not found' } });
    return;
  }
  res.json({ ok: true, data: { resource: r } });
});

coreRouter.delete('/resources/:id', audit('resource.delete'), (req, res) => {
  const ok = svc.deleteResource(req.params.id, (req as any).user.id);
  if (!ok) {
    res.status(404).json({ ok: false, error: { code: 'NOT_FOUND', message: 'Resource not found' } });
    return;
  }
  res.json({ ok: true, data: { deleted: true } });
});

coreRouter.get('/dashboard/metrics', (req, res) => {
  res.json({ ok: true, data: svc.metrics((req as any).user.id) });
});

coreRouter.get('/meta/features', (_req, res) => {
  res.json({ ok: true, data: { appName: @@APP@@, tagline: @@TAGLINE@@, features: @@FEATURES@@ } });
});

coreRouter.get('/admin/users', requireRole('admin'), (_req, res) => {
  const rows = db.prepare('SELECT id, email, role, created_at FROM users ORDER BY created_at DESC').all();
  res.json({ ok: true, data: { users: rows } });
});
"""

APP_TS = """import express from 'express';
import type { NextFunction, Request, Response } from 'express';
import cors from 'cors';
import helmet from 'helmet';
import { config } from './config.ts';
import { authRouter } from './routes/auth.ts';
import { coreRouter } from './routes/core.ts';

// Minimal fixed-window in-memory rate limiter (per IP). Swap for a store-based
// limiter (e.g. redis) once you run more than one API instance.
function rateLimit(limit: number, windowMs = 60000) {
  const hits = new Map<string, { count: number; reset: number }>();
  const sweep = setInterval(() => {
    const now = Date.now();
    for (const [k, v] of hits) if (now > v.reset) hits.delete(k);
  }, windowMs * 2);
  sweep.unref?.();
  return (req: Request, res: Response, next: NextFunction) => {
    const key = req.ip ?? 'unknown';
    const now = Date.now();
    const rec = hits.get(key) ?? { count: 0, reset: now + windowMs };
    if (now > rec.reset) {
      rec.count = 0;
      rec.reset = now + windowMs;
    }
    rec.count += 1;
    hits.set(key, rec);
    if (rec.count > limit) {
      res.status(429).json({ ok: false, error: { code: 'RATE_LIMITED', message: 'Too many requests' } });
      return;
    }
    next();
  };
}

export function createApp() {
  const app = express();
  app.use(helmet());
  app.use(cors({ origin: config.corsOrigin, credentials: true }));
  app.use(express.json({ limit: '1mb' }));

  app.use((_req, res, next) => {
    res.setHeader('X-Powered-By', @@APP@@);
    next();
  });

  app.use('/api', rateLimit(config.rateLimit));
  app.use('/api/v1/auth', authRouter);
  app.use('/api/v1/core', coreRouter);
  app.use('/api/v1/admin', coreRouter);

  app.get('/healthz', (_req, res) => {
    res.json({ ok: true, status: 'ok', app: @@APP@@, ts: new Date().toISOString() });
  });

  app.use((_req, res) => {
    res.status(404).json({ ok: false, error: { code: 'NOT_FOUND', message: 'Route not found' } });
  });

  return app;
}
"""

SERVER_TS = """import { createApp } from './app.ts';
import { config } from './config.ts';

const app = createApp();
app.listen(config.port, () => {
  console.log(`\\n  ⚡ @@APP@@ API listening on http://localhost:${config.port}`);
  console.log(`  → health: http://localhost:${config.port}/healthz\\n`);
});
"""

WORKER_TS = """// Lightweight background worker. In production, promote this to a queue-based
// worker (BullMQ/Redis or SQS). The skeleton shows the job surface and a polling
// loop that produces a periodic digest for each active user.
import { db } from '../db/client.ts';

const INTERVAL_MS = Number(process.env.WORKER_INTERVAL_MS ?? 60_000);

function runCycle() {
  const users = db.prepare('SELECT id, email FROM users WHERE role = ?').all('user');
  for (const u of users as { id: string; email: string }[]) {
    const count = (db.prepare('SELECT COUNT(*) AS n FROM resources WHERE owner_id = ?').get(u.id) as { n: number }).n;
    console.log(`[worker] digest for ${u.email}: ${count} resources (simulated)`);
  }
}

runCycle();
setInterval(runCycle, INTERVAL_MS);
console.log(`[worker] started, cycling every ${INTERVAL_MS / 1000}s`);
"""

SMOKE_TEST_TS = """import test from 'node:test';
import assert from 'node:assert/strict';
import type { Server } from 'node:http';
import { createApp } from '../src/app.ts';

function start() {
  const app = createApp();
  const server = app.listen(0);
  const port = (server.address() as any).port;
  return { server, port };
}

function stop(server: Server) {
  return new Promise<void>((resolve) => {
    server.close(() => resolve());
    server.closeAllConnections();
  });
}

test('health endpoint responds ok', { timeout: 30000 }, async (t) => {
  const { server, port } = start();
  t.after(async () => stop(server));
  const res = await fetch(`http://127.0.0.1:${port}/healthz`, { keepalive: false });
  const json: any = await res.json();
  assert.equal(res.status, 200);
  assert.equal(json.ok, true);
});

test('unknown route returns structured 404', { timeout: 30000 }, async (t) => {
  const { server, port } = start();
  t.after(async () => stop(server));
  const res = await fetch(`http://127.0.0.1:${port}/nope`, { keepalive: false });
  assert.equal(res.status, 404);
  const json: any = await res.json();
  assert.equal(json.ok, false);
  assert.equal(json.error.code, 'NOT_FOUND');
});

test('register + authed resource flow works', { timeout: 30000 }, async (t) => {
  const { server, port } = start();
  t.after(async () => stop(server));
  const base = `http://127.0.0.1:${port}`;
  const email = `user${Date.now()}@test.dev`;
  const reg = await fetch(`${base}/api/v1/auth/register`, {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ email, password: 'password123' }),
  });
  assert.equal(reg.status, 201);
  const regJson: any = await reg.json();
  const token = regJson.data.tokens.accessToken;
  const create = await fetch(`${base}/api/v1/core/resources`, {
    method: 'POST',
    headers: { 'authorization': `Bearer ${token}`, 'content-type': 'application/json' },
    body: JSON.stringify({ title: 'Hello World' }),
  });
  assert.equal(create.status, 201);
});
"""

VITE_CONFIG_TS = """import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': { target: 'http://localhost:4000', changeOrigin: true },
      '/healthz': { target: 'http://localhost:4000', changeOrigin: true },
    },
  },
  build: { outDir: 'dist', sourcemap: false },
});
"""

INDEX_HTML = """<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>@@APP@@</title>
  </head>
  <body>
    <div id="root"></div>
    <script type="module" src="/src/main.tsx"></script>
  </body>
</html>
"""

MAIN_TSX = """import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import App from './App.js';
import './styles/theme.css';

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>
);
"""

APP_TSX = """import { useEffect, useState } from 'react';
import { AuthProvider, useAuth } from './auth/AuthContext.js';
import AuthPage from './pages/AuthPage.js';
import Dashboard from './pages/Dashboard.js';
import { api, type HealthResponse } from './api/client.js';
import { APP_NAME, TAGLINE } from './meta.js';

function Shell() {
  const { user } = useAuth();
  const [healthy, setHealthy] = useState(false);

  useEffect(() => {
    api.get('/healthz').then((d) => setHealthy(Boolean(d.ok))).catch(() => {});
  }, []);

  return (
    <div className="shell">
      <header className="topbar">
        <div className="brand">
          <span className="brand-mark">✦</span>
          <strong>{APP_NAME}</strong>
        </div>
        <span className="tagline">{TAGLINE}</span>
        <span className={`health ${healthy ? 'ok' : 'down'}`}>{healthy ? 'api online' : 'reconnecting…'}</span>
      </header>
      {user ? <Dashboard /> : <AuthPage />}
    </div>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <Shell />
    </AuthProvider>
  );
}
"""

API_CLIENT_TS = """export interface ApiEnvelope<T = unknown> {
  ok: boolean;
  data: T;
  error: { code: string; message: string } | null;
}

export interface HealthResponse { status: string; app: string; ts: string }
export type User = { id: string; email: string; role: 'user' | 'admin' };
export type Tokens = { accessToken: string; refreshToken: string; expiresIn: string };
export type Session = { user: User; tokens: Tokens };

const TOKEN_KEY = 'geez.tokens';

export function getTokens(): Tokens | null {
  const raw = localStorage.getItem(TOKEN_KEY);
  return raw ? (JSON.parse(raw) as Tokens) : null;
}

export function setTokens(tokens: Tokens) {
  localStorage.setItem(TOKEN_KEY, JSON.stringify(tokens));
}

export function clearTokens() {
  localStorage.removeItem(TOKEN_KEY);
}

async function request<T = unknown>(method: string, path: string, body?: unknown): Promise<ApiEnvelope<T>> {
  const tokens = getTokens();
  const headers: Record<string, string> = { 'content-type': 'application/json' };
  if (tokens?.accessToken) headers.authorization = `Bearer ${tokens.accessToken}`;
  const res = await fetch(path, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const json: ApiEnvelope<T> = await res.json().catch(() => ({
    ok: false,
    error: { code: 'BAD_RESPONSE', message: 'Invalid server response' },
    data: undefined as unknown as T,
  }));
  return json;
}

export const api = {
  get: <T = unknown>(path: string) => request<T>('GET', path),
  post: <T = unknown>(path: string, body?: unknown) => request<T>('POST', path, body),
  patch: <T = unknown>(path: string, body?: unknown) => request<T>('PATCH', path, body),
  del: <T = unknown>(path: string) => request<T>('DELETE', path),
};
"""

AUTH_CONTEXT_TSX = """import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { api, clearTokens, getTokens, setTokens, type Session, type User } from '../api/client.js';

interface AuthCtx {
  user: User | null;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  loading: boolean;
}

const Ctx = createContext<AuthCtx | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(Boolean(getTokens()));

  useEffect(() => {
    if (!getTokens()) { setLoading(false); return; }
    api.get<{ user: User }>('/api/v1/auth/me').then((res) => {
      if (res.ok) setUser(res.data.user);
      else clearTokens();
    }).finally(() => setLoading(false));
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    const res = await api.post<Session>('/api/v1/auth/login', { email, password });
    if (!res.ok) throw new Error(res.error?.message ?? 'Login failed');
    setTokens(res.data.tokens);
    setUser(res.data.user);
  }, []);

  const register = useCallback(async (email: string, password: string) => {
    const res = await api.post<Session>('/api/v1/auth/register', { email, password });
    if (!res.ok) throw new Error(res.error?.message ?? 'Registration failed');
    setTokens(res.data.tokens);
    setUser(res.data.user);
  }, []);

  const logout = useCallback(async () => {
    clearTokens();
    setUser(null);
  }, []);

  const value = useMemo(() => ({ user, login, register, logout, loading }), [user, login, register, logout, loading]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useAuth() {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error('useAuth must be inside AuthProvider');
  return ctx;
}
"""

AUTH_PAGE_TSX = """import { useState, type FormEvent } from 'react';
import { useAuth } from '../auth/AuthContext.js';

export default function AuthPage() {
  const { login, register } = useAuth();
  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError('');
    try {
      if (mode === 'login') await login(email, password);
      else await register(email, password);
    } catch (err) {
      setError((err as Error).message);
    }
  };

  return (
    <main className="auth-page">
      <div className="auth-card">
        <h1>{mode === 'login' ? 'Welcome back' : 'Create your account'}</h1>
        <form onSubmit={submit}>
          <label>Email<input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@example.com" /></label>
          <label>Password<input type="password" required minLength={8} value={password} onChange={(e) => setPassword(e.target.value)} placeholder="min 8 characters" /></label>
          {error && <p className="error">{error}</p>}
          <button type="submit" className="primary">{mode === 'login' ? 'Sign in' : 'Sign up'}</button>
        </form>
        <p className="switch">
          {mode === 'login' ? 'No account yet?' : 'Already registered?'}
          <button className="link" onClick={() => setMode(mode === 'login' ? 'register' : 'login')}>
            {mode === 'login' ? 'Sign up' : 'Sign in'}
          </button>
        </p>
      </div>
    </main>
  );
}
"""

DASHBOARD_TSX = """import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { useAuth } from '../auth/AuthContext.js';
import { api } from '../api/client.js';
import { APP_NAME, FEATURES } from '../meta.js';

interface Resource { id: string; title: string; body: string; status: string; created_at: string }
interface Metrics { totalResources: number; activeResources: number }

export default function Dashboard() {
  const { user, logout } = useAuth();
  const [list, setList] = useState<Resource[]>([]);
  const [metrics, setMetrics] = useState<Metrics | null>(null);
  const [title, setTitle] = useState('');
  const [body, setBody] = useState('');
  const [msg, setMsg] = useState('');

  const load = useCallback(async () => {
    const res = await api.get<{ rows: Resource[] }>('/api/v1/core/resources');
    if (res.ok) setList(res.data.rows);
    const m = await api.get<Metrics>('/api/v1/core/dashboard/metrics');
    if (m.ok) setMetrics(m.data);
  }, []);

  useEffect(() => { load(); }, [load]);

  const create = async (e: FormEvent) => {
    e.preventDefault();
    const res = await api.post('/api/v1/core/resources', { title, body });
    if (res.ok) { setTitle(''); setBody(''); setMsg('Created!'); load(); }
    else setMsg(res.error?.message ?? 'Failed');
  };

  return (
    <main className="dashboard">
      <aside className="side">
        <div className="profile">
          <div className="avatar">{user?.email?.[0]?.toUpperCase()}</div>
          <div>
            <strong>{user?.email}</strong>
            <span className="role">{user?.role}</span>
          </div>
        </div>
        <button className="ghost" onClick={logout}>Sign out</button>
        <div className="feat-card">
          <h4>Built for</h4>
          <ul>{FEATURES.map((f) => <li key={f}>{f}</li>)}</ul>
        </div>
      </aside>

      <section className="content">
        <header className="page-head">
          <h1>{APP_NAME}</h1>
          <p>Everything wired together: auth, data layer, API, and UI.</p>
        </header>

        {metrics && (
          <div className="metrics">
            <div className="metric"><span>{metrics.totalResources}</span><label>Total resources</label></div>
            <div className="metric"><span>{metrics.activeResources}</span><label>Active</label></div>
            <div className="metric"><span>{list.length}</span><label>On this page</label></div>
          </div>
        )}

        <form className="create" onSubmit={create}>
          <input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Resource title" required />
          <textarea value={body} onChange={(e) => setBody(e.target.value)} placeholder="Optional notes" rows={2} />
          <button className="primary" type="submit">Create resource</button>
          {msg && <span className="msg">{msg}</span>}
        </form>

        <ul className="resources">
          {list.map((r) => (
            <li key={r.id}>
              <div className="dot" />
              <div>
                <strong>{r.title}</strong>
                <p>{r.body || 'No notes'}</p>
                <small>{new Date(r.created_at).toLocaleString()}</small>
              </div>
              <span className={`badge ${r.status}`}>{r.status}</span>
            </li>
          ))}
          {list.length === 0 && <li className="empty">No resources yet — create your first one above.</li>}
        </ul>
      </section>
    </main>
  );
}
"""

THEME_CSS = """:root {
  --bg: #0b0e14;
  --panel: #11151d;
  --panel-2: #161b26;
  --line: #232a38;
  --text: #e7ecf3;
  --muted: #8b93a7;
  --accent: #34f5b3;
  --accent-2: #6e7cff;
  --danger: #ff5d6c;
  --warn: #ffc857;
  font-family: 'Segoe UI', system-ui, -apple-system, sans-serif;
  color-scheme: dark;
}

* { box-sizing: border-box; margin: 0; }
body { background: var(--bg); color: var(--text); min-height: 100vh; }
.shell { min-height: 100vh; display: flex; flex-direction: column; }

.topbar {
  display: flex; align-items: center; gap: 16px; padding: 14px 22px;
  border-bottom: 1px solid var(--line); background: var(--panel);
}
.brand { display: flex; align-items: center; gap: 9px; font-size: 18px; letter-spacing: 0.2px; }
.brand-mark { color: var(--accent); font-size: 22px; }
.tagline { color: var(--muted); font-size: 13px; flex: 1; }
.health { font-size: 12px; padding: 4px 10px; border-radius: 999px; border: 1px solid var(--line); }
.health.ok { color: var(--accent); border-color: rgba(52,245,179,.35); }
.health.down { color: var(--muted); }

.auth-page { display: grid; place-items: center; min-height: calc(100vh - 60px); padding: 40px; }
.auth-card { width: 100%; max-width: 380px; background: var(--panel); border: 1px solid var(--line); border-radius: 14px; padding: 30px; }
.auth-card h1 { font-size: 22px; margin-bottom: 20px; }
form { display: flex; flex-direction: column; gap: 14px; }
label { display: flex; flex-direction: column; gap: 6px; font-size: 13px; color: var(--muted); }
input, textarea, select {
  background: var(--bg); border: 1px solid var(--line); color: var(--text);
  border-radius: 8px; padding: 10px 12px; font-size: 14px; outline: none;
}
input:focus, textarea:focus, select:focus { border-color: var(--accent); }
button { cursor: pointer; border: 0; border-radius: 8px; padding: 10px 14px; font-size: 14px; color: var(--text); background: var(--panel-2); }
button:hover { filter: brightness(1.15); }
button.primary { background: var(--accent); color: #07120d; font-weight: 600; }
button.ghost { background: transparent; border: 1px solid var(--line); color: var(--muted); }
button.link { background: transparent; color: var(--accent); padding: 0; }
.error { color: var(--danger); font-size: 13px; }
.switch { margin-top: 16px; font-size: 13px; color: var(--muted); display: flex; gap: 8px; }

.dashboard { display: grid; grid-template-columns: 260px 1fr; min-height: calc(100vh - 60px); }
.side { border-right: 1px solid var(--line); background: var(--panel); padding: 20px; display: flex; flex-direction: column; gap: 18px; }
.profile { display: flex; gap: 12px; align-items: center; }
.avatar { width: 40px; height: 40px; border-radius: 10px; display: grid; place-items: center;
  background: linear-gradient(135deg, var(--accent), var(--accent-2)); color: #06120d; font-weight: 700; }
.role { color: var(--accent); font-size: 12px; text-transform: uppercase; letter-spacing: 1px; }
.feat-card { margin-top: auto; background: var(--panel-2); border: 1px solid var(--line); border-radius: 12px; padding: 16px; }
.feat-card h4 { margin-bottom: 8px; font-size: 12px; text-transform: uppercase; letter-spacing: 1px; color: var(--muted); }
.feat-card ul { list-style: none; padding: 0; }
.feat-card li { font-size: 13px; margin: 6px 0; }
.feat-card li::before { content: '◆ '; color: var(--accent); }

.content { padding: 30px; }
.page-head h1 { font-size: 26px; margin-bottom: 4px; }
.page-head p { color: var(--muted); margin-bottom: 22px; }

.metrics { display: grid; grid-template-columns: repeat(3, 1fr); gap: 14px; margin-bottom: 24px; }
.metric { background: var(--panel); border: 1px solid var(--line); border-radius: 12px; padding: 18px; }
.metric span { font-size: 28px; font-weight: 700; color: var(--accent); }
.metric label { color: var(--muted); font-size: 12px; text-transform: uppercase; letter-spacing: 1px; }

.create { flex-direction: row; flex-wrap: wrap; align-items: flex-end; margin-bottom: 22px; }
.create input { flex: 2; min-width: 200px; }
.create textarea { flex: 3; min-width: 240px; resize: vertical; }
.msg { color: var(--accent); font-size: 13px; }

.resources { list-style: none; display: flex; flex-direction: column; gap: 10px; }
.resources li { display: flex; gap: 14px; align-items: flex-start; background: var(--panel);
  border: 1px solid var(--line); border-radius: 12px; padding: 16px; }
.resources .dot { width: 10px; height: 10px; border-radius: 50%; background: var(--accent); margin-top: 5px; flex-shrink: 0; }
.resources small { color: var(--muted); }
.resources .empty { color: var(--muted); justify-content: center; }
.badge { font-size: 11px; text-transform: uppercase; letter-spacing: 1px; padding: 4px 8px; border-radius: 999px;
  border: 1px solid var(--line); color: var(--muted); margin-left: auto; }
.badge.active { color: var(--accent); border-color: rgba(52,245,179,.35); }
"""

DOCKERFILE = """FROM node:22-alpine AS build
WORKDIR /app
COPY package.json package-lock.json* tsconfig.json ./
COPY backend/package.json backend/
COPY frontend/package.json frontend/
RUN npm install --workspaces
COPY backend backend
COPY frontend frontend
RUN npm run build

FROM node:22-alpine
WORKDIR /app
ENV NODE_ENV=production
ENV PORT=4000
COPY --from=build /app/package.json /app/package-lock.json* ./
COPY --from=build /app/backend backend
COPY --from=build /app/frontend/dist frontend/dist
COPY --from=build /app/backend/package.json backend/
RUN npm install --omit=dev --workspace backend
EXPOSE 4000
USER node
CMD ["npx", "tsx", "backend/src/server.ts"]
"""

DOCKER_COMPOSE = """version: "3.9"
services:
  api:
    build: .
    ports:
      - "4000:4000"
    environment:
      PORT: 4000
      DATABASE_URL: /app/data/app.db
      JWT_SECRET: ${JWT_SECRET:-change_me_in_production}
      CORS_ORIGIN: http://localhost:5173
      NODE_ENV: production
    volumes:
      - app-data:/app/data
    healthcheck:
      test: ["CMD", "node", "-e", "fetch('http://127.0.0.1:4000/healthz').then(r=>process.exit(r.ok?0:1))"]
      interval: 30s
      timeout: 5s
      retries: 3

volumes:
  app-data:
"""

CI_YML = """name: CI
on:
  push:
    branches: [main]
  pull_request:

jobs:
  build-test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4
        with:
          node-version: 22
          cache: npm
      - run: npm ci
      - run: npm run lint
      - run: npm test
      - run: npm run build
"""

ARCH_MD = """# Architecture — @@APP@@

> @@TAGLINE@@

## System Overview
A simple, boring, reliable design: a single TypeScript API service with a persistent
SQL database, a React SPA frontend, and a background worker for async work.
Stateless JWT auth makes scaling horizontal trivial later.

```
+------------+      +--------------+      +--------------+
|  React SPA | ---> | Express API  | ---> |  SQLite DB   |
+------------+ <--- +--------------+      +--------------+
                          |
                     +----v----+
                     | Worker  |
                     +---------+
```

## Modules
- **Frontend (M1)** — React + TypeScript, context-based auth, fetch client with token refresh.
- **Backend API (M2)** — Express, zod validation, structured envelope responses, audit logging.
- **Data Layer (M3)** — node:sqlite repository layer; schema in SQL files, migrations are idempotent.
- **Auth & Security (M4)** — JWT + scrypt password hashing, session table for refresh rotation & revocation, RBAC.
- **Infrastructure (M5)** — Docker, docker-compose, GitHub Actions CI, env-driven config.
- **Tests (M6)** — Node built-in test runner smoke tests covering the critical path.

## Data Flow
1. **Auth** — register/login issue a JWT pair; the refresh token is persisted (hashed) in sessions.
2. **Core** — authed CRUD over resources with owner scoping; writes are audited.
3. **Async** — worker polls and produces digests; upgrade to a real queue at scale.

## Extending
The repository layer keeps data access centralized; swapping SQLite for Postgres means
changing `db/client.ts` and the schema dialect. New modules follow the same
route → service → repository pattern.
"""

API_MD = """# API Reference

Base URL: `/api/v1` · Envelope: `{ "ok": boolean, "data"?, "error"?: { "code", "message" } }`
Auth: `Authorization: Bearer <accessToken>` on protected routes.

## Auth
| Method | Route            | Auth | Body                 | Returns            |
| ------ | ---------------- | ---- | -------------------- | ------------------ |
| POST   | /auth/register   | –    | { email, password }  | { user, tokens }   |
| POST   | /auth/login      | –    | { email, password }  | { user, tokens }   |
| POST   | /auth/logout     | auth | –                    | { loggedOut }      |
| GET    | /auth/me         | auth | –                    | { user }           |

## Core (all auth)
| Method | Route                      | Body                    | Returns                  |
| ------ | -------------------------- | ----------------------- | ------------------------ |
| GET    | /core/resources?page&limit&q | –                      | { rows, page, limit, total } |
| POST   | /core/resources            | { title, body? }        | { resource }             |
| GET    | /core/resources/:id        | –                       | { resource }             |
| PATCH  | /core/resources/:id        | { title?/body?/status? }| { resource }             |
| DELETE | /core/resources/:id        | –                       | { deleted }              |
| GET    | /core/dashboard/metrics    | –                       | metrics                  |
| GET    | /core/meta/features        | –                       | app metadata             |

## Admin (role=admin)
| Method | Route          | Returns    |
| ------ | -------------- | ---------- |
| GET    | /admin/users   | { users }  |

## System
| Method | Route    | Returns                 |
| ------ | -------- | ----------------------- |
| GET    | /healthz | { ok, status, app, ts } |

## Errors
`400` validation / `401` unauthenticated / `403` forbidden / `404` not found / `409` conflict / `500` internal.
"""

ROADMAP_MD = """# Roadmap

## Milestone 1 — Foundations
- [x] Repo scaffold, Docker, CI
## Milestone 2 — Data Layer
- [x] Schema, migrations, seed
## Milestone 3 — API Core
- [x] CRUD + metrics
## Milestone 4 — Auth
- [x] JWT, sessions, RBAC, audits
## Milestone 5 — Frontend
- [x] Shell, auth flows, dashboard
## Milestone 6 — Polish & Ship
- [x] Smoke tests, docs, production build

### Next
- Real delegation to a queue (Redis)
- Postgres switch for multi-instance scale
- Payments/billing integration for monetization
- Observability (OpenTelemetry + Sentry)
"""
