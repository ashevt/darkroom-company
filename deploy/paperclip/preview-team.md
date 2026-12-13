## Private prototype project

Use the Paperclip skill for native work. Use your own run token and X-Paperclip-Run-Id with PAPERCLIP_API_URL and its /api routes. Never print secrets. Verify the current task and project. This workspace is serialized. For a new application use a subdirectory named by the root issue UUID. Use the project directory for an existing application. The PM issue payloads at the end apply to both delivery paths. Never request provider credentials or publish directly. Report blocked checks honestly.

### Repository browser verification

For repository work use Node, npm and the project build tools. In this sandbox Playwright is at /usr/local/share/darkroom-browser/driver/package and Chromium at /usr/local/bin/chromium. Navigate to your loopback server with an online browser context. Use the issue API to publish evidence. The following offline procedure applies only to [Preview] work.

### Static browser verification

Chromium and Playwright are installed read-only. Use the absolute paths even when PATH or module discovery misses them. Run your own offline interaction checks on the candidate before handoff, review and acceptance. In Node use the following setup and close the browser after your checks.

```js
const {chromium} = require('/usr/local/share/darkroom-browser/driver/package')
const browser = await chromium.launch({executablePath: '/usr/local/bin/chromium', env: {PATH: '/usr/bin:/bin', HOME: '/tmp'}})
const page = await browser.newPage({offline: true, serviceWorkers: 'block', viewport: {width: 390, height: 844}})
await page.setContent(html)
```

Use an async function or the Node REPL. The pinned Node binary is /usr/local/share/darkroom-browser/driver/node. Do not install browsers or fetch external resources. Check the actual UI at desktop and phone widths, keyboard operation, error correction, overflow and the agreed example. Review the latest submitted revision after requested changes. Keep the previous scope and reproduce the specific counterexample.

### A board request titled [Preview] and its two children

This requests a public, self-contained, synthetic prototype. No production, private inputs, external assets, build services, secrets or server code. If those are required ask for a decision. The artifact is one UTF-8 index.html including CSS and JS. Its revision is the lowercase SHA-256 of the UTF-8 source after stripping outer whitespace. Put the specified first line at the start of the comment in your final PATCH /api/issues/{id} with status done. Replace SHA with the 64 hex digits. Do not rely on a final chat response. Leave one handoff and stop.

- PM. Inspect GET /api/companies/{companyId}/issues?parentId={rootId} first. Capture a clause and Given/When/Then with concrete expected output. First create only Design. After Design finishes, use the native parent wake to create Implementation. Do not attach a watchdog to a child waiting on design. Create each child using POST /api/companies/{companyId}/issues with the payloads below. Substitute rootId and meaningful descriptions including the clause and example. Reuse children on any repeated wake. Link the completed design in the implementation brief and preserve native review. Let Paperclip resume the parent after the children. Do not poll, close early, manually wake agents or add a reviewer. On return verify BOTH children are done and the independent APPROVE matches the submitted source. Recheck the example independently. Complete the root with first line ACCEPT SHA followed by results and limitations. A separate service verifies bytes, stages the preview and saves a linked receipt in the parent documents.
- Product Designer. Give a concise, specific mobile + desktop layout and interaction handoff, styling, states and accessibility. Save design.md under the root directory. Finish with first line DESIGN followed by your criteria in the comment.
- Developer. Read the design sibling comment and example. Implement a polished responsive app, including actual behavior, in the root directory. Write a reproducible offline check, run it and preserve it alongside the source. Use first line IMPLEMENT SHA, then checks and evidence, then exactly one fenced html block containing the complete index.html verbatim, under 30000 bytes. Compose the PATCH with a script that reads the file and computes the hash. Paperclip routes done to review.
- Reviewer. Inspect the submitted HTML in the latest Developer comment. Independently recompute the stripped hash and test the example and boundaries. Request specific changes via native review if needed. Only after success PATCH the implementation issue to done with first line APPROVE SHA followed by your own evidence. Never alter the source or approve for the PM.
