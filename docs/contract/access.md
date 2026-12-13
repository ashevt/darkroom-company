# DR-4. Membership and isolation

**DR-4.1.** In the standalone reference portal, a person invited to a company signs in through Google with the verified address on the invitation. Returning with the same identity restores the account and membership.

**DR-4.2.** Members see the companies and projects they can access. Search, direct links, APIs, Decisions and internal evidence links enforce the same boundary.

**DR-4.3.** An account can belong to several companies. Switching selects the company whose agents, projects, conversations, artifacts, inbox and Decisions the member sees. New work belongs to the explicitly selected company and project. Results and charges for work already dispatched stay with the company and run that authorized it.

**DR-4.4.** An owner can grant or revoke a colleague's access to a selected project. Revocation applies to new requests from existing sessions. Removing a project grant preserves membership in other projects. A company grant includes future projects, subject to explicit project exclusions. Removing a company member also removes their direct project grants in that company. Access in other companies is preserved.

**DR-4.5.** Agents can use only their project's resources within their role. Installing the same role in another company creates a distinct agent with its own grants, budget and history.

**DR-4.6.** An external tester who signs in to a prototype can access their own product data. Factory membership requires a separate invitation. Direct API requests enforce isolation between testers.

## Native board

**DR-4.7.** The hosted board uses Paperclip email and password registration, sign-in, sign-out and sessions. The private host checks HTTPS access separately. A person can create an account from a current human invitation or sign in with an existing account. Paperclip waits for the invitation details and grants the selected role only in the invited company. A link is single-use and transferable. An agent invitation cannot grant human membership. Returning with the same account restores its memberships. Removal takes effect on the next request. The legacy portal address returns to the board and the internal Darkroom listener exposes only health. No factory Google login or second session is required. Product accounts remain independent under DR-4.6.
