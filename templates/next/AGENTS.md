# UI starter

Start at [the shared views](components/workspace.tsx) for layout and [globals.css](app/globals.css) for shadcn tokens. This is Vercel's create-next-app TypeScript App Router starter with Tailwind and the official shadcn CLI's base-nova components. The account route shares [the product module](../product/public/account/account.js). Keep its IDs, callback path and session handling intact.

From this directory, use Node 24 and run `npm ci`, `npm run lint`, `npm run build` and `npm run seed`. The first build exports to ignored `out/`. The seed command renders the shared views into two HTML files and a stylesheet with a separate protected account copy under [the product starter](../product/public/). Commit the generated changes with the source. Keep static interactions usable without React hydration.

With the repository's Python development environment and Chromium, run `python scripts/check.py`. Set `DARKROOM_CHROMIUM` for a system browser and `SCREENSHOTS` for optional local captures. The check intercepts the Google authorization request using synthetic configuration. Test the real callback separately on an allowed origin. Use the [browser worker tests](../../deploy/browser/README.md) for downloads.

Only the static seed ships to new products today. A deployment of the Next source would need access to the parent product module at build time, public configuration and an allowed redirect URL. Never expose a service credential in either build.

## Server development

In an isolated checkout of this repository with Node 24, use the standard Next.js server for Route Handlers and server-side logic. Set the flag in that workspace only. Keep it set through build and start.

```sh
cd templates/next
npm ci
export DARKROOM_NEXT_SERVER=1
npm run dev -- --hostname 127.0.0.1
# After stopping the dev server, check a production build.
npm run build
npm start -- --hostname 127.0.0.1
```

The default is still a static export. Keep server-only routes in a server workspace. For a static build, use a clean starter checkout without those routes and unset the flag. Do not run `npm run seed` to deploy a server app. The [native pilot](../../planning/native-codex.md) describes what still needs a live proof.
