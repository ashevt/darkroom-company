Feature: Growing a company after the pilot

  @covers_DR-7.1 @covers_DR-4.5
  Scenario: Install a marketing department after a product ships
    Given the owner of A selected a marketing template with two roles and a reviewer for project X
    When the owner installs the template in X
    Then X shows one marketing department with the specified roles and reviewer bound to X
    And company B's roster and budget retain their previous values

  @covers_DR-7.1
  Scenario: Retry a department installation
    Given the department and both assigned roles already exist for installation request I
    When the factory receives I again
    Then the owner sees the same department and role IDs with no duplicate assignments

  @covers_DR-7.2 @covers_DR-2.9
  Scenario: Create a role within delegated authority
    Given an owner delegated role creation in X within a budget of 5 units using an already authorized tool
    And a proposed role specifies its purpose, instructions V, model, that tool, a 3-unit cap, reviewer and handoff check
    When the role builder activates the proposal in X
    Then the new role in X has those bindings and instruction version V within the delegated cap

  @covers_DR-7.2 @covers_DR-3.4
  Scenario: Proposed role needs a new external grant
    Given the role builder may use existing tools but its new role requires a new provider permission
    When the role builder submits the proposal
    Then the proposal awaits the named owner's decision with the requested grant visible
    And the new role has no access to the provider

  @covers_DR-7.3
  Scenario: Retain the previous role version after a failed evaluation
    Given role V1 caught a broken citation on reference case E and candidate V2 accepted the same defect
    When the owner retains V1 after comparing the two recorded evaluations
    Then the next assignment uses V1 and both evaluations retain their models, versions and observed verdicts

  @covers_DR-7.1 @covers_DR-7.2 @covers_DR-3.5
  Scenario: An installed Release Writer delivers work on demand
    Given an owner has installed a Release Writer with a 0.30 USD cap and an approved product brief
    When the owner assigns release notes to that role and starts the assignment
    Then the independent Reviewer approves a cited Markdown draft from the pinned writer version in this project's repository

  @covers_DR-7.5 @covers_DR-2.18
  Scenario: Carry only the reviewed team to another organization
    Given the checked Darkroom company sources
    When the operator builds the native import archive twice
    Then both archives contain exactly the same nine reviewed files at the package root and below

  @covers_DR-7.6
  Scenario: Read a pending hire in a narrow review panel
    Given a narrow Paperclip approval panel with an unbroken agent name
    When the operator opens the hire configuration
    Then the whole name fits and the decision controls have separate accessible bounds

  @covers_DR-7.6
  Scenario: Use the available decision column
    Given a wide Paperclip inbox with a pending decision
    When the operator opens and closes the side pane
    Then the summary and cards follow both edges of the toolbar
