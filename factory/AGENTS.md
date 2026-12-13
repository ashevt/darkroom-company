# Factory implementation

Start with the relevant clause in [the contract](../docs/behavior.md). Run the matching example before changing behavior.

| Question | Follow |
| --- | --- |
| Who can see a company, a project, an invitation or a transcript? | [Identity](identity.py), [membership](access.py), [project activity and search](activity.py), then [project memory](knowledge.py) |
| Where do people work? | [Hosted Paperclip](../docs/paperclip.md), [personal sessions](board_auth.py), [proxy](../deploy/host/paperclip.nginx). The [legacy workspace](static/AGENTS.md) runs only in standalone mode. |
| How do roles read files, use company skills, run Codex and inspect the UI? | [Shared assignments](skill_pack.py), [Studio bridge](studio.py) and [disposable workspace](../deploy/studio/README.md) |
| How does a reviewed repository change leave its sandbox? | [Native review evidence](../deploy/paperclip/git_delivery.py), [bare Git transport](git_preview.py) and [protected Vercel Preview](vercel_preview.py) |
| Who can publish a native prototype? | [Board approval and handoffs](native_preview.py), [deployment and verification](static_deploy.py) |
| Where are output images and token receipts produced? | [Result formatting](results.py), [offline browser](preview.py), [native lab receipts](lab_results.py) |
| How does an agent answer a direct message? | [Chat routing](native_chat.py) and [native publication](native_adapter.py). Verify the saved reply after reloading Paperclip. |

| How does a founder request become work? | [HTTP entry points](app.py), [transitions](engine.py), [supervisor](runtime.py), [role dispatch](dispatch.py) |
| Which agent can spend, and what did a real call cost? | [Role adapters](workers.py), [ledger](ledger.py) |
| Which source revision, preview or native issue is authoritative? | [Provisioning](provision.py), [GitHub product grants](github_auth.py), [user exercise](exercise.py), [Paperclip dispatch](native_delivery.py), [native state](native_sync.py) |
| How does a company install roles or adopt a practice? | [Native organization](organization.py), [role catalog](growth.py), [practices](practices.py) |
| How can an operator recover safely? | [Operations guide](../docs/recovery.md) and [operator CLI](operator.py) |

For a PM clarifying an existing agreement, use the [project decision lookup](agreements.py). For a saved draft, follow the [manual launch route](draft_routes.py). For agent and reviewer work below a parent, see the [subtask dispatcher](task_dispatch.py). Source and delivery receipts are indexed in [initiative knowledge](knowledge_delivery.py).
