Feature: Private Paperclip projections

  @covers_DR-2.3 @covers_DR-4.2
  Scenario: Confirm a native team's project grants
    Given a saved native project and three scoped role identities
    When the factory rechecks the installation against Paperclip
    Then all three roles must belong only to that private project and have native wakes disabled

  @covers_DR-2.3 @covers_DR-4.2
  Scenario Outline: Withhold native readiness after grant drift
    Given a saved native project and three scoped role identities
    And the provider now reports <drift>
    When the factory rechecks the installation against Paperclip
    Then the setup check returns a native binding error

    Examples:
      | drift                             |
      | an additional project grant       |
      | another tenant on one role        |
      | native on-demand wakes enabled    |
      | an open project                   |

  @covers_DR-4.2
  Scenario: Execute a private team on assignment
    Given a saved native project and three scoped role identities
    And the project explicitly admits the three process adapters
    When the factory verifies the assignment-driven installation
    Then the three roles can wake on demand with all periodic triggers disabled

  @covers_DR-4.2
  Scenario: Reject an unrelated program on a delivery role
    Given a saved native project and three scoped role identities
    And the project explicitly admits the three process adapters
    And the developer command is different from the registered adapter
    When the factory verifies the assignment-driven installation
    Then the setup check returns a native binding error

  @covers_DR-3.4
  Scenario: Pin approval to the reviewed requirements
    Given a native scope proposal with a concrete acceptance example
    When the same scope confirmation is published twice
    Then both confirmations point to the same saved document revision and decision key

  @covers_DR-4.2
  Scenario: Prevent sharing a native organization between unrelated companies
    Given a saved native project and three scoped role identities
    When a second company tries to bind that same native organization
    Then the second company has no saved native binding

  @covers_DR-4.5
  Scenario: Withhold readiness when a native agent loses its guide
    Given a saved native project and three scoped role identities
    And the project explicitly admits the three process adapters
    And the reviewer has no saved instruction file
    When the factory verifies the assignment-driven installation
    Then the setup check returns a native binding error

  @covers_DR-4.7 @covers_DR-4.2
  Scenario: Open the native invitation after Google sign-in
    Given an unused Paperclip invitation for a person
    When a new teammate signs in through Google from the invitation
    Then the teammate returns to the native invitation with a personal session
    And the internal service does not serve the legacy workspace
    And the operator cookie cannot replace that session

  @covers_DR-4.7
  Scenario: Refuse agent invitations during human registration
    Given a Paperclip invitation limited to agents
    When a new teammate signs in through Google from the invitation
    Then no personal board session is issued

  @covers_DR-1.7 @covers_DR-4.3
  Scenario Outline: Discuss work in a personal chat without launching delivery
    Given an owner opened a projectless chat with <role> in Paperclip
    When Paperclip retries the same saved human message
    Then the same role answers once using only the current conversation
    And no delivery or approval starts and one model call is charged

    Examples:
      | role      |
      | PM        |
      | Developer |
      | Reviewer  |

  @covers_DR-1.7 @covers_DR-4.2
  Scenario: A chat cannot use another company's role
    Given an owner opened a projectless chat with PM in Paperclip
    When the chat points to an unrelated company
    Then the worker refuses the message and records zero provider usage for the rejected attempt

  @covers_DR-1.7
  Scenario: Resume a stopped chat through Paperclip recovery
    Given an owner opened a projectless chat with PM in Paperclip
    When Paperclip restores the failed turn with only its original run identifier
    Then the PM replies to the original message without processing a newer one

  @covers_DR-3.1 @covers_DR-3.4
  Scenario: Scope approval cannot charge development to a PM wake
    Given a native PM assignment waiting on a saved scope decision
    When the PM heartbeat resolves the founder's approval
    Then development is queued with no Developer call on that heartbeat

  @covers_DR-2.7 @covers_DR-3.3
  Scenario: Native preview acceptance preserves the default branch
    Given a reviewed native preview with matching user instructions
    When the PM accepts the native preview
    Then the accepted deployment and pull request refer to the reviewed revision and main stays unchanged

  @covers_DR-6.6 @covers_DR-3.2
  Scenario: Native review catches a missing guide for a new control
    Given a passing native download with no instructions for its new button
    When Reviewer checks the candidate
    Then Developer receives the missing control label and guide path before acceptance

  @covers_DR-2.8 @covers_DR-5.2
  Scenario Outline: Meter the hosted reasoning profiles
    Given a hosted <role> using the approved medium profile
    When that role submits a structured response request
    Then the provider receives <model> with medium effort and usage is priced once

    Examples:
      | role      | model         |
      | PM        | gpt-6.3-astra |
      | Developer | gpt-6.2-sol   |
      | Reviewer  | gpt-6.2-sol   |

  @covers_DR-1.7 @covers_DR-2.9
  Scenario: Project chat shares delivery instructions
    Given an owner opened a projectless chat with PM in Paperclip
    And the bound project has a revision with a private role guide
    When Paperclip retries the same saved human message
    Then chat uses the pinned PM instructions and project guide once
    And no delivery or approval starts and one model call is charged

  @covers_DR-6.1 @covers_DR-2.5
  Scenario: Follow a project path beyond the initial guide
    Given a PM has a product snapshot and one assigned skill
    When PM reads a deep guide and requests a file outside the project
    Then only the guide and assigned skill are returned and the outside path is unavailable

  @covers_DR-1.7
  Scenario: Founder deliberately publishes a scoped handoff from PM chat
    Given an owner opened a projectless chat with PM in Paperclip
    And the owner explicitly saves a product backlog item
    When Paperclip retries the same saved human message
    Then there is one unassigned backlog item with only the supplied handoff and no paid dispatch
