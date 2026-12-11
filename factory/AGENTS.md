# Factory implementation

Start with the relevant clause in [the contract](../docs/behavior.md). Run the matching example before changing behavior.

| Question | Follow |
| --- | --- |
| Who can see a company, a project, an invitation or a transcript? | [Identity](identity.py), [membership](access.py), then [project memory](knowledge.py) |
| How does a founder request become work? | [HTTP entry points](app.py), [transitions](engine.py), [supervisor](runtime.py), [role dispatch](dispatch.py) |
| Which agent can spend, and what did a real call cost? | [Role adapters](workers.py), [ledger](ledger.py) |
| Which source revision, preview or native issue is authoritative? | [Provisioning](provision.py), [user exercise](exercise.py), [Paperclip projection](native_sync.py) |
| How does a company install roles or adopt a practice? | [Role catalog](growth.py), [practices](practices.py) |
| How can an operator recover safely? | [Operations guide](../docs/recovery.md) and [operator CLI](operator.py) |
