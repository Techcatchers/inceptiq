# INCEPTIQ: Claude Code instructions

@AGENTS.md

- **Rules by area** are in `.claude/rules/` and load by path. PRD 12 (web), 13 (backend), 14 (agents) and 16 (logs) hold the detail.
- **Product facts:** `PRODUCT.md`. **Design system:** `DESIGN.md`. **Decisions:** `docs/adr/`.
- **The worked example is sales commission,** CR-1042 (PRD 07).

## How we work
1. **Cross-cutting change, or a new module, connector or schema:** the `architect` writes an ADR in `docs/adr/`.
2. **Big UI change:** the `designer` makes an HTML mock outside the repo. **Stop for the user's approval.**
3. **Build and test it in this session,** the tests with the code, until `make check` passes. A large, self-contained part can go to `ui-dev` or `backend-dev`, and a big test pass to `qa-tester`.
4. **Review:** `code-reviewer` reads the diff with fresh eyes. Fix every blocker.
5. **Hand over:** go through `docs/SELF_REVIEW.md` and send its summary.
6. **The user approves.** Only then commit on the branch, push it and open a pull request. **The user merges.**

Steps 1 and 2 are for the changes they name. Steps 4 to 6 are never skipped, except that a docs-only change needs no review.

## Gotchas
- **`main` is protected:** changes arrive only by pull request, with green CI (`gh pr checks`).
- **Deny-listed paths:** `.env` files, `~/.ssh`, Terraform state, and sealed answer keys (`evals/datasets/sealed/**`). Don't try to work around it.
- **`make eval` calls real models and costs money:** ask first.
- **Never run `terraform apply` or `destroy`** without the user's approval.
