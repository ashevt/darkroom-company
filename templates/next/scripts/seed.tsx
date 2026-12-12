// The hosted static profile uses the same server components without the Next runtime.
import { copyFile, writeFile } from "node:fs/promises";
import { renderToStaticMarkup } from "react-dom/server";
import { Home, Account } from "../components/workspace";

async function render(path: string, page: React.ReactNode) {
  const html = renderToStaticMarkup(
    <html lang="en">
      <head>
        <meta charSet="utf-8"/>
        <meta name="viewport" content="width=device-width,initial-scale=1"/>
        <title>Documents · Workspace</title>
        <link rel="stylesheet" href="./starter.css"/>
      </head>
      <body>{page}</body>
    </html>
  );
  await writeFile("../product/public/" + path, "<!doctype html>\n" + html + "\n");
}

async function seed() {
  // The managed account route must not load product-editable styles.
  await copyFile("../product/public/starter.css", "../product/public/account/starter.css");
  await render("index.html", <Home/>);
  await render("account/index.html",
    <><Account/><script type="module" src="/account/account.js"/></>);
}
seed().catch(error => {console.error(error); process.exitCode=1;});
