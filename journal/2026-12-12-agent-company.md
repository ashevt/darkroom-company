# A team that can be checked twice

The lab began as a two-agent experiment. The second company already had PM and Reviewer. One project relied on the platform's fallback Designer guide. This made the diagram an unreliable way to tell what would run.

We put role instructions and three reviewed skills into a [portable team](../docs/releases.md). Paperclip accepted its preview with four roles, the three expected reporting lines, no credential inputs and no errors. Both hosted teams also received the two pinned Vercel skills. Studio gained the missing role file and the UI guide in its own repository. Both installation audits passed against 1.0.0.

## TIP-1

Five native Codex runs used one subscription in a private lab. The operator started each step and handled publication. PM and Reviewer worked from evidence in the task. An independent browser ran the interactions.

| Stage | Model, medium effort | Tokens including cache |
| --- | --- | ---: |
| Scope | gpt-6.3-astra | 15,012 |
| Design | gpt-6.2-sol | 55,302 |
| Development | gpt-6.2-sol | 104,416 |
| Review | gpt-6.2-sol | 24,674 |
| Acceptance | gpt-6.3-astra | 23,008 |

Paperclip reported 222,412 tokens including 155,008 cached. Model billing was included in the subscription. At the configured API rates the estimate was about $0.35. Hosting and subscription fees are separate.

The task list shortened a 1,313-character description to 1,200. The comparison stopped delivery before the next wake. Loading the complete issue by ID fixed the handoff. A regression test replays all five tasks with clipped list entries and rejects a changed preview or a refused review.

The [browser test](../examples/mobile/check_tip.py) passed on the submitted page and again on the bytes downloaded from Vercel staging. The SHA-256 digest was `066df28ba20a2c4b8d13426def7274c0dbb017d668993b6d3d3b7305eb59de6b`. Reviewer approved this digest and PM accepted it. Existing production stayed in place. The test covers mobile web only.

## Rehearsal limits

[The manual helper](../deploy/paperclip/rehearsal.py) is specific to this fixture. It uses the operator's Paperclip client to call `step(client, index, evidence)` one stage at a time, with zero-based indexes. Wait for the saved comment and inspect the output before continuing. Supply the browser JSON for stage 3. For stage 4 add the SHA-256 of the retrieved preview bytes as `previewSha256`. The helper relies on operator-supplied evidence. It cannot publish or fetch a deployment on its own.

An offline agent cannot finalize its issue. The helper disables demand wakes for that role after dispatch to prevent automatic repair attempts. Use only in an idle operator lab. Record the initial switches first. On completion or interruption, inspect the run history, resolve the open tasks in Paperclip and restore the original demand settings. Timers stay off. All five tasks were closed and all four roles were returned to interactive use.
