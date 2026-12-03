# Site analytics

Our own visitor counts for tennismenace.app, replacing third-party analytics.

- `assets/site.js` sends one small beacon per page view (and one per site search) to
  `tennismenace.app/_/e`. It runs only on the public domain, keeps a random visitor id in the
  browser (no name, email, IP or cookie), and skips bots. `tennismenace.app/?notrack=1` turns it
  off for that browser; `?notrack=0` turns it back on.
- `src/worker.js` is a Cloudflare Worker that stores views in a D1 database and serves the
  private dashboard at **stats.tennismenace.app** (asks for the dashboard key once per browser).
- Days are Pacific time. Weekly and monthly users are trailing 7 and 30 days, each visitor
  counted once.

## One-time setup (Cloudflare tennis account + GitHub)

1. Cloudflare: My Profile → API Tokens → Create Token → "Edit Cloudflare Workers" template.
   Add the permission **Account · D1 · Edit**. Account resources: the tennis account. Zone
   resources: tennismenace.app. Create, copy the token.
2. GitHub repo → Settings → Secrets and variables → Actions → New repository secret:
   - `CLOUDFLARE_API_TOKEN` = the token
   - `ANALYTICS_KEY` = any password you choose for the dashboard
3. Actions → "Deploy site analytics Worker" → Run workflow (later merges deploy by themselves).

## Local

    npm install
    npx wrangler d1 migrations apply tennis-analytics --local
    printf 'DASH_KEY=testkey\nALLOW_ANY_ORIGIN=1\n' > .dev.vars
    npm run dev        # http://localhost:8787, key "testkey"
    npm test
