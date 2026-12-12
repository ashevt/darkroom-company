# A mobile designer on a disposable machine

The previous Developer rehearsal tested a small calculation. For the design rehearsal we chose the same behavior, so a change in presentation could be checked against a known result. The original project remains private. The live Product Designer has the native Codex CLI adapter, medium reasoning, a managed role guide, Web Design Guidelines, the same project boundary as Developer and a separate identity. Both use the operator lab's subscription. The skill assignment does not confer network access.

## What survived the first VM

The designer read its skill and returned [an interactive HTML file](../examples/mobile/half-and-half.html) in a Paperclip comment on COD-2. It could run JavaScript logic checks on the stock VM, which lacked Chromium. After the VM disappeared we extracted the HTML and compared its SHA-256 with the saved version. The independent [browser check](../examples/mobile/verify.py) passed at 320, 390 and 430 CSS pixels. The operator saved a task document and closed the ticket.

## Provisioning observations

The private [registry](../deploy/paperclip/image/README.md) is separate from the Paperclip host. Only the registry carries both the management and sandbox tags. The scoped lifecycle key originally got HTTP 422 before the registry saw a request. After adding the sandbox tag, the registry received layer requests and an ephemeral lease succeeded. The tag grants sandbox management keys access to the registry VM too. Keep the published digest pinned and never store project or login data on that VM. The VM remains a resource to track. Its registry serves a read-only volume.

The first Chromium image passed its Docker smoke test but exposed two differences on COD-3. Node in a Codex command could not find global modules. The second image made modules discoverable through the workspace's parent directory. A second attempt then hit a Crashpad socket error in desktop Chromium. Both failures were captured in the native task. Do not count Docker tests or CLI discovery as proof of browser operation in an agent run.

The headless shell still needed a socket shutdown that offline Codex denied. We kept the policy and separated the tests. On the final image Product Designer ran the offline smoke check and exercised MOB-1 in jsdom on COD-3. The $12.51 split produced $6.26 and $6.25. Invalid input retained focus and Reset cleared the error. The operator separately ran the saved HTML in Chromium in the same image with networking disabled. Taps, validation, reset and overflow checks passed at all three widths. Neither test establishes native iOS or Android behavior.

## What got faster

We timed the same native adapter environment test with the command set to Node. Each run used a new VM. The measured time includes provisioning and checking the executable. It excludes model response time.

| VM setup | Elapsed seconds | Median |
| --- | --- | --- |
| Stock with bootstrap | 6.11, 5.44, 5.74 | 5.74 s |
| Pinned image after initial pull | 2.38, 2.28, 2.67 | 2.38 s |

The first environment connection probe with the new digest took 15.28 seconds. It used a different probe and included the initial pull. Cache misses may be slower than the stock setup. A repeat adapter test after switching both roles to Darkroom disposable passed in 2.55 seconds. This small sample measures one region and load level.

Both roles were idle after release with demand wakes enabled and timers off. All 37 recorded leases across the candidate and lab environments reported successful cleanup, including two failed acquisitions. The operator closed both tasks. Product work remains in Studio. No team credentials or repository access were added to the lab.
