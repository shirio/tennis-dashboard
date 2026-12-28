# staging.tennismenace.app

- `staging.tennismenace.app/pr-<number>/` is one open pull request on top of the live site.
- `staging.tennismenace.app/all/` is every open pull request together on top of main. One that clashes with an older
  one is left out and named in the workflow run's summary.

Every page of the live site works in a preview, because only files that differ are stored
(`_staging/<name>/` in the site's R2 bucket) and `src/worker.js` serves the live file for the rest.

`.github/workflows/preview.yml` fills a preview on every push to a pull request, and refreshes `all/` after each live deploy. CSS, JS, FAQ text and
Sectionals dates need no build (about a minute); data and engine changes rebuild every page first. Closing the pull
request removes its preview. Anyone with the link can open a preview; search engines are told to stay out.

Staging has its own blue favicon (`icons/`), so its tabs stand apart from the live site's. A pull request that changes
the live favicon therefore doesn't show it on staging.

`.github/workflows/deploy-staging-worker.yml` deploys the Worker itself.
