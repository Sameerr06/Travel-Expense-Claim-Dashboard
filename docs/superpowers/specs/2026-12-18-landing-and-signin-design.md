# Landing page and shared sign-in page: design

Date: 2026-12-18. Status: approved and built on 2026-12-18.

## Intent and why

Someone opening the site signed out, such as the mentor or a reviewer during the demo, should first see what the app is and who it is for, then sign in.

The two sign-in pages become one page, and the role comes from the address: `/employee` or `/reviewer`.

## Goals

- **A landing page for signed-out visitors** at the site root. It replaces today's small "Welcome, choose how to sign in" panel. Signed-in users still go straight to their claims list at the same address.
- **One sign-in page, `signin.html`,** served at `/employee` and `/reviewer`.
  - The address sets the heading, the short description and the page title.
  - It also sets which role `/api/me` must confirm, exactly as today.
  - Only `/employee` offers "Create an employee account".

## Non-goals

- No live policy numbers or categories on the landing page: the mentor's rule is that data comes from the API, and `/api/policies` needs sign-in.
- No backend changes.
- No change to how sign-in, the role check or sign-out work.

## Anti-goals

- A generic template look: no stock images, animated effects, invented statistics or rows of identical feature cards.
- Breaking a direct link or a refresh on any page.

## Constraints

- Plain HTML, CSS and JavaScript. The page uses the current committed look, not the stashed redesign.
- Keyboard and screen-reader behaviour must stay at today's level: a skip link, labelled controls, focus on errors.
- The Day 16 and 17 browser tests must keep passing.
- Deployment is on Monday 2026-12-21.

## Approaches

These are the three address styles we compared.

- **A. Clean addresses `/employee` and `/reviewer`, chosen by you.** Each server shows `signin.html` for those two addresses. The trade-off is that the rule lives in three places: Vercel, the local dev server and the test server.
- **B. `signin.html?role=employee`.** It needs no server setup, but the address is longer and less natural to type.
- **C. Folders `/employee/` and `/reviewer/`.** Each folder needs its own copy of the page or a stub that jumps elsewhere, which works against "one common page". Dropped.

## How it gets built (chosen approach A)

**`signin.html`** replaces `employee-login.html` and `reviewer-login.html`, which are deleted.
- It refers to its CSS and JS with absolute paths (`/src/...`), so `/employee/` with a trailing slash also works.
- `src/pages/auth/login.js` reads the role from the last part of the address.
- Any address that isn't `employee` or `reviewer`, including `/signin.html` opened directly, goes to the landing page.
- The "Finance reviewer? Sign in here" link goes to the other address.

**Serving `/employee` and `/reviewer` (with or without a trailing slash):**
- **Vercel:** `rewrites` in `frontend/vercel.json`. The address bar keeps `/employee`.
- **Local:** a small Python script, `frontend/dev_server.py`, using only the standard library. It serves the folder like `python -m http.server` and adds the two addresses. `start-dev.ps1` and the README use it. `build.mjs` copies only `.html`, `src/` and `public/`, so the script never reaches production.
- **Tests:** two routes added to the test server in `tests/regression/support/servers.py`.

**`src/routes/routes.js`:** `employeeLogin` becomes `/employee` and `reviewerLogin` becomes `/reviewer`.

**Landing page** (the signed-out section of `index.html`, with styles added to `styles.css`):
- A headline, a two-line explanation, and buttons to `/employee` and `/reviewer`.
- "How it works" in three steps: submit, review, decided and on record. The steps describe the rules in words, with no amounts or categories.
- A one-line "Built with: FastAPI, Supabase (Auth + PostgreSQL with row-level security), plain HTML/CSS/JS".
- The skip link targets the landing section while signed out, as it does today.

**Tests:**
- Sign-in tests use `/employee` and `/reviewer`.
- New checks:
  - the landing page shows both buttons with the right addresses while signed out;
  - `/reviewer` has no sign-up option;
  - `/signin.html` with no role goes to the landing page;
  - the landing page has no horizontal overflow at 360, 768 and 1280 px.

**Docs:** README, DEPLOYMENT, HANDOVER, demo-script and architecture now use the new addresses. `prod_smoke.py` is checked for old addresses too.

## Left to the builder

- Exact wording and spacing, within the existing styles.
- How the CSS for the new sections is organised.
