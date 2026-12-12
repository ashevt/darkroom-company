Feature: Workspace setup and publication

  @covers_DR-2.1
  Scenario: Retry interrupted provisioning
    Given GitHub created a repository for request P, its reply was lost and no deployment exists
    When the owner retries P
    Then setup binds the existing repository to P and continues with the missing resource

  @covers_DR-2.1
  Scenario: Concurrent requests
    Given provisioning request P has no resources yet
    When two deliveries of P arrive simultaneously
    Then both refer to one setup operation with one binding for each requested resource

  @covers_DR-2.2
  Scenario: First Google sign-in at the demo
    Given a guest has the public link and no record in the product database
    When the guest signs in successfully with Google for the first time
    Then the guest has a product user record and working product session

  @covers_DR-2.2
  Scenario: Returning Google user
    Given a guest has a product record with a saved test object
    When the guest signs in to the same product through Google again
    Then the original record and object are available

  @covers_DR-2.3
  Scenario: Verify actual tool access
    Given the registry reports ready but Developer cannot read the assigned repository
    When setup checks readiness using each role's access
    Then setup identifies Developer's denied access and withholds ready status

  @covers_DR-2.3
  Scenario: A ready workspace
    Given a budget is set and the relevant roles passed the binding checks
    When the owner opens the prepared project
    Then the page shows the team including Reviewer, repository, isolated runtime, deployment, storage and budget

  @covers_DR-2.4
  Scenario: Resume after connection
    Given the owner supplied the missing GitHub grant for P
    When the factory resumes P
    Then the step completes with the binding and the task does not request the connection again

  @covers_DR-2.5
  Scenario: Provider diagnostic contains a secret
    Given a test provider returned a diagnostic containing a unique synthetic secret
    When Developer opens the operation log and result card
    Then the visible diagnostics and result contain no secret value

  @covers_DR-2.6
  Scenario: Deployment exists but is unreachable
    Given Vercel issued an ID and URL for commit C but the application health check returned 503
    When the factory processes the deployment result
    Then the status identifies the unreachable deployment, its ID and revision C

  @covers_DR-2.7
  Scenario: Independent release authority
    Given Developer can update previews and has no production grant for C
    When Developer requests promotion of C to production
    Then production retains its revision and the owner can see the outstanding release authorization

  @covers_DR-2.8
  Scenario: Unavailable PM model configuration
    Given the PM requests medium reasoning, its adapter does not support it and fallback is disallowed
    When setup validates the role before the first paid run
    Then the owner sees the unsupported setting and no paid fallback call is sent

  @covers_DR-2.9
  Scenario Outline: <role> has a role-specific entry point in a new project
    Given project B has template V, a fresh session and <role> may access only B
    When <role> opens its assigned work in B
    Then its starting context names <file> at V and B's root guide, and its run record identifies V

    Examples:
      | role      | file               |
      | PM        | roles/pm.md        |
      | Developer | roles/developer.md |
      | Reviewer  | roles/reviewer.md  |

  @covers_DR-2.9
  Scenario: Reviewer cannot read updated instructions
    Given the template changed from V1 to V2 and Reviewer's V2 file is missing from the workspace
    When the factory checks project readiness
    Then the result identifies Reviewer, V2 and the missing path before any paid role execution

  @covers_DR-2.7
  Scenario: Promote the exact approved revision
    Given the release owner authorized project A revision C1 and previews exist for C1 and newer C2
    When the authorized promotion for C1 completes
    Then A's production URL serves C1 and its release history identifies the authorization and deployment

  @covers_DR-2.10 @covers_DR-2.7
  Scenario: Restore a compatible application deployment
    Given production serves C2 and a previously accepted C1 is compatible with the current schema
    When the release owner authorizes restoration of C1 in the same project
    Then the production URL serves C1 and history records the change from C2, its author and verified deployment

  @covers_DR-2.10
  Scenario: Previous application version cannot read the current schema
    Given production serves C2 and its current schema is incompatible with C1
    When the release owner requests restoration of C1
    Then production retains C2 and the owner sees the incompatibility and unresolved recovery action

  @covers_DR-2.4 @covers_DR-2.3
  Scenario: Runtime grant missing despite a working founder connection
    Given a founder can access the hosting service from chat but the provisioner lacks access to project A
    When the provisioner checks its binding for A
    Then setup shows the missing hosting grant, its owner action and connection link before reporting readiness

  @covers_DR-2.6
  Scenario: Preview route serves the wrong revision
    Given the requested candidate is C2 but the reachable demo URL serves C1
    When the factory verifies the preview
    Then its status identifies the mismatch and the PM cannot accept that URL as C2

  @covers_DR-2.11 @covers_DR-5.4
  Scenario: Retire a project while keeping its database
    Given project A has a pending run, a worker and a billable database and project B uses a separate worker
    When A's owner retires A with an explicit instruction to release its worker and retain the database
    Then A starts no new paid work, the worker's release is confirmed with the provider and the retained database is shown as billable
    And A's audit history is readable by its owner and B's worker stays available

  @covers_DR-2.11 @covers_DR-5.5
  Scenario: Provider has not confirmed a resource release
    Given the owner authorized release of A's worker and the provider has not confirmed completion
    When the owner opens retirement status
    Then the worker is shown as awaiting reconciliation with possible ongoing charges and its provider ID

  @covers_DR-2.1 @covers_DR-2.2
  Scenario: A new product can open its account without a Next.js server
    Given the factory has its versioned UI starter
    When a fresh product receives its initial files
    Then the home page opens the account route and both pages load the shared shadcn styles
    And only the existing account module controls sign-in and document uploads

  @covers_DR-2.1
  Scenario: A developer tries a server route without changing the static release
    Given the factory has its versioned UI starter
    When a developer selects the server build for one Next.js workspace
    Then Next.js allows server handlers in that workspace
    And the default build still exports static files and seeds no server code
