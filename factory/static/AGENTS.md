# Hosted Paperclip and the earlier workspace

[Approval layout](approvals.css) and [old receipt links](board.js) are served by the [host proxy](../../deploy/host/paperclip.nginx). Keep decisions and their handlers in Paperclip. Run the [native regression](../../tests/company_smoke.py) on UI upgrades.

The portal is a browser client of the authenticated factory API. Keep the active company and project in every navigation target and mutation. Server membership checks apply to direct links too.

- Start with [app.js](app.js) for session setup, loading and changing a workspace, pending form state, or a decision link.
- Use [layout.js](layout.js) for the company and project switchers and [views.js](views.js) for project screens and source receipts.
- Use [dialogs.js](dialogs.js) for a user action and its HTTP request. Manual launches, approvals and releases each need an explicit action.
- Shared HTML escaping, link rendering and accessibility helpers live in [ui.js](ui.js). Keep rendering safe for content from members and agents.
- Check [browser acceptance](../../tests/test_workspace_browser.py) and the [membership examples](../../specs/access.feature) before changing navigation or display scope.
