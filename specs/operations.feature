Feature: Costs and recovery

  @covers_DR-5.1
  Scenario: Concurrent budget reservations
    Given the available balance is 10 units and two runs each request 7
    When the factory processes both reservations concurrently
    Then only one succeeds and the available balance is 3

  @covers_DR-5.2
  Scenario: Account for cached input
    Given sample rates per million tokens are 2 for fresh input, 0.5 for cached input and 4 for output, and the provider reports 1 million input including 0.4 million cached plus 0.2 million output
    When the factory meters the call
    Then the estimate is 2.20 units and the ledger identifies provider, actual model, agent and run

  @covers_DR-5.2
  Scenario: Deduplicate usage receipts
    Given usage receipt U for 2.20 has already been counted
    When the provider delivers U again
    Then the total for U remains 2.20

  @covers_DR-5.3
  Scenario: Reconcile with the provider bill
    Given the estimate is USD 8 and the bill is USD 10 for the same project and UTC day
    When the owner opens reconciliation
    Then estimate 8, bill 10 and unexplained difference 2 USD are shown separately

  @covers_DR-5.4
  Scenario: Stop a queue manually
    Given one call has been dispatched and three steps are queued
    When the owner stops the run
    Then new paid calls are blocked and the dispatched call remains in the ledger

  @covers_DR-5.4
  Scenario: Exhausted budget
    Given all available funds are reserved and partial work has been saved
    When the next step requests a paid call
    Then nothing is dispatched and the user sees the partial result and resumption condition

  @covers_DR-5.5
  Scenario: Restart after an external effect
    Given a provider created a deployment under key D but the factory stopped before recording its reply
    When the factory recovers the step
    Then it finds the deployment by D and binds it without creating a second deployment

  @covers_DR-5.6
  Scenario: Transient rate limit
    Given budget remains for one retry and the provider returns HTTP 429 with Retry-After of 60 seconds
    When the factory handles the response
    Then the reason and waiting period are visible and no request is sent before the permitted time

  @covers_DR-5.6
  Scenario: Empty successful response
    Given a successful query returned an empty list
    When the factory displays the result
    Then it shows a successful query with zero records and creates no connection card

  @covers_DR-5.7
  Scenario: Reconstruct a delivery
    Given the owner's initiative went through a PR, review, deployment and acceptance
    When the owner opens its history
    Then the initiative leads to clauses, calls, commit, deployment, evidence and decision author

  @covers_DR-5.1 @covers_DR-5.4
  Scenario: The company can pay but the run cannot
    Given the company has 40 units available and the run has 2 units of headroom
    When the run requests a call with a maximum cost of 3
    Then dispatch is withheld and the run limit is identified as the reason

  @covers_DR-5.1
  Scenario: A paid operation has no known upper bound
    Given the adapter cannot bound the operation and the owner has granted no exception
    When the run requests that operation
    Then no paid request is sent and the owner sees the choice of a bounded mode or explicit authorization

  @covers_DR-5.6
  Scenario: Provider denies a grant
    Given a project's test provider requires a binding that has been revoked
    When the agent attempts an authorized project lookup and the provider denies access
    Then the task identifies the missing grant and remains available for resumption after reconnection
    And it records neither an empty success nor a timed rate-limit retry

  @covers_DR-5.8 @covers_DR-5.2
  Scenario: Release unused reserved funds once
    Given a company with 10 units reserved 7 for a call and its final provider receipt is 4
    When settlement completes
    Then the ledger shows 4 charged, zero reserved for that call and 6 available

  @covers_DR-5.8
  Scenario: Replayed settlement does not release funds twice
    Given a call has settled for 4 units, released its remaining 3 and the available balance is 6
    When the same settlement is delivered again
    Then the available balance remains 6 and the call is charged exactly 4

  @covers_DR-5.8 @covers_DR-5.5
  Scenario: Lost receipt keeps the reservation open
    Given a run sent a paid call with 7 units reserved and the provider outcome is unknown
    When the owner stops the run
    Then the ledger still shows 7 reserved pending reconciliation and no replacement call is dispatched

  @covers_DR-5.9 @covers_DR-4.2
  Scenario: Restore a backup before resuming paid execution
    Given a tested backup at T contains project A's membership, a closed decision, a settled receipt and an unconfirmed deployment key
    When an operator restores it to an isolated recovery environment
    Then authorized users can retrieve those records at T and a B-only user cannot read them
    And paid dispatch stays paused pending provider reconciliation for the unconfirmed deployment
