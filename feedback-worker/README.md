# Idiograph feedback collector

The bug in Idiograph's top bar sends a tester's note to this: a Cloudflare Worker on the free tier
that writes each note as one row of a Cloudflare D1 table, an SQLite database, for you to read from
time to time. The app's own server posts to it, never the browser, so the Worker allows no CORS.

A row holds the note, the reply address the tester chose to give, the app's version, the system in
plain words, the screen the note came from as one word of a fixed list, `home`, `project`,
`statements`, `pets`, `gets`, `sift`, `searches` or `trace`, and empty for anything else, the
browser's user agent, the time the Worker received it, and a hash of the sender's IP with a salt, so no raw IP is kept. The
hash also counts the notes from one sender, at most 30 an hour. No cookies, no analytics. The collector stores at most 200
notes per UTC day across all senders. It returns 429 when either allowance fills. Both checks and
the insert run in a single database statement, and successful responses still include the note ID.

## Setting it up, once

Every command runs from this folder, `feedback-worker/`.

1. A Cloudflare account, the free plan. Sign up at dash.cloudflare.com.
2. Wrangler, Cloudflare's command line: `npm i -g wrangler`, or put `npx` before every `wrangler`
   below and nothing needs installing.
3. `wrangler login`, which opens the browser once to let wrangler act for the account.
4. `wrangler d1 create idiograph-feedback`. It prints a block with a `database_id`. Put that id in
   `wrangler.toml` in place of `PUT-THE-ID-FROM-WRANGLER-D1-CREATE-HERE`. The id is not a secret.
5. `wrangler d1 execute idiograph-feedback --remote --file schema.sql`, which makes the `notes`
   table.
6. Two secrets, each any long random string. `openssl rand -hex 32` makes one.
   - `wrangler secret put ADMIN_TOKEN` and paste one at the prompt. It is what reads the notes over
     the web, so keep it in your password manager.
   - `openssl rand -hex 32 | wrangler secret put IP_SALT`. Nobody needs to know this one.

   Wrangler keeps both in Cloudflare. Neither goes in any file here.
7. **Before your first deploy, delete the `routes` lines in `wrangler.toml`,** or change them to a
   zone of your own: they name `idiograph.app`, and the deploy fails on any other account.
   Then `wrangler deploy`. It prints the Worker's address, in the form
   `https://idiograph-feedback.<your-subdomain>.workers.dev`.
8. The app's collector address is that address with `/v1/feedback` after it, or the route's on a
   site of your own. Put it in `FEEDBACK_URL` in `family/server.py` so every copy of the app carries
   it, or in `config.json` as `"feedback_url"` for one machine only. Restart the app's server, and
   the bug appears in every bar.

## Trying it

One note by hand, which lands as a row like any other:

```
curl -s -X POST https://idiograph-feedback.<your-subdomain>.workers.dev/v1/feedback \
  -H "content-type: application/json" \
  -d '{"text": "A test note from curl", "screen": "statements", "version": "0.9.0"}'
```

It answers `{"ok":true,"id":1}`. A body that is not JSON, or has no `text`, or runs over 8 KB, is
refused with a short JSON error, and so is any method but POST and GET.

## The two addresses

The app posts to `https://idiograph.app/v1/feedback` (`FEEDBACK_URL` in `family/server.py`).
Released versions post to the first address,
`https://idiograph-feedback.adam-e56.workers.dev/v1/feedback`, which stays on. Both reach the same
Worker and the same table, so they share one allowance of each kind.

The site's own Worker, `idiograph-holding`, holds `idiograph.app` as a custom domain.
`wrangler.toml` adds a [route](https://developers.cloudflare.com/workers/configuration/routing/routes/)
for the one path `idiograph.app/v1/feedback`, with no wildcard, and a route runs
[before the custom domain's Worker](https://developers.cloudflare.com/workers/configuration/routing/custom-domains/),
as the updates Worker's `/api/updates/*` does. Everything else on the host, the same path on `www`
and the same path with a query string included, is the site's as before. The site has no file
under `/v1/`. `/v1/notes` is not routed, so the notes are never read through `idiograph.app`:
`notes.sh` and the `workers.dev` address below read them.

Where the new address does not answer as the Worker (a 404, a 405 or a page), the app sends the
note once to the first address instead (only when `FEEDBACK_URL` is the one above, so a copy built
with its own address never does), so a build made before the deploy still works. A refusal
such as 429, and a send with no answer, are not tried again. The app says a note was sent only on
the Worker's own `{"ok": true}`.

## Deploying the route and the daily limit

Every command runs from this folder, in this order: the zone's setting, the schema, then the Worker.

First, in the Cloudflare dashboard under `idiograph.app`, Rules, Settings, Managed Transforms, check
that "Remove visitor IP headers" is off. With it on, the Worker gets no `CF-Connecting-IP` on the
new address, so every sender there would share one hash, and one allowance of 30 an hour.

1. The live database needs one step, the index the daily limit reads:

   ```
   wrangler d1 execute idiograph-feedback --remote --file schema.sql
   ```

   Every statement in it says `IF NOT EXISTS`, so it adds `notes_by_date` where it is missing and
   leaves the table, its rows and `notes_by_sender` as they are. It can be run again. No column
   changes, and the secrets and the database binding stay. Wrangler asks before it runs and warns
   that the database answers no queries meanwhile: a note sent in that moment gets a 500 and stays
   in the sender's box.
2. `wrangler deploy`. It publishes the Worker, keeps `workers.dev` on and adds the route.
3. Optional: a zone rate limiting rule for `POST` to `idiograph.app/v1/feedback`. It covers the new
   address alone; the Worker's two limits cover both.

### Checking it, with nothing stored

```
curl -si https://idiograph.app/v1/feedback
curl -si -X POST https://idiograph.app/v1/feedback -H "content-type: application/json" -A Idiograph/check -d '{}'
curl -si https://idiograph-feedback.adam-e56.workers.dev/v1/feedback
curl -so /dev/null -w '%{http_code}\n' https://idiograph.app/v1/notes
curl -so /dev/null -w '%{http_code}\n' https://idiograph.app/
```

In order: 405 with `Send a note with POST.`, 400 with `The body needs a text string.`, the first
405 again, 404 (the site's) and 200. A 404 with no JSON on the first two means the route is not in
place. A 403 or a challenge page on them means the zone's security rules are stopping the app, and
those need changing before a release, since the app does not try the first address on a 403.

Those requests never reach the database. This reads it, stores nothing, and should list
`notes_by_sender` and `notes_by_date`:

```
wrangler d1 execute idiograph-feedback --remote --command "SELECT name FROM sqlite_master WHERE type='index'"
```

### Rolling back

- The route: delete `idiograph.app/v1/feedback` in the Cloudflare dashboard, under the Worker
  `idiograph-feedback`, Settings, Domains & Routes, and take the `routes` lines out of
  `wrangler.toml` so the next deploy does not put it back. The new app then gets the site's 404 and
  uses the first address.
- The Worker's code: `wrangler rollback`, which leaves the route and the database as they are.
- The index can stay. Nothing needs it gone.

Do not switch `workers.dev` off while released versions post to it.

## Reading the notes

`./notes.sh` prints the newest 200 as a table in the terminal, `./notes.sh --since 7` only the last
seven days, and `./notes.sh --md notes.md` writes them as a Markdown table to keep. It goes through
`wrangler login`, so it needs no token.

Over the web the notes need the admin token in a header, never in the address. Read the token into
the shell without it reaching the history, then ask:

```
read -rs IDIOGRAPH_NOTES_TOKEN
curl -s -H "Authorization: Bearer $IDIOGRAPH_NOTES_TOKEN" \
  https://idiograph-feedback.<your-subdomain>.workers.dev/v1/notes
curl -s -H "Authorization: Bearer $IDIOGRAPH_NOTES_TOKEN" \
  "https://idiograph-feedback.<your-subdomain>.workers.dev/v1/notes?format=html" > notes.html
open notes.html
```

The first gives JSON, the second a plain table in the app's faces. Without the header, or with a
wrong token, both answer 401.

## Files

| File | What it does |
|---|---|
| `worker.js` | The Worker: `POST /v1/feedback` stores a note, `GET /v1/notes` lists them for the token. |
| `wrangler.toml` | Names the Worker `idiograph-feedback` and binds the D1 database as `DB`. |
| `schema.sql` | The `notes` table and indexes for the hourly and daily quotas. |
| `notes.sh` | The newest notes in the terminal, or as a Markdown file, through wrangler. |

Idiograph's suite checks `worker.js` with node and a stand-in for D1, and never reaches Cloudflare.
