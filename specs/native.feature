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
