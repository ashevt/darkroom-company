Feature: First-release acceptance from a founder's workspace

  @covers_DR-1.2 @covers_DR-1.4 @covers_DR-3.1
  Scenario: A founder turns a plain-language request into an engineering assignment
    Given the founder asked Tax's PM to export a corrected amount and the PM proposed a CSV with that value
    And the proposal and reference example await the founder's decision and no implementation has started
    When the founder accepts that scope and example in the initiative
    Then Tax's PM links the accepted decision, versioned product clause and acceptance scenario in its handoff
    And one assignment continues the authorized run with Tax's Developer and its configured Reviewer

  @covers_DR-3.3 @covers_DR-3.2 @covers_DR-2.2 @covers_DR-5.7
  Scenario: One launch reaches a reviewable product result
    Given an invited founder has a ready project, an approved bounded run and an agreed synthetic CSV export example
    And the fixture product needs a change to produce the agreed CSV
    When the founder starts delivery from the parent initiative
    Then the parent eventually contains one PM-accepted result with a working preview and total run spend
    And a tester can sign in with Google and download the agreed CSV from that revision
    And the task history links the clause, Developer's PR, independent review, deployment and PM acceptance to their revisions

  @covers_DR-4.3 @covers_DR-4.2 @covers_DR-5.2
  Scenario: A shared founder starts another product without carrying the first company's context
    Given a founder belongs to A and B, completed an initiative in A, and has switched to a ready project in B
    When the founder launches an agreed change in B
    Then its task, agent resource bindings and charges refer to B
    And a member who belongs only to A cannot retrieve B's result or evidence
