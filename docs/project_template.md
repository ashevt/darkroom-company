# What a new product receives

Create a separate [Paperclip project and private repository](applications.md#bind-one-repository-to-each-product) for each product. The portable company import provides agent instructions and skills. The following files belong to the product starter.

The [starter guide](../templates/AGENTS.md) distinguishes the factory’s Next.js source from the static files seeded into a product. Vercel currently serves the latter without running a project build.

The owner selects a name, collaborators, initial project, spending limits and provider connections. The setup card shows ready resources, outstanding steps and who can resolve them. Readiness includes a check under each relevant role, including Developer reading instructions inside the assigned workspace.

| Product entry point | Initial content | Owner |
| --- | --- | --- |
| Root README | User, goal, demo and starting point for a participant | PM |
| Root AGENTS.md | Purpose and routes to local context | Developer and PM |
| docs/ | Short guide, glossary, stable contract IDs and user instructions as features arrive | PM owns meaning, Developer maintains consistency with the release |
| specs/ | Local guide, observable examples, Covers and the actual run command | Developer, checked by Reviewer |
| Implementation | Code and a local guide to entry points, checks and boundaries | Developer |
| knowledge/ | Guide to sources and short cards. The first meeting adds a source and index entry | PM. [Meeting procedure](meetings.md) |

Add a guide when a subject acquires content. Identify its owner, questions it answers and next reference. Use previous revisions explicitly for historical questions. Template updates preserve local requirements and data.

## Install and verify roles

The product starter includes a version of the [role instructions](../roles/AGENTS.md) in the product's `roles/` directory. Link it from the root guide. The Paperclip start instruction names the assigned role, its file (`roles/pm.md`, `roles/designer.md`, `roles/developer.md` or `roles/reviewer.md`) and product root. At start or handoff the agent reads the bound version and follows the relevant project branch. Teams can use the installed template without access to the factory repository.

A role definition specifies its task, recipient, permitted tools and resources, context, model and supported settings, completion condition, handoff format, limits and escalation route. Installing a role in another company binds credentials, repository, memory and budget afresh.

When a role instruction or model changes, evaluate that role on the [training exercise](../examples/meeting_revision.md). Record instruction version, model, input, action and verdict. Run this exercise on demand with synthetic data. File access can be checked without a model call. The PM must find the contract and create an interaction, Developer must access the repo, runtime and test command, and Reviewer must reach the pinned preview, evidence and contract. A missing binding names the affected role and resource.

## What the founder sees

1. Accessible companies and an explicit active company when switching.
2. An initiative with the original request, agreed scope, participants, status, resources and budget.
3. Current step, assignee, waiting reason and a stop control. Detailed logs on demand.
4. In Decisions, the choice owner, options, recommendation and consequences. Internal coordination goes through the PM.
5. A verified version link, short result, limits and spend. A follow-up iteration starts from the same initiative.

Calibrate the template on a fresh B project after work in A. Check that code, links and data stay within their project. [Contract](behavior.md)
