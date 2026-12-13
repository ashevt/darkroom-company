# Working in Darkroom

Start with one question. Each directory has a short local guide. Follow the relevant branch until you reach the source. For a human introduction, see the [README](README.md).

Check native Paperclip capabilities and the target company's existing connections first, including apps available through Composio. Verify effective access as the intended agent with a read-only check. If the capability is missing, agree on the alternative with the owner before creating a connection, adding an adapter or expanding access. Keep grants within their company.

- Install or fork a team → [release guide](docs/releases.md). Verify the [native UI](tests/company_smoke.py) before changing an adapter default.
- Product purpose and obligations → [docs](docs/AGENTS.md).
- New project files and the UI starter → [templates](templates/AGENTS.md).
- Assignment as PM, Product Designer, Developer or Reviewer → [role instructions](roles/AGENTS.md), then the current product.
- Trace the running platform and its adapters → [implementation map](factory/AGENTS.md).
- Check one promise → [specs](specs/AGENTS.md).
- Implementation order, provider access and decision authority → [planning](planning/AGENTS.md).
- Origin and adoption of engineering practices → [Control Center](control_center/AGENTS.md).
- Interview and acceptance examples → [examples](examples/AGENTS.md).
- Why we changed the factory → [journal](journal/AGENTS.md). Record significant choices and surprises alongside the change.

Use `rg -n -F 'DR-2.1' docs specs` to find a clause and its examples. Keep existing IDs stable. Get agreement from the owner before changing an accepted promise, then update its contract and scenario before implementation.
