Feature: Membership and visibility

  @covers_DR-4.1
  Scenario: Accept a Google invitation
    Given Lena holds an invitation to A for her verified Google address
    When Lena signs in to the factory through Google
    Then Lena has one membership in A

  @covers_DR-4.1
  Scenario: Invitation opened with another address
    Given the invitation to A is addressed to Lena
    When a friend opens it and signs in with their own verified address
    Then the friend gains no membership and sees no projects in A

  @covers_DR-4.1
  Scenario: Returning member
    Given Lena accepted an invitation to A and has open tasks
    When Lena signs in with the same Google identity
    Then the original account opens with its membership and accessible tasks

  @covers_DR-4.2
  Scenario: Direct link to another company
    Given Lena belongs only to A and knows the identifier of a private project in B
    When Lena requests B's project by ID
    Then its name, tasks and contents are withheld

  @covers_DR-4.2
  Scenario: Search respects membership
    Given B alone has a decision with a unique title and Lena belongs only to A
    When Lena searches for the title from A
    Then search results and counts reveal no private decision

  @covers_DR-4.3
  Scenario: Switch the active company
    Given Ira belongs to A and B and has switched from A to B
    When Ira creates an initiative in a B project
    Then the initiative and its spending allocation belong to B

  @covers_DR-4.4
  Scenario: Revoke access during a session
    Given Ira is signed in to A and B and the owner revoked her access to a project in A
    When Ira requests the restricted project again in her existing session
    Then access is denied and her membership in B is preserved

  @covers_DR-4.4
  Scenario: Share one project with a co-founder
    Given A owns projects X and Y and Ira already has a factory account
    When the owner grants Ira access to X only
    Then Ira can open X and cannot see private project Y

  @covers_DR-4.5
  Scenario: Transfer a Developer role
    Given A's Developer template was installed in B with B's own resources
    When Developer in B requests A's private repository
    Then access is denied and A's run history is unavailable

  @covers_DR-4.6
  Scenario: Isolate two testers
    Given two testers signed in to a public demo and one saved a private file
    When the other requests that file using its known ID
    Then the file is inaccessible and demo sign-in has granted no factory membership

  @covers_DR-4.3 @covers_DR-4.2 @covers_DR-4.5
  Scenario: A founder switches from the fund team to the tax team
    Given the founder belongs to Fund and Tax and each company installed distinct PM, Developer and Reviewer agents
    And Fund has a private chat, a project artifact, an inbox item and an open decision while Tax has none
    When the founder selects Tax in the company switcher
    Then Tax is displayed as the active company and its agent directory and task assignee picker show the Tax agent IDs
    And the Tax workspace shows no Fund agents, chat or artifact and its inbox and open decision counts are zero

  @covers_DR-4.3 @covers_DR-5.2
  Scenario: Switching the interface preserves the owner of in-flight work
    Given a Fund run dispatched a billable call before the founder switched to Tax
    When the provider returns the result and its final receipt for that call
    Then the result and charge belong to the original Fund run and agent
    And Tax's run history and spending total are unchanged
