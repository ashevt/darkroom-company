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
  Scenario: Recover a missing invitation after host sign-in
    Given a teammate reached the board home without the link after Google verification
    When the teammate pastes the original invitation from this host
    Then the teammate returns to the native invitation with a personal session
    And the continuation cannot be used a second time

  @covers_DR-4.7
  Scenario: Keep a foreign invitation out of registration
    Given a teammate reached the board home without the link after Google verification
    When the teammate pastes a link from a different host
    Then no personal board session is issued
    And no invitation was looked up

  @covers_DR-4.7
  Scenario: Refuse agent invitations during human registration
    Given a Paperclip invitation limited to agents
    When a new teammate signs in through Google from the invitation
    Then no personal board session is issued

  @covers_DR-1.7 @covers_DR-4.3 @covers_DR-2.16 @covers_DR-2.17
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
      | Designer  |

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

  @covers_DR-5.10 @covers_DR-5.2
  Scenario: Inspect API receipts without a Codex login
    Given two companies with settled API usage and an unavailable Codex connection
    When the operator reads the first company's usage
    Then only its settled receipts contribute to model tokens and estimated USD
    And subscription quota is unavailable and no work starts

  @covers_DR-5.10
  Scenario: Read a quota window independently of API receipts
    Given two companies with settled API usage and an unavailable Codex connection
    And the connected account reports a fractional Codex usage percentage
    When the operator reads the first company's usage
    Then the window retains its reset time and fractional percentage without changing estimated USD

  @covers_DR-2.12 @covers_DR-2.5
  Scenario: Stage the native pilot twice
    Given a Paperclip instance with a working exe.dev plugin and an existing team
    When the operator stages the Codex pilot twice
    Then one private pilot and disposable environment exist with the Developer on setup hold
    And the native adapter selects the CLI without reinstalling the VM toolchain
    And the lab guide requires offline evidence in the final answer
    And the Developer is confined to the private project with isolated workspaces enabled
    And the existing team is unchanged and no probe or wake was sent

  @covers_DR-2.12 @covers_DR-2.5
  Scenario: Stop staging before local execution can be selected
    Given a Paperclip instance with a working exe.dev plugin and an existing team
    And the pilot has no sandbox credentials
    When the operator stages the Codex pilot twice
    Then the operator sees the missing credential and there is no new environment or agent

  @covers_DR-2.12
  Scenario Outline: Refuse drift on the pilot Developer
    Given a Paperclip instance with a working exe.dev plugin and an existing team
    And a staged pilot now has <change>
    When the operator rechecks the staged pilot
    Then qualification is refused without dispatch or changing the saved configuration

    Examples:
      | change                           |
      | a foreign SSH credential         |
      | approval bypass enabled          |
      | a different instruction file     |
      | a retained sandbox               |
      | disabled isolation               |
      | a second project boundary        |
      | a revoked subscription           |
      | a second project grant           |
      | demand wakes during setup        |
      | periodic wakes after approval    |
      | a lab routine with demand wakes  |

  @covers_DR-2.12
  Scenario: Recheck an operator-approved pilot
    Given a Paperclip instance with a working exe.dev plugin and an existing team
    And the operator has approved the held Developer with a shared lab subscription
    When the operator rechecks the staged pilot
    Then the installed Developer is reported without writes or qualification

  @covers_DR-2.12
  Scenario: Check interactive follow-ups separately from scheduled work
    Given a Paperclip instance with a working exe.dev plugin and an existing team
    And the operator has approved the held Developer with a shared lab subscription
    And the operator enabled demand wakes for the lab
    When the operator rechecks the staged pilot
    Then the installed Developer is reported without writes or qualification
    And the operator sees demand wakes enabled with the periodic heartbeat off

  @covers_DR-2.13 @covers_DR-2.14
  Scenario: Add mobile design to the isolated engineering lab
    Given a Paperclip instance with a working exe.dev plugin and an existing team
    When the operator stages the Codex pilot twice
    Then the lab binds all four roles to the pinned engineering image
    And the mobile designer has an independent guide and design skill under the same restrictions

  @covers_DR-2.13 @covers_DR-2.14
  Scenario Outline: Refuse a mismatched engineering lab
    Given a Paperclip instance with a working exe.dev plugin and an existing team
    And the engineering lab has <fault>
    When the operator rechecks the staged pilot
    Then the engineering mismatch is rejected without a new grant or run

    Examples:
      | fault                         |
      | an unapproved image           |
      | an external designer project  |
      | a designer with coding skills |
      | an unexpected team member     |

  @covers_DR-2.15 @covers_DR-2.16
  Scenario: Recover a mobile preview on a repeated result sync
    Given a saved offline mock with a subscription receipt
    When the result is published twice
    Then one issue image is shown above the source with a single usage receipt

  @covers_DR-2.15 @covers_DR-2.16
  Scenario: A browser failure preserves cost information
    Given a saved offline mock with a subscription receipt
    And rendering the mock fails
    When the result is published twice
    Then the receipt identifies the missing preview and keeps the source

  @covers_DR-2.17
  Scenario: Install design guidance without sharing a project identity
    Given a saved native project and three scoped role identities
    When the operator installs a designer twice for the same project
    Then the designer is bound once to the project under its PM

  @covers_DR-2.18
  Scenario: Fork a portable team
    Given a reviewed four-role company package
    When a maintainer edits just the PM guide in a fork
    Then the original release detects the changed PM and preserves the other guides

  @covers_DR-2.19 @covers_DR-2.18
  Scenario: Stage the whole mobile team
    Given a Paperclip instance with a working exe.dev plugin and an existing team
    When the operator stages the Codex pilot twice
    Then the four distinct lab roles have pinned guidance and no automatic wake

  @covers_DR-2.19
  Scenario Outline: Bind a verdict to the tested preview
    Given a tested preview and a <kind> review
    When the operator checks the review for PM handoff
    Then the acceptance gate is <state>

    Examples:
      | kind               | state  |
      | matching           | open   |
      | rejected           | closed |
      | different revision | closed |
      | missing check      | closed |

  @covers_DR-2.18
  Scenario: A reviewed skill reference changes in Paperclip
    Given an assigned offline design guide with a replaced reference
    When the Studio worker loads the reference
    Then the modified file is withheld before the model runs

  @covers_DR-2.20
  Scenario: The mobile patch contains extra executable content
    Given an 18 percent selector that also loads another script
    When the lab validates the submitted change
    Then the new page is withheld from staging

  @covers_DR-2.21
  Scenario Outline: Preserve the active product team
    Given a candidate native team with <gap>
    When the operator checks the provider switch
    Then the existing product stays active with a report of <gap>

    Examples:
      | gap                         |
      | missing run reservation     |
      | foreign project credentials |
      | missing browser evidence    |

  @covers_DR-2.22
  Scenario: Prevent a different project from entering the Studio command
    Given a native Codex workspace for one Studio project
    When an agent tries the same command for a different project
    Then the sandbox request is rejected before any model call

  @covers_DR-2.23
  Scenario: The hosting provider promotes its first deployment
    Given a dedicated empty preview target that promotes its first upload
    When Studio prepares the first product preview
    Then only an empty marker reaches the production target and the sample goes to staging

  @covers_DR-2.22
  Scenario: Avoid a second executor for native requests
    Given an owner opened a projectless chat with PM in Paperclip
    When the old worker receives a run assigned to a native Codex agent
    Then the worker makes no request and creates no second accounting record

  @covers_DR-2.24 @covers_DR-2.12
  Scenario: Keep the reference team separate from an existing company
    Given a Paperclip instance with a working exe.dev plugin and an existing team
    When the operator stages the Codex pilot twice
    Then Darkroom requires board approval for hires and only PM can assign within its private project
    And the existing team is unchanged and no probe or wake was sent

  @covers_DR-2.24
  Scenario Outline: Protect a reference team during reinstallation
    Given a Paperclip instance with a working exe.dev plugin and an existing team
    And a staged pilot now has <drift>
    When the operator rechecks the staged pilot
    Then qualification is refused without dispatch or changing the saved configuration

    Examples:
      | drift                           |
      | a renamed private project       |
      | disabled hiring approval        |
      | a second task assigner          |
      | a renamed reference company     |

  @covers_DR-2.25 @covers_DR-2.19
  Scenario Outline: Release only the reviewed, authorized static revision
    Given a static implementation with <authorization> staging authorization
    When the operator requests publication of the checked implementation
    Then the staging client is called <times> times

    Examples:
      | authorization | times |
      | matching      | 1     |
      | absent        | 0     |
      | different     | 0     |
      | rejected      | 0     |
      | unchecked     | 0     |

  @covers_DR-2.25
  Scenario Outline: Leave no unattended execution at a staging pause
    Given a synthetic change with a <verdict> independent review and no staging consent
    When the operator runs the change until the first stop
    Then the root waits in backlog and the design and implementation are done
    And the review is <status> with four assignments, restored demand and no staging upload

    Examples:
      | verdict  | status  |
      | positive | done    |
      | negative | backlog |
