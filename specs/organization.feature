Feature: Native company operations

  @covers_DR-5.11
  Scenario: Keep the PM available without polling
    Given a private software team with four installed agents
    When the PM prepares a design for independent review
    Then the issue requests its PM watchdog and a separate reviewer
    And every role allows both silence thresholds without an interval wake

  @covers_DR-3.11
  Scenario: Split work without sharing writes
    Given a private software team with four installed agents
    When the PM plans two independent changes
    Then the changes share a parent and the integration depends on both
    And two developer slots require isolated Git worktrees

  @covers_DR-6.9
  Scenario: Protect the baseline against a cheaper regression
    Given a candidate that saves tokens but misses a reference defect
    When the improvement agent evaluates the candidate
    Then the baseline stays and the failed check is reported

  @covers_DR-7.4
  Scenario: Prefer an existing capability
    Given an approved employee already covers the requested capability
    When HR assesses the request
    Then HR recommends reuse without a hire or an additional permission
