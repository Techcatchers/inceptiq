---
paths:
  - "web/**"
---
# Frontend rules (always on in web/)

- **Big UI changes** need an **approved design** first (`docs/prd/12-frontend-guidelines.md` §2).
- **Shared components live in `web/ui/` and nowhere else** (PRD 12 §2). Reuse one before building. A component that a second feature needs moves there. UI libraries (HeroUI, React Aria, lucide, react-hook-form, recharts) are imported only inside `ui/`. Every component there is HeroUI's, plus INCEPTIQ's house style.
- **Light theme only** (`data-theme="light"`). No dark styles, theme provider or toggle unless a maintainer agrees.
- **Styling:** `DESIGN.md` tokens only, `rem` units, light theme, Geist.
- **Libraries:** wrapped libraries are imported only from their facade paths (`eslint.config.mjs` `FACADES`).
- **Files:** at most 400 lines and one exported component per file. **That includes ported and copy-pasted code.** Split it before committing; never add a blanket disable.
- **States:** every view has a skeleton, an error state and an empty state. The skeleton is `X.skeleton.tsx` next to `X.tsx`: built from `ui/skeleton`, `aria-hidden`, the same footprint, and no skeleton hub (PRD 12 §2). Accessibility is WCAG 2.2 AA with zero axe violations.
- **Static export:** no route handlers, middleware, Server Actions or request-time APIs. `npm run build` must produce `web/out/`.
- **Logging:** `lib/log.ts` only, never `console`.
