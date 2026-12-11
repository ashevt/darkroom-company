Feature: Agreeing on outcomes and clauses

  @covers_DR-1.1
  Scenario: Preserve the original goal
    Given the founder requested a complete final document
    When the PM proposes a narrower first delivery
    Then the parent shows both the original goal and the proposed part

  @covers_DR-1.2
  Scenario: Unresolved scope
    Given two possible scopes produce different outcomes and the founder has not chosen one
    When the PM finishes preparing the proposal
    Then the proposal shows the boundaries, example and open choice, and implementation awaits agreement

  @covers_DR-1.3
  Scenario: Reuse an earlier decision
    Given Google sign-in and the file format are agreed and only the output language is unknown
    When the PM asks the founder to clarify requirements
    Then the question asks for the language and links to the decision that settled the other details

  @covers_DR-1.4
  Scenario: Traceable promise
    Given the founder agreed to the outcome in an identifiable decision
    When the PM records the new observable promise in Git
    Then the clause has a stable ID and decision link, and the scenario references that ID

  @covers_DR-1.5
  Scenario: Change an agreement
    Given the accepted contract requires export A and someone proposed export B during implementation
    When the owner accepts the replacement
    Then history connects both revisions and identifies affected checks

  @covers_DR-1.5
  Scenario: Decline proposed behavior
    Given the contract supports format A and a Decisions card proposes B
    When the owner declines the proposal
    Then the decision links to the initiative, the clause still promises only A and work on B has not started

  @covers_DR-1.5
  Scenario: Answer for a superseded promise
    Given a card proposes changing A to B but the owner has since agreed to C for that clause
    When confirmation for the A-to-B proposal arrives
    Then the clause retains C and the PM presents the current discrepancy before any change

  @covers_DR-1.6
  Scenario: Independent numerical reference
    Given the PM recorded an agreed rule, source and independent example totaling 125 and the baseline returns 120
    When Developer runs the same example against the corrected revision
    Then evidence shows the original 120 instead of 125 and the corrected result of 125
