# Stdlib SVG generator for the two INCEPTIQ architecture diagrams (light theme, one accent).
# PROTOLAB is drawn as ADR 0012 §12's two runs only: no k = 3 anywhere.
import sys
from xml.sax.saxutils import escape

INK, MUTED, LINE, ACCENT, ACCENT_BG, PANEL, CHIP = "#1f2937", "#6b7280", "#d1d5db", "#2563eb", "#eff6ff", "#f9fafb", "#ffffff"
BADGE = {"Live": ("#ecfdf5", "#047857"), "Planned": ("#f3f4f6", "#374151"), "Store": ("#eef2ff", "#4338ca")}
FONT = "Inter, ui-sans-serif, system-ui, -apple-system, 'Segoe UI', sans-serif"

class SVG:
    def __init__(s, w, h, title, subtitle):
        s.w, s.h, s.out = w, h, []
        s.text(40, 46, title, 24, INK, weight=700)
        s.text(40, 72, subtitle, 14, MUTED)
    def text(s, x, y, t, size=13, color=INK, weight=400, anchor="start"):
        s.out.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" font-weight="{weight}" text-anchor="{anchor}">{escape(t)}</text>')
    def rect(s, x, y, w, h, fill=PANEL, stroke=LINE, r=10, dash=False, sw=1):
        d = ' stroke-dasharray="6 4"' if dash else ""
        s.out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{d}/>')
    def panel(s, x, y, w, h, title, accent=False, note=None):
        s.rect(x, y, w, h, ACCENT_BG if accent else PANEL, ACCENT if accent else LINE, 12, sw=1.5 if accent else 1)
        s.text(x + 16, y + 26, title, 15, ACCENT if accent else INK, 700)
        if note: s.text(x + w - 16, y + 26, note, 12, MUTED, anchor="end")
    def box(s, x, y, w, h, title, lines=(), size=12.5, accent=False):
        s.rect(x, y, w, h, CHIP, ACCENT if accent else LINE, 8, sw=1.5 if accent else 1)
        s.text(x + 12, y + 22, title, 13.5, ACCENT if accent else INK, 600)
        for i, ln in enumerate(lines):
            s.text(x + 12, y + 42 + i * 18, ln, size, MUTED)
    def chips(s, x, y, w, items, h=30, gap=8):
        """Lay chips left to right, wrapping inside width w. Returns bottom y."""
        cx, cy = x, y
        for it in items:
            cw = 16 + len(it) * 6.9
            if cx + cw > x + w: cx, cy = x, cy + h + gap
            s.rect(cx, cy, cw, h, CHIP, LINE, 15)
            s.text(cx + cw / 2, cy + 20, it, 12.5, INK, anchor="middle")
            cx += cw + gap
        return cy + h
    def badge(s, x, y, label):
        bg, fg = BADGE[label]; bw = 14 + len(label) * 6.6
        s.rect(x, y, bw, 22, bg, bg, 11)
        s.text(x + bw / 2, y + 15, label, 11.5, fg, 600, "middle")
        return bw
    def arrow(s, pts, label=None, lx=None, ly=None, dash=False, color=MUTED, both=False):
        d = " ".join(f"{'M' if i == 0 else 'L'}{x},{y}" for i, (x, y) in enumerate(pts))
        da = ' stroke-dasharray="6 4"' if dash else ""
        ms = ' marker-start="url(#arr-s)"' if both else ""
        s.out.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="1.6"{da} marker-end="url(#arr)"{ms}/>')
        if label:
            tw = len(label) * 6.6 + 12
            s.rect(lx - tw / 2, ly - 14, tw, 20, "#ffffff", "#ffffff", 4)
            s.text(lx, ly + 1, label, 12, MUTED, anchor="middle")
    def line(s, pts, color=MUTED):
        d = " ".join(f"{'M' if i == 0 else 'L'}{x},{y}" for i, (x, y) in enumerate(pts))
        s.out.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="1.6"/>')
    def step(s, x, y, n):
        s.out.append(f'<circle cx="{x}" cy="{y}" r="11" fill="{ACCENT}"/>')
        s.text(x, y + 4.5, str(n), 12, "#ffffff", 700, "middle")
    def save(s, path):
        defs = (f'<defs><marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
                f'<path d="M0,0 L10,5 L0,10 z" fill="{MUTED}"/></marker>'
                f'<marker id="arr-s" viewBox="0 0 10 10" refX="1" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
                f'<path d="M0,0 L10,5 L0,10 z" fill="{MUTED}"/></marker></defs>')
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{s.w}" height="{s.h}" viewBox="0 0 {s.w} {s.h}" font-family="{FONT}">'
               f'{defs}<rect width="100%" height="100%" fill="#ffffff"/>{"".join(s.out)}</svg>')
        open(path, "w", encoding="utf-8").write(svg)

COLS, CW = (360, 641, 922), 258  # the INCEPTIQ panel's three columns (high level)

def high_level(path):
    s = SVG(1600, 1190, "INCEPTIQ · high-level architecture",
            "Business logic conformance & simulation · a request → LOGIQ → PROTOLAB's two runs → PACTIQ's signed contract")
    # People
    s.panel(40, 100, 240, 820, "People")
    s.box(56, 140, 208, 102, "Requester", ["Asks in business words", "Answers intent questions"])
    s.box(56, 258, 208, 120, "Departments · people", ["Answer rule questions", "Decide a close call", "Sign the contract"])
    s.box(56, 394, 208, 84, "Developers · testers", ["Contract + conformance"])
    s.box(56, 494, 208, 102, "Admin", ["Connects systems (OAuth)", "Knowledge base"])
    # INCEPTIQ
    s.panel(340, 100, 860, 820, "INCEPTIQ", accent=True, note="GCP: Cloud CDN + Cloud Run")
    s.box(360, 140, 820, 116, "Web · Next.js")
    s.chips(372, 178, 796, ["Home · Requests", "CR page: Impact · Simulate · Contract · Timeline", "For you · notices",
                            "Integrations store", "Knowledge base (admins)", "Business profile · people"])
    s.box(COLS[0], 290, CW, 92, "API · FastAPI", ["REST", "POST → event + job → 202"])
    s.box(COLS[1], 290, CW, 92, "Queue · Redis + saq", ["inceptiq · index · tickets · trial", "timers as scheduled jobs"])
    s.box(COLS[2], 290, CW, 92, "Worker", ["runs the queued jobs", "agents on Google ADK"])
    agents = [
        ("LOGIQ · investigate", ["Clarifier: what's unclear, held", "Explorer: asks what code can't settle", "Linker: words → code, model",
                                 "Matcher: department, else requester", "Suggester · Titler", "No change asked → turned back"]),
        ("PROTOLAB · two runs", ["Frame: params, cases (workhorse)", "Run 1 Logic: workhorse", "Run 2 Cases + Logic: crosscheck",
                                 "Evaluator: blind, both orders", "Code picks a run · rounds decimals", "Close call → asked of the business"]),
        ("PACTIQ · the contract", ["Code, no model call", "Built once every rule is approved", "Signed by departments, people",
                                   "Conformance: as-is vs to-be", "Re-derives on a new commit", "Follow-ups inherit signed cases"]),
    ]
    for x, (title, lines) in zip(COLS, agents):
        s.box(x, 424, CW, 168, title, lines, size=12, accent=True)
    s.box(COLS[0], 640, CW, 104, "Code index + knowledge", ["Code graph · text.db per commit", "Anaplan model maps", "Signed contracts · decisions"])
    s.box(COLS[1], 640, CW, 104, "Sandbox · no egress", ["Runs both runs' code", "on every case: the figures", "no secret · no volume · 5 s"])
    s.box(COLS[2], 640, CW, 104, "Core · deterministic code", ["Ledger · fingerprint · risk", "Routing · conformance", "Plugin registry + SDK"])
    s.box(360, 768, 820, 112, "Facades · zero direct dependencies")
    s.chips(372, 806, 796, ["llm (LiteLLM)", "runtime (ADK)", "db", "http", "queue (saq)", "redis", "sandbox",
                            "indexer (CodeGraph)", "codetext", "workspace (git)", "blobs (GCS)", "logging", "cache"])
    s.text(770, 904, "Stages hand over through the ledger, never call each other · every figure comes from code or the sandbox", 12, MUTED, anchor="middle")
    # Connected systems
    s.panel(1260, 100, 300, 820, "Connected systems", note="per project")
    rows = [("GitHub App", "Live", "code · a clone per sync"), ("Azure DevOps", "Live", "code · Entra ID or a token"), ("Jira (OAuth 3LO)", "Live", "tickets become CRs"),
            ("Anaplan (OAuth)", "Live", "models · formulas"), ("Database (read-only role)", "Live", "Postgres · MySQL · BigQuery"),
            ("HubSpot · CRM", "Planned", ""), ("Microsoft 365 (Graph)", "Planned", ""),
            ("Oracle Fusion · finance", "Planned", ""), ("Third-party plugins", "Store", "SDK only")]
    for i, (name, b, detail) in enumerate(rows):
        y = 140 + i * 66
        s.rect(1276, y, 268, 54, CHIP, LINE, 8)
        s.text(1290, y + 22, name, 13.5, INK, 600)
        bw = s.badge(1290, y + 28, b)
        if detail: s.text(1290 + bw + 8, y + 43, detail, 12, MUTED)
    s.text(1276, 760, "Systems of record are read-only", 12, MUTED)
    s.text(1276, 778, "Writeback: opt-in, not built", 12, MUTED)
    # Arrows: people, the request path, the stages
    s.arrow([(280, 198), (360, 198)], both=True); s.step(310, 198, 1)
    s.text(310, 178, "ask", 12, MUTED, anchor="middle")
    s.text(310, 228, "answer", 12, MUTED, anchor="middle")
    s.text(310, 244, "sign", 12, MUTED, anchor="middle")
    s.arrow([(489, 256), (489, 290)], both=True)
    s.text(504, 278, "same-origin REST · polls a running stage", 12, MUTED)
    s.arrow([(618, 336), (641, 336)]); s.arrow([(899, 336), (922, 336)])
    s.line([(1051, 382), (1051, 400)]); s.line([(489, 400), (1051, 400)])
    for x in (489, 770, 1051):
        s.arrow([(x, 400), (x, 424)])
    s.step(472, 412, 2)
    s.arrow([(618, 472), (641, 472)]); s.step(629.5, 448, 3)
    s.arrow([(899, 472), (922, 472)]); s.step(910.5, 448, 4)
    for x in (489, 770, 1051):
        s.arrow([(x, 592), (x, 640)], both=True)
    s.text(504, 620, "reads", 12, MUTED); s.text(785, 620, "code + records → figures", 12, MUTED); s.text(1066, 620, "builds, checks", 12, MUTED)
    s.arrow([(1200, 336), (1260, 336)], both=True)
    s.text(1230, 308, "plugin", 12, MUTED, anchor="middle")
    s.text(1230, 324, "reads", 12, MUTED, anchor="middle")
    # Bottom platform row
    s.panel(40, 970, 460, 190, "Models · via LiteLLM (aliases)")
    for i, (t, c) in enumerate([("workhorse → Claude Opus 5.5 · LOGIQ, the Frame, Run 1", INK),
                                ("everyday → Claude Sonnet 5.5 · the Suggester", INK),
                                ("crosscheck → Gemini 4 Neon at medium · Run 2", INK),
                                ("evaluator → Gemini 4 Hydrogen · blind, never a generator", INK),
                                ("fast → Gemini 3.5 Flash · embed → gemini-embedding-2", INK),
                                ("API keys, or Vertex AI", MUTED),
                                ("config/models.yaml is the only place naming providers", MUTED)]):
        s.text(56, 1018 + i * 20, t, 12.5 if c == INK else 12, c)
    s.panel(530, 970, 660, 190, "Google Cloud")
    s.chips(546, 1006, 630, ["Cloud Run (api, worker, sandbox)", "Memorystore Redis (saq)", "Cloud CDN + LB (static web)",
                             "Cloud SQL · Postgres + pgvector", "Vertex AI (Claude, Gemini)", "Secret Manager + KMS",
                             "Cloud NAT (static egress IP)", "BigQuery + Looker (evals)", "Cloud Logging + Trace", "Cloud Storage · code index (CMEK)"])
    s.panel(1220, 970, 340, 190, "Ledger · Postgres is the truth")
    for i, (t, c) in enumerate([("Events, questions, decisions", INK), ("signatures are events", MUTED),
                                ("Simulations: runs · cases · picks", INK), ("Contracts pinned to the fingerprint", INK),
                                ("Follow-ups: follows · inherits", INK), ("Knowledge base reads all of it", MUTED)]):
        s.text(1236, 1018 + i * 22, t, 12.5 if c == INK else 12, c)
    s.line([(770, 920), (770, 945)])
    s.line([(270, 945), (1390, 945)])
    for x in (270, 860, 1390):
        s.arrow([(x, 945), (x, 970)])
    s.save(path)

def low_level(path):
    s = SVG(1800, 1620, "INCEPTIQ · low-level architecture",
            "Components, facades and the flow: request → event → job → LOGIQ → PROTOLAB's two runs → PACTIQ's contract")
    # Row 1: web
    s.panel(40, 100, 1720, 150, "web/ · Next.js · React · HeroUI")
    s.box(56, 138, 300, 96, "app/", ["routes: Home · Requests · the CR page", "Integrations · Knowledge base · profile"])
    s.box(372, 138, 520, 96, "features/*", ["requests (thread · questions · impact · stage · timeline)",
                                            "simulate · contract · integrations · knowledge · profile", "app-frame (For you, the bell)"])
    s.box(908, 138, 440, 96, "lib/ facades", ["api (OpenAPI types) · query · auth (CASL)", "log (→ /api/client-logs) · dates · env (zod)"])
    s.box(1364, 138, 380, 96, "ui/ · design system", ["the shared components", "design tokens"])
    # Row 2: api + queue
    s.panel(40, 290, 1120, 170, "core/api · FastAPI")
    s.box(56, 328, 360, 116, "Routers", ["profile · integrations · connect · tables", "crs · questions · simulate · contracts · timeline",
                                         "business_users · kb · notices · suggestions"])
    s.box(432, 328, 360, 116, "Auth", ["built-in users or a vendor session", "admin · editor · viewer (access only)"])
    s.box(808, 328, 336, 116, "Dependencies", ["the CR and the caller, checked once", "admin-only routes · idempotent POSTs"])
    s.panel(1200, 290, 560, 170, "core/queue · saq on Redis")
    s.box(1216, 328, 260, 116, "Redis", ["one store, four queues", "timers as scheduled jobs", "recover re-enqueues on boot"])
    s.box(1488, 328, 256, 116, "Queues", ["inceptiq: the CR loop's stages", "index: syncs (repos, models)", "tickets: the 30 s Jira tick", "trial: Try your own"])
    # Row 3: worker, loop, agents
    s.panel(40, 500, 1720, 380, "core/worker · core/cr (the loop) · core/agents (Google ADK behind core/agents/runtime)")
    s.box(56, 538, 260, 322, "CR loop · core/cr", ["append-only events (ledger)", "lifecycle: allowed moves only", "fingerprint → resets approvals",
                                                   "settle picks the next stage", "stages share only the ledger", "risk + routing in code",
                                                   "explore: index → impact → link"])
    s.box(336, 538, 280, 206, "LOGIQ · investigate", ["Clarifier · workhorse: holds its questions", "Explorer · workhorse: code first, then asks",
                                                      "Linker · fast: words → code, model", "Matcher · fast: area → dept or none",
                                                      "Suggester · everyday", "Titler · fast", "no change asked → turned back"], accent=True)
    s.box(636, 538, 748, 206, "PROTOLAB · simulate · two runs", accent=True)
    s.box(652, 609, 120, 54, "Frame", ["workhorse"])
    s.box(796, 576, 214, 54, "Run 1 · Logic", ["workhorse · Claude Opus 5.5"])
    s.box(796, 642, 214, 54, "Run 2 · Cases + Logic", ["crosscheck · Gemini 4 Neon"])
    s.box(1034, 609, 150, 54, "Sandbox", ["no egress"])
    s.box(1208, 576, 164, 54, "Evaluator", ["blind · both orders"])
    s.box(1208, 642, 164, 54, "Code picks", ["a run per system"])
    s.arrow([(772, 636), (784, 636), (784, 603), (796, 603)]); s.arrow([(772, 636), (784, 636), (784, 669), (796, 669)])
    s.arrow([(1010, 603), (1022, 603), (1022, 636), (1034, 636)]); s.arrow([(1010, 669), (1022, 669), (1022, 636), (1034, 636)])
    s.arrow([(1184, 636), (1196, 636), (1196, 603), (1208, 603)]); s.arrow([(1290, 630), (1290, 642)])
    s.text(652, 716, "Code gates each run: cites · AST · trace · figures · drafts. Both programs run on both runs' cases.", 12, MUTED)
    s.text(652, 734, "Code rounds decimals by a sourced rule; a what-if proposes nothing. A close call left unasked drops only its cases.", 12, MUTED)
    s.box(1404, 538, 340, 206, "PACTIQ · the contract (code)", ["No model call", "built once every stated rule is approved",
                                                               "signers: departments, people", "signatures pinned to the fingerprint",
                                                               "conformance: as-is vs signed to-be", "re-derives on a new commit",
                                                               "follow-ups inherit, replace"], accent=True)
    s.box(336, 760, 1408, 100, "Agent facades")
    s.chips(348, 798, 1384, ["runtime: AgentSpec → ADK", "models: alias → core/llm", "prompts: versioned files + hash",
                             "structured output · one retry", "number-word checks (no figures)", "a deadline per model call", "agent_run: tokens · cost · time · tries"])
    # Row 4: domain
    s.panel(40, 920, 1720, 130, "core domain (no third-party imports)")
    s.chips(56, 962, 1690, ["lifecycle (pure)", "risk: impact × likelihood, floors · routing", "contract · conformance · coverage · flow (pure)",
                            "knowledge: ledger · graph · retrieval · repo, model and system maps",
                            "integrations: registry (entry points) + inceptiq_sdk", "engine (integer cents, half-up)"])
    # Row 5: facades
    s.panel(40, 1090, 1720, 120, "core facades · each wraps exactly one library (import-linter enforced)", note="secrets come with the deploy")
    s.chips(56, 1132, 1690, ["llm → LiteLLM Router (config/models.yaml)", "agents/runtime → Google ADK", "db → SQLAlchemy 2 · Alembic · pgvector",
                             "http → httpx + tenacity", "queue → saq", "redis → redis-py", "logging → structlog", "tracing → OpenTelemetry", "sandbox → the sandbox service",
                             "indexer → CodeGraph CLI", "codetext → SQLite FTS5", "workspace → git", "blobs → Cloud Storage (fake-gcs locally)", "cache → cachetools",
                             "sdk.http · sdk.sql → httpx · SQLAlchemy Core"])
    # Row 6: plugins, data, observability
    s.panel(40, 1250, 520, 310, "plugins/* · separate packages · SDK only")
    s.chips(56, 1290, 488, ["github · App", "azure_devops · Entra or token", "jira · 3LO", "anaplan · OAuth", "database · 4 engines"])
    for y, t, c in [(1386, "Not built yet: hubspot · m365 · anaplan_cua · oracle_fusion", MUTED),
                    (1414, "Entry points · read-only scopes · OAuth per project", INK),
                    (1434, "Database: a read-only role, checked at connect and health", MUTED),
                    (1454, "an address guard · TLS verify", MUTED),
                    (1482, "Records carry source_system · source_ref · source_version", INK),
                    (1502, "Rows never reach a model; marked columns stay out of prompts", MUTED)]:
        s.text(56, y, t, 12.5 if c == INK else 12, c)
    s.panel(580, 1250, 820, 310, "Data")
    s.text(596, 1296, "Cloud SQL · Postgres + pgvector", 13, INK, 600)
    for i, (k, v) in enumerate([
            ("Requests", "cr: owner · follows → a signed parent's version · auto-route · Jira key · archived"),
            ("Ledger", "event (append-only; signatures are contract_signed events) · card_slot · agent_run (purpose · tries · timed)"),
            ("Questions", "question → department · assignee · answer · decision (stated, confirmed) · decision_event"),
            ("Exploration", "exploration: systems · impact · link (the Linker's areas) · baselines · risk_assessment"),
            ("Simulation", "simulation: frame · records · runs · cases · evaluation · picks · cells · baselines"),
            ("Contract", "contract (cr, version): fingerprint · behaviour · systems · signers · conformance · inherits"),
            ("People", "person · business_user · department · business_user_department (signs_off) · area_department"),
            ("Knowledge", "node · edge (code + model graph) · chunk (pgvector) · code_author · suggestion"),
            ("Setup", "org · project · connection (tokens, sync state) · db_file · notice_state · example")]):
        s.text(596, 1326 + i * 22, k, 12.5, INK, 600)
        s.text(700, 1326 + i * 22, v, 12, MUTED)
    s.text(596, 1536, "Cloud Storage (CMEK): text.db per org, repo, commit, indexer · worker: a cache only · BigQuery: iq_evals", 12.5, INK)
    s.panel(1420, 1250, 340, 310, "Observability")
    for i, (t, c) in enumerate([("JSON logs, registered events", INK), ("model.call_failed · agent.retry", MUTED),
                                ("agent_run rows", INK), ("alias · tokens · cost · each call's time", MUTED),
                                ("Evals: ADK eval sets per agent", INK), ("scored by code", MUTED),
                                ("→ BigQuery iq_evals · Looker", INK), ("correlation: cr_id · run_id · request_id", MUTED)]):
        s.text(1436, 1296 + i * 22 + (i // 2) * 10, t, 12.5 if c == INK else 12, c)
    # Flow
    s.arrow([(1128, 250), (1128, 290)]); s.step(1146, 270, 1)            # web -> api
    s.arrow([(1160, 386), (1200, 386)]); s.step(1180, 368, 2)            # api -> queue
    s.arrow([(1480, 460), (1480, 480), (24, 480), (24, 600), (56, 600)]); s.step(700, 480, 3)   # queue -> worker's loop
    s.text(900, 496, "jobs: a stage, a sync, a re-derive", 12, MUTED, anchor="middle")
    s.arrow([(316, 600), (336, 600)]); s.step(326, 626, 4)               # loop -> LOGIQ
    s.arrow([(616, 600), (636, 600)]); s.step(626, 626, 5)               # LOGIQ -> PROTOLAB
    s.arrow([(1384, 600), (1404, 600)]); s.step(1394, 626, 6)            # PROTOLAB -> PACTIQ
    s.arrow([(1058, 860), (1058, 920)])                                   # agent facades -> domain
    s.arrow([(360, 1050), (360, 1090)])                                   # domain -> facades
    s.arrow([(300, 1210), (300, 1250)]); s.step(318, 1230, 7)            # facades -> plugins
    s.arrow([(990, 1210), (990, 1250)]); s.arrow([(1590, 1210), (1590, 1250)])
    s.arrow([(600, 290), (600, 250)], dash=True)
    s.text(612, 274, "the web polls the CR while a stage runs", 12, MUTED)
    # Legend
    s.text(40, 1596, "① request → ② append event + enqueue → ③ the worker takes the job → ④ the loop runs LOGIQ → ⑤ PROTOLAB's two runs → ⑥ PACTIQ's contract → ⑦ plugins read the systems; results land in the ledger and the web polls it.", 12, MUTED)
    s.save(path)

out = sys.argv[1]
high_level(f"{out}/architecture-high-level.svg")
low_level(f"{out}/architecture-low-level.svg")
print("wrote diagrams")
