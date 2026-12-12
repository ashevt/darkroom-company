# What can the native adapter replace?

We investigated whether to add an account switcher and another VM manager. The pinned Paperclip distribution already describes OpenAI subscription and API-key bindings for Codex. The upstream exe.dev plugin owns VM creation, SSH execution and release. The main unresolved questions are the grant boundary, metering and whether the target can run the selected toolchain.

## Evidence

- Ran eight upstream test files from `@paperclipai/adapter-codex-local@2026.1207.0` in a disposable home. All 144 tests passed, covering auth precedence, Codex homes, SSH, remote execution and runtime configuration. The initial standalone Vitest run failed to intercept the SSH transport. Inlining adapter-utils in Vitest 4.1.8 restored the upstream test doubles. These tests use fixtures.
- Called the published exe.dev plugin's configuration validator with synthetic inputs. It rejected missing authorization and a conflicting source VM plus setup script. It accepted a disposable configuration and warned about SSH. A validated config provides no evidence that a VM was started or cleaned up.
- Used the native Codex adapter's skill injection function with the [Vercel distribution](https://github.com/vercel-labs/agent-skills/tree/18e8440f8e9eebe072fe1617bf19af957e942a97/skills) and two fresh skill directories. Each exposed only its selected package. Read back the React parallelization rule and the design guidelines reference. The latter matched the upstream checksum. No model executed the skills.
- The [workspace scenario](../specs/workspace.feature) failed when both configurations exported static files. After adding the explicit server switch it passed. In a temporary checkout we installed the locked dependencies offline, added a test-only POST handler, built and started Next.js on loopback, and sent requests from Chromium at 390 and 1280 pixels. Input 1251 returned HTTP 200 with half 625 and remainder 1. A negative value returned HTTP 400. The trial route is outside the product starter. Default static export and seed checks passed at four widths.
- The active Paperclip service was private with the scheduler disabled. The current gVisor worker passed its two separate browser regressions. Those checks cover existing published static behavior.

The [pilot plan](../planning/native-codex.md) separates this evidence from real login, VM lifecycle, cross-company tests and server deployment. No subscription was connected, no new VM was provisioned and no hosted role was changed.
