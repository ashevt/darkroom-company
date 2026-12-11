Feature: Retrieving, retaining and applying knowledge

  @covers_DR-6.1
  Scenario: Fresh agent finds an agreement
    Given a project has a current clause and a fresh agent has only the root guide and the assignment
    When the agent looks up the promise and how to check it
    Then it returns the current clause and scenario using the relevant branch

  @covers_DR-6.2
  Scenario: Receive the same source twice
    Given capture already contains authorized source S at revision R with receipt date and verification status
    When the team processes S at R again on request
    Then one record retains its provenance and accessible link and can be found through its card

  @covers_DR-6.3
  Scenario: Correct source information
    Given decision D cited R1 and corrected revision R2 is available
    When the team updates the source index
    Then the current reference opens R2 and D still resolves to R1 and its date of use

  @covers_DR-6.4
  Scenario: Apply a practice to a product
    Given a source and card exist and the owner authorized adoption in a project
    When the team records the adoption
    Then it links to the concrete project change and its verification result

  @covers_DR-6.5
  Scenario: Share an authorized practice
    Given company A holds a private document and a separately approved description of a method
    When a member of B opens the method through the shared index
    Then the method is accessible without private material, user IDs or secrets from A

  @covers_DR-6.6
  Scenario: Fix a retrieval mistake
    Given a fresh agent previously retrieved an obsolete clause and the guide was corrected with the documentation
    When the lookup is repeated in a clean session
    Then the agent cites the current revision and relevant scenario and the second result is recorded

  @covers_DR-6.6 @covers_DR-3.2
  Scenario: Correct behavior with obsolete instructions
    Given a passing scenario and accepted clause require export B but user instructions still promise only A
    When Reviewer checks the candidate
    Then it returns to Developer with the obsolete section and accepted clause before PM acceptance

  @covers_DR-6.7 @covers_DR-6.1
  Scenario: Founder submits meeting text in the active project
    Given the founder opened A and sent the PM transcript text authorized for A without timestamps
    When the PM confirms capture of the meeting
    Then the task opens the card and original at the accepted revision of A
    And a fresh member finds the card from A's root guide and checks a conclusion by paragraph number

  @covers_DR-6.7 @covers_DR-6.2
  Scenario: Duplicate submission while awaiting merge
    Given the original is in A, its card awaits merge and the member resubmitted the same text as a file
    When the existing card PR is accepted
    Then there is one original for the version, one current card and one confirmation in the task

  @covers_DR-6.3 @covers_DR-6.8
  Scenario: Correcting a transcript preserves an earlier citation
    Given a card cites paragraph 8 of R1 and the speaker corrected an amount in R2
    When the PM accepts the corrected text of the same meeting
    Then the current card cites the corrected amount in R2 and the earlier link still opens paragraph 8 of R1

  @covers_DR-6.8
  Scenario: A meeting idea stays a proposal
    Given the contract promises CSV and paragraph 12 says “Next time we could try PDF”
    When the PM publishes the meeting card
    Then CSV links to the accepted clause and PDF is labeled as a proposal citing paragraph 12
    And the contract and budget keep their values and there are no Developer tasks or Decisions cards for PDF

  @covers_DR-6.8
  Scenario: An open decision already owns the format choice
    Given release awaits a choice between CSV and PDF and Decisions already contains open card D for it
    When the PM receives a meeting passage with a new argument for PDF
    Then the meeting card links to D, its owner sees the argument and source, and exactly one format choice stays open

  @covers_DR-6.7 @covers_DR-6.5
  Scenario: Transcript access is narrower than repository access
    Given only two A members may read the original, a summary is approved for team A, and nothing is approved for B
    When the PM captures the meeting on behalf of one of those two members
    Then A's repository contains the permitted summary and only the original two members can read the transcript
    And neither B's repository nor the shared factory journal contains excerpts or meeting links

  @covers_DR-6.7 @covers_DR-4.2
  Scenario: Transcript arrives outside a selected project
    Given a member of A and B pasted a transcript in an unbound chat
    When the member asks the PM to save it
    Then the PM asks for the destination and neither repository has a new source or card

  @covers_DR-6.7
  Scenario: A repository write is denied
    Given a member submitted a permitted transcript to A and the PM cannot write the project card
    When the PM attempts to record the meeting
    Then the original task shows the failed write and no successful receipt
