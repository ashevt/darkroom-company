# How the team delivers

| Participant | Starting point | Output and authority |
| --- | --- | --- |
| PM | Original request, local context and agreed budget | Interviews the founder, agrees scope, writes clauses and examples, answers internal questions and accepts the deployed outcome |
| Developer | Contract revision, clause IDs, workspace and test integrations | Reproduces the expected failure, implements and tests the change, updates instructions and hands over the PR, commit and preview |
| Reviewer | Candidate commit, agreed contract and evidence | Exercises the promise through its normal entry point and checks affected regressions. Approves the revision or returns a reproducible defect |
| Decision owner | One choice with alternatives, a recommendation and consequences | Decides scope, external authority or extra spend. The answer belongs to the originating initiative |

## Discovery and handoff

Preserve the founder's wider business outcome and agree on the first verifiable delivery. Keep the goal, owner and current proposal in the parent task. Store accepted rules in Git. A handoff carries the task ID, local guide, relevant clauses and revision, observed result and open question. This lets a new agent continue without loading the entire conversation.

## When a decision changes the contract

In Rinat Abdullin's workshop example, the team asks what should happen if the organizer reduces capacity below the number of existing reservations. The owner's answer becomes a contract clause and a scenario seeded with existing bookings. Another exercise grants an extra seat in a full workshop and checks that repeating the grant for the same participant preserves capacity. [Capacity walkthrough](https://code.abdullin.com/modules/C4M01_codebase_for_agents/unit/03_find_and_fix_friction_walkthrough) · [Extra-seat example](https://code.abdullin.com/modules/C4M02_executable_specs/unit/02_feature_clauses_and_specs)

A Darkroom Decisions card can present such a boundary example, the current rule, options and user consequences.

| Situation | Action | What remains traceable |
| --- | --- | --- |
| Existing contract answers the question | Reproduce the example and fix any discrepancy | Existing clause and regression scenario |
| Owner accepts a new user promise | PM links the chosen option to a contract revision and gives Developer the clause and boundary example | Decision, revision, Covers tag and run result |
| Owner declines or asks for clarification | Close the declined proposal or return it to discovery | Current contract and the owner's answer. Dependent implementation waits for agreement |
| Owner grants extra spend to one run | Verify authority and apply that grant once to that run | Decision and spend in run history. A permanent budget change needs its own decision |

Darkroom checks recipient, decision outcome, clause and revision, linked scenario, CI result and deployed commit. Reviewer judges whether the check actually distinguishes the agreed behavior and whether user instructions describe it accurately.

## Paperclip configuration

Developer is the delivery assignee. The target `executionPolicy` uses an independent `review` stage and a PM `approval` stage. Show assignments and transitions in task properties and history. Return a defect and its reproduction in the same transition back to the original implementer. Verify revision freshness and inheritance of routine policy on newly created subtasks against the installed Paperclip version.

Within scope, questions go to the PM first. For a human choice, the PM opens an interaction on the originating issue using `ask_user_questions` or `request_confirmation` as appropriate. Company policy determines who can authorize access or spend. Decisions presents the choice, recipient and evidence. Results requiring no choice stay in the parent. Service messages remain in history.

## Final result

Lead with what the user can now do. Include the version URL, what the PM exercised, actual outcome, limits, spend and any founder action. Link detailed tests, logs or a short video as needed. For a partial result, identify what is usable, the stopping reason and the condition for continuing. [Delivery contract](contract/delivery.md) · [Paperclip heartbeat protocol](https://github.com/paperclipai/paperclip/blob/v2026.1207.0/docs/guides/agent-developer/heartbeat-protocol.md)

## Running child assignments

Add child tasks to the initiative and select **Run with subtasks**. Once the founder has approved the scope, each ready assignment runs against the same project and run budget. Dependencies wait for reviewed evidence. An optional child cap further limits its own work, and each receipt identifies the child and role. Agent handoffs continue this manual run. A project member assigned human work or review can return a short observation in the same initiative.

A Developer submits a change on the initiative's branch. A PM stores a source-linked memo in the project's `docs/drafts` directory. A Reviewer can independently exercise the agreed example. The assigned reviewer sees the revision and evidence, and the PM reviews a Reviewer-authored inspection to preserve independence. Each approved change becomes the next base for delivery. An installed role works under its pinned instructions, permitted project tools and budget. An unsupported assignment returns a partial result with its missing capability. Repeated checks or three unsuccessful reviews also return partial evidence to the owner.

## Drafts and implementation questions

A colleague can save a private draft and return to it later. A draft enters the worker queue only when its author selects **Launch**. Launching the same draft twice leads to the original run. A manual routine can use the project's default technical reviewer, or an owner can select a specific reviewer in its settings. Changing the setting affects future runs.

An approved scope Decision records what the founder delegated. When two implementation options fit that scope, Developer can send the PM a short question, the options and the accepted Decision ID. PM chooses an offered option and records a reason in the same initiative. Developer receives that choice on its next pass. A repeated question returns a partial result with the previous answer and a concrete resumption condition. A scope change or a higher spending ceiling follows the human Decisions path.
