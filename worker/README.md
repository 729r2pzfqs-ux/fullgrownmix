# Owner submissions

One Cloudflare Worker with a D1 database (dogs, weights) and a KV namespace (photos). The free plan holds 1 GB of photos.

1. `npx wrangler d1 create fullgrownmix`, and put the id into `wrangler.toml`
2. `npx wrangler kv namespace create PHOTOS`, and put the id into `wrangler.toml`
3. `npx wrangler d1 execute fullgrownmix --remote --file schema.sql`
4. Create a Turnstile widget for fullgrownmix.com
5. `npx wrangler secret put` for `ADMIN_PASSWORD`, `TURNSTILE_SECRET` and `SALT` (long random text)
6. `npx wrangler deploy`
7. Set `API_URL`, `EXPORT_URL` (the workers.dev address, which Bot Fight Mode does not cover) and `TURNSTILE_KEY` in `generate.py` and build the site. The form and its links appear.

Approve dogs at https://api.fullgrownmix.com/admin (any user name, password from step 5). Approved dogs reach the site at the next nightly build (`.github/workflows/dogs.yml`).

A new mix must be added both to `data/mixes.yaml` and to `MIXES` in `src/index.js`. The site build checks this.
