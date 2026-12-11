# A founder request became a downloadable CSV

The question was whether a person could give the factory an example, approve the scope once and get working software at the end of a review. For the synthetic pilot, the founder requested a public home page with an ordinary link named **Download CSV**. The independent fixture was a file named `amount.csv` with the exact UTF-8 contents `amount\n350\n`. Its two trailing row terminators mattered.

## What failed first

In the first initiative the PM put a visible link label in the field meant for downloaded bytes. The founder clarified the example. The PM then supplied the correct bytes and left the starting condition empty. Validation stopped that initiative as partial, with two model receipts estimated at **$0.001806**. Its history is preserved under `d4dbbb2e-0faa-4945-a60f-791da62bf62f`.

The factory now tells the PM what each machine-checked field means. For journeys without setup, it supplies the browser's actual starting condition when that field is empty. If a recipe still fails validation, the PM gets one repair attempt with the exact validation error before a scope card reaches the founder. A regression test exercises both paths.

## What passed

The founder submitted the corrected example through the authenticated initiative API. A synthetic operator ticket provided the identity. The linked initiative `da670529-c07d-4181-b91a-5b14caa5ad51` kept the remaining pilot allowance. The PM proposed the literal fixture and the founder approved its scope card through the same API.

| Observation | Recorded evidence |
| --- | --- |
| Developer reproduced the missing feature, committed the accepted clause and executable example, then changed the product | Clause `FEAT-41E62C18840E`, contract revision `35f55269d863b8646d42b98c3e83a583f2d297bf` |
| Reviewer exercised the agreed case independently and accepted the exact candidate | Product revision `4d2b6f984f668a391039ebf372594ead3ba5280f` |
| PM checked the real staging deployment, followed the public download link, and compared both the filename and bytes | Vercel deployment `dpl_DAKtcSsr1AZPsQ4RWdcnUd1cgwvE`. [Public synthetic preview](https://darkroom-019b0000-0000-7000-8-5efb82a586f5-3pp6o019f.vercel.app) |
| The accepted candidate became the project's canonical private Git revision | The pilot used a local bare repository and a Git diff as the review reference |
| The corrected run settled four OpenAI responses in the factory's usage ledger | **$0.002941** estimated. Across both initiatives, six receipts totaled **$0.004747** with zero outstanding reservations |

The model was `gpt-4.1-mini-2025-04-14`. The ledger uses recorded fresh input, cached input and output tokens at the snapshot's documented rates. Provider invoice reconciliation remains a separate operation. [Model rates](https://developers.openai.com/api/docs/models/gpt-4.1-mini)

## Isolation and remaining evidence

Each worker claim fixes its company, project, role and run before a provider call. The trusted control plane resolves Git and hosting bindings and records usage against the original run. The model receives a bounded role brief, relevant project material and a structured result schema. Developer edits are confined to supported public files and the product's user guide. The control plane owns role guides, the review contract, deployment configuration, and product account routes. A generated product has no server-side build hook in this release. A founder's first iteration can use any supported static frontend journey. Features needing custom servers or external browser integrations need their own implementation and acceptance evidence.

This run exercised public CSV delivery. Google account enrollment, a hosted GitHub pull request, and interaction between two signed-in testers need separate acceptance evidence. A direct member link to a workspace and the product's public preview have different access rules. The original run, receipts, revision and review handoffs remain inspectable in the relevant project.

The regression suite is available with `python -m unittest discover -s tests -p test_workers.py`. It includes changed deployment content, interrupted receipts, budget refusal, a red technical check and scope boundary tests. [Worker checks](../tests/test_workers.py)
