# Instructions for AI coding agents

Middagskos recommends weekly meal-box dinners in Norway. Plain HTML/CSS/JS site in `web/` (Azure Static Web Apps),
Python Azure Functions API in `api/`, shared standard-library core in `middagskos/`, Bicep in `infra/`.
Code comments, docs and UI text are Norwegian (bokmål): keep it that way. More: `README.md`, `docs/AZURE.md`.

## Push and deploy after every change

Pushing to `main` **is** the deployment: `.github/workflows/pipeline.yml` ("CI/CD") runs CI, then deploys the
API, then the web site. Never leave finished work uncommitted or unpushed. After every completed change
(a fix, a feature, a tested unit of work):

1. **Check.** Run what covers the change, and never push red code:
   - `python -m pytest -q tests --ignore=tests/browser` and `python -m pytest -q api/tests`
   - `python -m pytest -q tests/browser` if `web/` or the UI flow changed (`pip install -r requirements-browser.txt`
     first; about 2 minutes)
   - `node --check` on each of `web/app.js`, `web/eksempler.js` and `web/tema.js`
2. **Push.** Stage only what you meant to change (read `git status`), commit with a clear message, then
   `git push origin main`.
3. **Watch the run.** `gh run list --workflow pipeline.yml --branch main --limit 1`, then
   `gh run watch <run-id> --exit-status` (about 5 minutes). If it fails, read `gh run view <run-id> --log-failed`.
   A transient failure (network, an Azure status glitch) is fixed with `gh run rerun <run-id> --failed`; a real
   one is fixed forward (or `git revert <sha>`) and pushed again. Do not stop at a red run.
4. **Verify live.** `https://middagskos.no/` serves your commit (the `?v=` on its script and style tags is the
   commit SHA) and `https://middagskos-prod-api-uhu77n.azurewebsites.net/api/helse` returns `"status":"ok"`.
   Exercise the changed behaviour as well when you can. The address becomes `https://velg.middagskos.no/` when
   the move in `docs/DOMENE.md` section 5 is done.
5. **Report** the commit SHA, the run URL and what you checked live.

The work is not done until the run is green and production shows it.

## Rules

- Documentation-only changes (`**.md`, `docs/**`, `LICENSE`) do not start the pipeline, because there is nothing to
  deploy. Push them anyway; do not wait for a run.
- The API deploys before the web site. Keep API changes backwards compatible with the web version that is live
  (the web site can be a couple of minutes behind).
- `infra/**` is not deployed by the pipeline. Run **Infrastruktur** with `gh workflow run infra.yml -f modus=what-if`
  first, and `-f modus=create` only with the user's explicit approval. **Oppdater menyer nå** (`oppdater.yml`) is
  manual too.
- Redeploy `main` without a new commit: `gh workflow run pipeline.yml --ref main`.
- Deploy only through the pipeline (OIDC, no stored passwords). No hand-run `az` or `func` deployments, and do not
  change the secrets or variables of the `produksjon` environment.
- Keep `secrets: inherit` on the deploy jobs in `pipeline.yml`. The secrets live in the `produksjon` environment, and
  a called workflow sees them as empty (login fails with "Not all values are present") unless the caller passes them.
- Never force-push `main`, and never commit secrets (`.env`, `local.settings.json`, keys, tokens).
- If you cannot push to `main` (for example a cloud agent working on a branch), open a pull request with
  `gh pr create`. CI runs on it, and merging it to `main` deploys.
