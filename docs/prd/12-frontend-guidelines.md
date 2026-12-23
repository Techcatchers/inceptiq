# 12 · Frontend guidelines (Next.js)

These rules apply at all times. CI and the git hooks enforce them (15), and the editor shows the same results (15 §3).

## 1. Stack

Exact versions are locked in `web/package-lock.json`. These were current on 7 Nov 2026.

| Area | Choice |
|---|---|
| Framework | **Next.js 16.4** (App Router), **React 19.3**, **Node 24 LTS** (`.nvmrc`) |
| Language | **TypeScript 6.0.x**, with `strict: true` and the extra flags in 15 §2. Not TypeScript 7 yet: typescript-eslint needs a version below 6.1. |
| Components | **HeroUI v3**, built on React Aria (accessible) and Tailwind v4. It's installed as a package and wrapped in **`web/ui/`** with INCEPTIQ's house style (§2). |
| Styling | **Tailwind CSS v4**, using the design-system tokens as CSS variables (§2). The same tokens set HeroUI's colours. |
| Data | **TanStack Query** for request and response data, an **SSE** hook for live CR events, and **zod** for validation at the boundary |
| Forms | HeroUI's `Form` and fields, plus react-hook-form and zod when a form needs them, wrapped in `ui/` |
| Hosting | **Static export** (`output: "export"`): `web/out/` on Cloud Storage behind Cloud CDN, with no Next.js server (§5, 06 §4) |
| Logs | `lib/log.ts`, which posts client errors to FastAPI's `/api/client-logs` (16) |
| Lint and format | **ESLint 10** with a flat config (`eslint-config-next`: core-web-vitals and typescript; `typescript-eslint` strict-type-checked; `eslint-config-prettier`), plus **Prettier 3.9**. `next lint` was removed in Next 16, so run `eslint .`. |
| Tests | **Vitest 5**, React Testing Library and MSW for unit and component tests; **Playwright 1.65** with `@axe-core/playwright` for end to end |
| Hygiene | **knip** for unused files, exports and dependencies. Libraries are added **when first imported**, so `package.json` stays honest. Versions checked 7–11 Nov: TanStack Query 5.107, react-hook-form 7.91 with @hookform/resolvers 7.0, date-fns 4.4, lucide-react 1.71 (1.72's tarball returned a 404 on 11 Nov), class-variance-authority 0.7, MSW 3.0, @axe-core/playwright 4.14. |

## 2. The design system and the design gate

**Tokens**
- Tokens live in `web/design-system/tokens.css`, as CSS variables: colour, type, spacing, radius, shadow, motion. It was transcribed from `DESIGN.md` v0.
- **One set of colours.** `tokens.css` sets HeroUI's base variables (`--accent`, `--surface`, `--danger`, `--field-radius`, …) from `DESIGN.md`. HeroUI derives its hover and soft shades from them, and Tailwind's theme maps our own names (`canvas`, `ink`, `hairline`, the risk colours) to the same values.
- **Don't put raw hex values, pixel spacing or ad-hoc fonts in components.**

**Look and feel**
- **Light theme only:** `<html data-theme="light">` and `color-scheme: light`. No dark styles, theme provider, `next-themes` or toggle, and nothing switches on `prefers-color-scheme`.
- One accent colour.
- Status colours are reserved for lifecycle states.
- The five risk colours always come with an icon and a label (11 §8).

**Units** follow one rule:
- `rem` for type and spacing;
- `%`, `fr`, `min()`, `max()` and `clamp()` for fluid sizes;
- `px` only for 1px hairlines.

**Type scale:**

| Tier | Size | Used for |
|---|---|---|
| Primary | 0.875rem | Body text |
| Secondary | 0.75rem | Meta lines, chips |
| Tertiary | 0.6875rem | Tiny tags only |

The heading scale is defined in the tokens.

**Components: `web/ui/` is the one home for shared components**
- **Every shared component lives in `web/ui/`,** and nothing else does. That covers:
  - primitives;
  - composed pieces used by more than one feature (risk badge, CR card, status chip);
  - skeletons, icons, form controls and charts.
- **It goes in `ui/` in the same change that introduces it.** A feature component that a second feature needs moves to `ui/` in that change.
- **No local copies.** Don't create page-local or feature-local modals, badges, cards, chips or skeletons. `features/<f>/components/` holds only what that feature alone uses.
- **`ui/` is the design system's facade** (§7). UI libraries are imported only inside it: HeroUI (`@heroui/react`, `@heroui/styles`), React Aria, `@internationalized/date`, `lucide-react`, `react-hook-form` and `recharts`. Features and routes import our components (`@/ui/risk-badge`), never the library.
- **Imports:** from the leaf file; there's no `index.ts` barrel.
- **A `ui/` component is HeroUI's, plus INCEPTIQ's house style** (from `DESIGN.md`'s `components:`):
  - **As is:** a one-line re-export, e.g. `export { Tabs } from "@heroui/react"`.
  - **House-styled:** HeroUI renders its own classes, and our Tailwind utilities override them. `ui/button.tsx` (button-primary and button-secondary), `ui/card.tsx` (card) and `ui/chip.tsx` (status-chip) are the first three.
  - Brand it in `ui/`, never at call sites. Use HeroUI's flat part names (`CardHeader`, not `Card.Header`), so Server Components can use them.
- **Wrappers stay thin.** HeroUI's code is in `node_modules` and isn't linted; ours must pass every cap (§4).
- **`ui/providers.tsx`** wires HeroUI links into the Next.js router. It wraps `<AuthGate>` in `app/layout.tsx`. There's no theme provider.
- **Allowed exceptions in `ui/`:**
  - compound components (`Card`, `CardHeader`, …) export their parts from one file (`react/no-multi-comp` is off there);
  - knip treats `ui/` as public API, so unused parts aren't flagged.
- **Skeletons**:
  - **Skeletons, not spinners,** wherever the shape is known: `loading.tsx`, `<Suspense>` fallbacks and query pending states. Spinners are only for isolated actions (a button, an upload).
  - **`X.skeleton.tsx` sits next to `X.tsx`** and exports `XSkeleton`. Inline page JSX gets `page.skeleton.tsx`, which `loading.tsx` renders.
  - **Every skeleton is built from `ui/skeleton.tsx`** (HeroUI's `Skeleton`). There's no skeleton hub (`ui/skeletons/*`).
  - **Names are scoped:** `ThreadSkeleton`, not `ListSkeleton`. Copying between pages is fine, and per-page differences are constants at the top of the file.
  - **Same wrappers and layout classes as the real component,** with row heights and column counts taken from it, so nothing shifts when the data arrives.
  - **Accessibility and motion:**
    - `aria-hidden="true"` on the outer wrapper;
    - `aria-busy="true"` on the real container while it loads;
    - no shimmer under `prefers-reduced-motion` (`globals.css` stops HeroUI's).
  - **Pure markup:** no hooks, no data.

**Branding is data.** The org logo and project colours come from settings, never from code.

**The design gate** applies to any **big UI change**:
- a new screen;
- a new interaction pattern;
- a layout change affecting more than one page;
- a new `ui/` component;
- a design-token change.

Every big UI change:
1. **Starts as a mock:** a clickable HTML page built with the tokens, attached to the issue or pull request and never committed.
2. **Is approved by a maintainer.**
3. **Is then coded** to match.


**Precedence:** this document and the tokens win. Impeccable may not introduce new fonts, palettes or motion libraries. Commands that push boldness (`bolder`, `overdrive`, `delight`, `animate`) need the project lead's approval for app screens.

Small changes don't need the gate: copy, bug fixes, and spacing inside existing patterns.

**Assets**
- AI-generated or copyright-free assets only: Lucide icons (ISC), the Geist font (OFL), Unsplash images (Unsplash licence).
- Every asset is listed in **`web/ATTRIBUTIONS.md`** with its name, source URL, licence, author and the date added. Don't commit an asset that isn't listed there.

## 3. Structure

```
web/
  app/                      # routes only: page.tsx, layout.tsx, loading.tsx, error.tsx, not-found.tsx
    (app)/requests/page.tsx   # one CR: /requests/?cr=CR-1042 (a static export can't have runtime segments)
  features/<feature>/       # cr-thread, questions, impact, simulate, risk, contract, approvals, integrations, store, knowledge
    components/  api.ts  hooks.ts  helpers.ts  *.test.tsx   # components/ = this feature only
  ui/                       # THE shared components: HeroUI plus INCEPTIQ's house style, the design system's facade (§2)
  lib/                      # facades: api/ (fetch + generated OpenAPI types), auth/, log.ts, sse.ts, query.ts, dates.ts, env.ts
  design-system/            # tokens.css (DESIGN.md values, which also set HeroUI's colours), README.md (examples of every token and component)
  e2e/                      # Playwright specs, one per demo act
  ATTRIBUTIONS.md
```

**Page components** handle composition and data wiring only. Pure logic goes in `helpers.ts`, with unit tests.

## 4. Size and complexity caps

These are ESLint **errors**, apart from those marked as warnings.

| Rule | Limit |
|---|---|
| `max-lines` per file, excluding blank lines and comments | **400** |
| `max-lines-per-function` | 80 (warning) |
| `complexity` | 12 (warning) |
| `max-depth` | 4 |
| `max-params` | 3. Pass an options object. |
| `react/no-multi-comp` | One exported component per file (compound components in `ui/` excepted) |

**No exemptions for imported code.** The caps apply to every file in `web/`, including:
- code copied from another repo;
- copy-paste component kits.

Only the generated `lib/api/schema.d.ts` is excluded. Split, extract or fix before committing; the hook and CI block it otherwise.

**That's why HeroUI is a package.** Its code stays in `node_modules`, so only our thin `ui/` wrappers face the caps. A copy-paste kit puts every line in `web/`: on 11 Nov 2026, Untitled UI React failed 32 of 104 files.

**Going over a cap** in our own code needs an `eslint-disable` comment at the top of the file that gives the reason, plus the reviewer's OK. It's only acceptable when further splitting would fragment one coherent JSX tree.

## 5. Next.js best practices (App Router, v16, static export)

**The site is a static export.**
- `next build` writes `web/out/`. It's served from Cloud Storage behind Cloud CDN, and the same load balancer routes `/api/*` to FastAPI (06 §4).
- **There is no Next.js server** in any environment except `next dev`.
- **Not available:** route handlers, middleware, Server Actions, `'use cache'`, request-time `cookies()`/`headers()`, `next/image` optimisation (`images.unoptimized`), and dynamic segments without `generateStaticParams`.

**Rendering**
- **Server Components render once, at build time,** for the static shell. Anything user- or project-scoped is a client component that loads from the API.
- **Runtime IDs go in the query string** (`/requests/?cr=CR-1042`), read with `useSearchParams` inside `<Suspense>`.
- **Every route segment** gets `loading.tsx` (a skeleton), `error.tsx` (a boundary using the shared `ErrorAlert`) and, where it's needed, `not-found.tsx` (exported as `404.html`).

**Avoid waterfalls.** These are Vercel's highest-priority rules:
- start independent queries together;
- hoist queries as high up as you can, and prefetch on intent;
- stream with `<Suspense>` boundaries;
- never fetch in a chain of child components.

**Bundle size**
- Import from leaf modules, not barrel files.
- Use `next/dynamic` for heavy client-only widgets (the graph view, charts).
- Run `next build` and check first-load JS per route. A regression of more than 10% needs a reason in the PR.

**Data**
- All data loads in the browser through TanStack Query and the typed API client. Live data uses `lib/sse.ts`.
- **FastAPI is the single backend.** Mutations, client logs and auth all go to it.

**Caching**
- **The CDN caches only the static files.** HTML is published with `Cache-Control: no-cache` (`make publish-web`), and `_next/static/*` is content-hashed.
- API responses are never cached at the CDN. TanStack Query handles client-side freshness.
- Check the exact APIs against the docs bundled in `node_modules/next/dist/docs/`.

**Live data**
- **SSE, not polling,** for live pages.
- `lib/sse.ts` reconnects with backoff and resumes from the last event ID.

**Environment**
- Only `NEXT_PUBLIC_*` values exist, and they're inlined at build time. Validate them with zod in `lib/env.ts`.
- No secrets on the client, ever.

**Same origin.** The browser calls `/api/*` on the site's own domain, so vendor-auth cookies flow (06 §5).
- In GCP, the load balancer routes it.
- Locally, `next dev` proxies it (`next.config.ts`, dev only).

**Assets.** Use `next/font` (self-hosted Geist), plain `<img>` or `next/image` with `unoptimized`, and the Metadata API.

**Security**
- `react/no-danger` is an error.
- Agent output rendered as Markdown is sanitised (`rehype-sanitize`).
- Security headers are set on the CDN backend bucket (Terraform), because `next.config.ts` headers don't apply to an export. A CSP, with the export's inline-script hashes, is a follow-up.

**Agent guidance**
- In 16.3+, `next dev` writes a managed block into `AGENTS.md`. Commit it, and keep our rules **outside** its markers.
- Coding agents use Next's bundled docs plus the skills in 15 §5.

## 6. React rules

- `react-hooks` rules are errors.
- Don't copy derived values into state. Don't use effects to sync state that can be computed.
- Only memoise (`memo`, `useMemo`, `useCallback`) when a measured re-render problem calls for it. Rely on the React Compiler where it's enabled.
- Use stable keys, never the array index for dynamic lists.
- Don't pass props down more than 2 levels. Use a feature-scoped context instead.
- Accessibility:
  - target **WCAG 2.2 AA**;
  - every control is reachable by keyboard and has a visible focus ring;
  - the streaming chat uses `aria-live="polite"`;
  - `prefers-reduced-motion` is respected;
  - contrast comes from the tokens.

## 7. Facades and imports (zero direct dependencies)

**Allowed everywhere:** React, Next.js and zod (contracts). Every other library is imported only by its facade. ESLint's `no-restricted-imports` enforces this.

| Library | May only be imported in |
|---|---|
| `@tanstack/react-query` | `lib/query.ts`, `lib/api/**` |
| `@heroui/react`, `@heroui/styles`, `react-aria-components`, `react-aria`, `@internationalized/date`, `tailwind-variants`, `lucide-react`, `react-hook-form`, `recharts` | `ui/**` |
| `date-fns` | `lib/dates.ts` |
| `@casl/*` | `lib/auth/**` |

**The API client**
- Types are generated from FastAPI's OpenAPI with `openapi-typescript` into `lib/api/schema.d.ts`.
- CI regenerates them and fails on any diff.
- Feature `api.ts` modules call the typed facade and never `fetch` directly.
- Failed responses become messages through the shared `errorDetail()`.

## 8. Auth and RBAC

The frontend is in `web/lib/auth/` and `web/features/auth/` (27 tests), and the backend in `core/api/auth/` (44 tests; 06 §5).
- **One contract for both modes** (built-in and custom vendor auth): one call to `/api/auth/status`, validated with zod, mapped by `deriveSession()` to open, signed in, login, forbidden, redirect or error.
- **`<AuthGate>`** (`features/auth/components/`) wraps the app once, in `app/layout.tsx`. It shows the login form, the 403 or a status line, and provides the identity and the ability.
- **`useIdentity()`** gives the signed-in user, role and stakeholder roles from React state. There are no `localStorage` copies.
- **Access is three roles, nothing more for now**. `lib/auth/ability.ts` mirrors the backend gate:
  - **admin**, and auth-disabled dev: everything;
  - **editor**: reads everything and edits everything except the admin-only areas (settings, integrations, projects); deletes only what they created (`subject("ChangeRequest", cr)` with `createdBy`);
  - **viewer**: read only.

  Stakeholder roles drive routing (03), not access. Add roles when they're needed.
- **`<Can>`** for gating.
- **`logout()`** (`lib/auth/logout.ts`) is the single sign-out entry point:
  - **built-in:** it calls `POST /api/auth/logout`, which expires the httpOnly cookie;
  - **custom:** it goes to the vendor's `logoutUrl`, which revokes the vendor session.
- **`apiFetch`** (`lib/api/fetch.ts`) sends the bearer token, keeps the sliding re-mint and re-checks on a 401. `errorDetail()` turns failures into messages.
- **The cookie:** the backend sets `iq_auth_token` httpOnly at login. It carries plain requests and SSE, so no token ever goes in a URL. Page scripts never write it.
- **The backend is the real boundary.** The UI only hides controls.

## 9. Testing

| Layer | Tool | Rules |
|---|---|---|
| Unit and component | Vitest, React Testing Library, MSW | <ul><li>Tests sit next to the code (`*.test.ts(x)`).</li><li>Query by role or label. Use `data-testid` only when there's no accessible handle.</li><li>MSW mocks the API from the generated types.</li></ul> |
| Coverage gates | Vitest v8 coverage | `lib/**` and `features/**/helpers.ts` ≥ 90%; `features/**` ≥ 70% |
| End to end | Playwright and axe | <ul><li>One spec per demo act (`e2e/act-1-understand.spec.ts` …), run against the docker-compose stack with the synthetic seed.</li><li>**Zero axe violations.**</li><li>`trace: 'on-first-retry'`.</li></ul> |
| Visual | Playwright `toHaveScreenshot` | Design-system primitives and the Home screen only, in the light theme at a fixed viewport |
| Flakiness | | <ul><li>No fixed sleeps: use web-first assertions.</li><li>A test that's flaky twice is quarantined with a ticket, never retried forever.</li></ul> |

## 10. Logging and debugging

- **Logging:** `lib/log.ts` only. `no-console` is an error. Client errors go to FastAPI's `/api/client-logs` and are logged as `ui.client_error`, with `request_id` (16 §6).
- **Web vitals** go out through `useReportWebVitals` as `ui.web_vital`.
- **Debugging tools:** the Next.js dev overlay, React DevTools, the `X-Request-ID` header in the network tab, the Playwright trace viewer and `vitest --ui`. For the full playbook, see 16 §7.

## 11. PR checklist

- [ ] `npm run check` passes: lint, typecheck, tests and knip.
- [ ] Every commit is a Conventional Commit that says why (15 §10).
- [ ] No file over 400 lines, and no new warnings.
- [ ] Any big UI change has an **approved design artifact**, linked in the PR.
- [ ] Uses tokens and `web/ui/` components, with no one-off styles. Any new shared component was added to `web/ui/`.
- [ ] Every new asset is listed in `ATTRIBUTIONS.md`.
- [ ] A skeleton, an error boundary and an empty state exist for every new view.
- [ ] Zero axe violations, and keyboard paths checked.
- [ ] No new dependency without a rationale (the need, the alternatives, and why they were rejected). Libraries go behind a facade.
- [ ] Every UI change passes the **UI quality gates** (§13), with the evidence in the PR.

## 12. The HeroUI set for the demo screens

Each one goes in `ui/` as a re-export, or house-styled where `DESIGN.md` specifies it. Checked against HeroUI 3.2.7's component list on 11 Nov 2026.

| Screen (11) | HeroUI components |
|---|---|
| Global layout | `Dropdown` and `Menu` (avatar menu, phone nav), `Avatar` (with `ui/initials.ts`), `Badge` (unread), `Separator`. No project switcher: the project is chosen on Home. |
| Home | `TextArea` (the composer), `Button`, `Chip` (context chips), `Tooltip`, `Popover` with React Aria's `Autocomplete` (`ui/picker`'s `choose` mode: the headline's project picker) |
| CR thread and panel | `Card`, `Chip` (status chips), `ToggleButtonGroup` and `RadioGroup` (question options), `Tabs` (the panel), `Table` (scenarios), `Slider` and `NumberField` (adjust), `ScrollShadow`, `Drawer` (the panel on narrow screens), `Skeleton` |
| Integrations | `Card`, `Chip`, `Modal` (connect flow), `Form`, `TextField`, `Select`, `Switch`, `Alert` |
| Contract | `Table` (conformance matrix), `Disclosure` (evidence, drafts), `Tabs` (history), `Tooltip` |
| Approvals and alerts | `Table`, `Select` (filters), `AlertDialog` (reject or approve with conditions), `TextArea`, `Popover` (the bell), `Toast` (action toasts; add HeroUI's `ToastProvider` to `ui/providers.tsx` when first used) |

**Not used:** charts. The payout chart is four token-styled bars, and the table carries the numbers.

**House-built `ui/` components, without HeroUI** (decided 12 Nov, building the GitHub-connect screens):
- `table.tsx` is a native `<table>`. HeroUI's `Table` is React Aria's grid: one tab stop with arrow-key cell navigation, which suits sortable or selectable grids, not static tables whose cells hold selects and links that Tab must reach. Use HeroUI's `Table` for the grids on the Contract and Approvals screens.
- `select.tsx` is a native `<select>`. Inside table rows and on phones the OS picker is the better control, and the approved mock uses native selects.
- `status-label.tsx` (inline icon plus label; `Chip` is a pill), `vertical-stepper.tsx` (HeroUI has no stepper) and `health-check-list.tsx` (a static list; `ListBox` is interactive).
- `status-strip.tsx`, `store-tile.tsx` and `error-alert.tsx` compose other `ui/` parts (`Card`, `Banner`, `Button`).

## 13. UI quality gates

Every UI change passes all of these before review, the small ones too. The design gate (§2) decides whether a change needs an artifact; these gates apply either way, to the artifact and to the build. Report each as ✓, n/a or ✗ in `docs/SELF_REVIEW.md` §6.

| Gate | Passes when |
|---|---|
| **Looked at** | Screenshots of every changed state at **1440, 880 (55rem) and 390** px wide, and someone looked at each one: no overlap, overflow, clipping, stray wrap or sideways scroll at 390 (only a box built to scroll may: the tab bar, a diff, the flow canvas). |
| **Edges measured** | Any repeated list or table has an e2e that measures its shared edges at each width: every row's cells start at the same x, and an optional value missing (no risk, no badge) moves nothing. `web/e2e/request-rows.spec.ts` is the pattern. |
| **No shift** | Switching tabs and states (loading, empty, error, running, done) moves nothing outside the changed content: the header, tab bar and cells hold their x and width. |
| **House rules** | The change meets all twelve of `DESIGN.md`'s **Core layout principles**, and its **Do's and Don'ts**. A principle that had to bend is named in the pull request, with the reason. |
| **Impeccable** | `/impeccable critique` and `/impeccable audit` ran on the changed screens, and every finding is fixed or ignored with a reason; the hook's findings too. |
| **axe at 0** | Zero axe violations (WCAG 2.2 A and AA) on every changed state, through `noAxeViolations` (`web/e2e/fixtures/shots.ts`); keyboard paths and focus checked. |
| **No new chips** | Each new chip, pill, badge or tag has a reason in the PR: what exception it marks, and why a group, an order or the meta line can't say it. A mark that would show on most rows doesn't ship. |
