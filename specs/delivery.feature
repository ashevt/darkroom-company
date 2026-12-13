Feature: Delivery management

  @covers_DR-3.1
  Scenario: An explicit assignment wakes the agent
    Given the assigned PM has scheduling disabled and no active initiative
    When the founder sends an instruction to the PM from the project
    Then exactly one run is associated with the request

  @covers_DR-3.1
  Scenario: Draft left overnight
    Given the founder has a saved draft and schedules are off
    When a night passes without a manual start
    Then paid runs for the draft total zero

  @covers_DR-3.2
  Scenario: Return an actionable defect
    Given Developer submitted commit C where a corrected field is lost on refresh
    When Reviewer requests a change with reproduction steps
    Then the task returns to Developer with inputs, expected value and actual value

  @covers_DR-3.3
  Scenario: Accept with a version link
    Given Reviewer approved C and the PM exercised the agreed path on deployment V of C
    When the PM accepts the delivery
    Then the parent contains one result with V, C, verified outcome, limitations and cost

  @covers_DR-3.4
  Scenario: Duplicate notification for one choice
    Given the parent already has an open decision for the founder on the output format
    When the same choice event is redelivered
    Then the founder sees exactly one open Decisions card for this choice linked to the parent

  @covers_DR-3.4
  Scenario: Answer delivered twice
    Given the founder answered the card and the first delivery already resumed the task
    When the handler receives the same answer again
    Then there is one decision and one continuation

  @covers_DR-3.4 @covers_DR-5.4
  Scenario: Extra spend authorized for one run
    Given X and Y are waiting for budget and an authorized owner sees a card granting USD 3 extra for X
    When the owner authorizes the spend on that card
    Then X has USD 3 extra, Y stays on hold, and standing budget policy and product contract retain their values

  @covers_DR-3.5
  Scenario: Run a task tree on demand
    Given a parent has a completed child, a ready assignment and a child waiting on that assignment
    When the founder selects Run with subtasks
    Then the ready child starts once, the dependent child waits and the completed child is skipped

  @covers_DR-3.5
  Scenario: Dependency becomes ready
    Given a manual tree run is active and subtask B waits for successful completion of A
    When completion of A is confirmed
    Then B receives one start in the original run

  @covers_DR-3.6
  Scenario: Late descendant of a manual routine
    Given the routine root uses Reviewer R and PM P and has no local override
    When Developer creates a second-level subtask after the run started
    Then the new task's stages identify R and P

  @covers_DR-3.6 @covers_DR-3.1
  Scenario: Set a manual routine's reviewer in its settings
    Given a project owner has a manual routine with no reviewer and its project team includes Reviewer R
    When the owner selects R in the routine's reviewer field and saves the settings
    Then reopening the routine shows R as the default reviewer and its instruction text is unchanged
    And saving the setting has started zero runs

  @covers_DR-3.7
  Scenario: Review is stale
    Given Reviewer approved C1 and the PM has opened Developer's newer preview at C2
    When the PM attempts to accept C2 using the verdict on C1
    Then C2 returns to technical review with no final acceptance for C2

  @covers_DR-3.8
  Scenario: Question within the PM's authority
    Given the contract allows both interface choices and the PM has authority to decide
    When Developer refers the choice to the PM after checking the contract
    Then the PM records a choice in the initiative without a human decision card

  @covers_DR-3.9
  Scenario: Iteration limit reached
    Given the run limit is three attempts, the third missed its target and a useful partial artifact exists
    When the implementer finishes the third attempt
    Then no fourth paid pass starts and the partial artifact, reason and resumption condition are visible

  @covers_DR-3.10
  Scenario: Next iteration
    Given the initiative already has an accepted version V1
    When the founder requests a specific correction from that result
    Then the new iteration links to the original initiative and V1 remains accessible

  @covers_DR-3.4 @covers_DR-5.4
  Scenario: A collaborator cannot approve extra spending
    Given a run awaits extra spend and its open decision names an authorized billing owner
    When a collaborator with project access but no spending authority submits approval
    Then the decision remains pending for its owner and the run acquires no funds or continuation

  @covers_DR-3.6
  Scenario: An explicit reviewer override applies to the selected subtask
    Given a routine assigns R by default and the project owner may override one child's reviewer
    When the owner assigns S to that child with a reason
    Then the child shows S, the owner and the reason and its sibling still shows R

  @covers_DR-3.9
  Scenario: Stop early when a new pass would repeat the same evidence
    Given an attempt remains but Reviewer can name no new source or distinguishing check
    When the team concludes the current review
    Then the parent shows the partial evidence and missing fact, with no further paid search queued

  @covers_DR-3.12
  Scenario: Publish the exact prototype accepted by the team
    Given a private project with a board request for a public prototype
    When the designer, developer, independent reviewer and PM finish their native assignments
    Then only the matching revision is sent to preview even after a restart
    And a changed page or an agent-created request cannot use this grant

  @covers_DR-3.13
  Scenario: Prepare the same development tools for author and reviewer
    Given the private engineering workspace
    When the two engineering profiles are prepared
    Then both allow package installation without forcing a sandbox proxy on host probes

  @covers_DR-3.14
  Scenario: Use personal defaults without copying a manager's account
    Given the private engineering workspace
    When the owner requests personal connections for native providers
    Then the harness keeps its provider and drops the shared grant

  @covers_DR-3.15 @covers_DR-3.7
  Scenario: Deliver a reviewed Git history from an isolated directory
    Given a developer has bundled a new example and a fix with a matching independent review
    When the authorized preview delivery is retried
    Then the preview points to the reviewed commit and the default branch is unchanged

  @covers_DR-3.15
  Scenario Outline: Refuse unsafe Git delivery
    Given a developer has bundled a new example and a fix with a matching independent review
    And the delivery has <defect>
    When the authorized preview delivery is attempted
    Then no remote reference changes

    Examples:
      | defect                |
      | a different verdict   |
      | a conflicting branch  |
      | a changed test        |
      | an out-of-scope file  |

  @covers_DR-3.16
  Scenario: Include evidence rules in every team guide
    Given the private engineering workspace
    When the operator prepares the software and optional department instructions
    Then every guide connects a local source to an example and a handoff

  @covers_DR-3.17 @covers_DR-3.7
  Scenario: Request a protected preview of the reviewed agent commit
    Given a protected Git integration blocked the reviewed commit for an unmapped author
    When the pinned preview is requested twice
    Then Vercel receives one preview request for the same branch and SHA and returns one verified URL
