#!/bin/sh
set -eu
test "$(id -un)" = exedev
test "$(id -u)" != 0
node --version
python3 --version
git --version
gh --version | head -1
pnpm --version
tsc --version
codex --version
playwright --version
export NODE_PATH=/usr/local/lib/node_modules
node <<'JS'
const { JSDOM } = require('jsdom');
const {window} = new JSDOM('<button>Tap</button>');
const button = window.document.querySelector('button');
button.addEventListener('click', () => button.textContent = 'Done');
button.click();
if (button.textContent !== 'Done') throw Error('DOM interaction failed');
window.close();
console.log('Offline DOM check passed. Browser rendering requires --browser.');
JS
case "${1:-}" in
    '') exit 0 ;;
    --browser) ;;
    *) exit 2 ;;
esac
node <<'JS'
const { chromium } = require("playwright");
(async () => {
  const browser = await chromium.launch({executablePath: "/usr/bin/chromium"});
  try {
    const page = await browser.newPage({viewport:{width:390,height:844},isMobile:true,hasTouch:true});
    await page.setContent('<meta name="viewport" content="width=device-width"><button onclick="this.innerText=42">Add</button>');
    await page.getByRole('button').tap();
    if (await page.evaluate(()=>innerWidth)!==390 ||
        await page.locator("button").innerText()!=="42" || (await page.screenshot()).length<1000)
      throw Error("Touch or rendering failed");
    console.log("390x844 touch and screenshot passed");
  } finally { await browser.close(); }
})().catch(error=>{console.error(error);process.exitCode=1});
JS
