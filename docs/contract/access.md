# DR-4. Membership and isolation

**DR-4.1.** A person invited to a company signs in through Google with the verified address on the invitation. Returning with the same identity restores the account and membership.

**DR-4.2.** Members see the companies and projects they can access. Search, direct links, APIs, Decisions and internal evidence links enforce the same boundary.

**DR-4.3.** An account can belong to several companies. Switching selects the company whose agents, projects, conversations, artifacts, inbox and Decisions the member sees. New work belongs to the explicitly selected company and project. Results and charges for work already dispatched stay with the company and run that authorized it.

**DR-4.4.** An owner can grant or revoke a colleague's access to a selected project. Revocation applies to new requests from existing sessions. Removing a project grant preserves membership in other projects. A company grant includes future projects, subject to explicit project exclusions. Removing a company member also removes their direct project grants in that company. Access in other companies is preserved.

**DR-4.5.** Agents can use only their project's resources within their role. Installing the same role in another company creates a distinct agent with its own grants, budget and history.

**DR-4.6.** An external tester who signs in to a prototype can access their own product data. Factory membership requires a separate invitation. Direct API requests enforce isolation between testers.

## Native board

**DR-4.7.** On the hosted board the operator and teammates use Paperclip. The old portal address returns to the board. A valid native human invitation lets a verified Google identity reach Paperclip's invitation screen. Paperclip assigns the selected company role when the invitation is accepted. The link is single-use and transferable. If host sign-in loses the invitation, a new user can paste the original same-site link for ten minutes after Google verification. This one-use continuation grants no membership or session on its own. The board waits for invitation details before starting acceptance. This route is distinct from the email-bound legacy invitation in DR-4.1. A member's login cannot open the operator session. Removing native membership withdraws access to that company on the next request.
