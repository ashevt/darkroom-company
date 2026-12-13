import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from deploy.paperclip import compat


class PinnedSandbox(unittest.TestCase):
    def test_repeat_install_and_reject_unexpected_versions_before_changes(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            packages = root / "node_modules/@paperclipai"
            utils = packages / "adapter-utils"
            adapter = packages / "adapter-codex-local"
            paths = utils / "dist/local-process-sandbox.js"
            execute = adapter / "dist/server/execute.js"
            for file in (paths, execute):
                file.parent.mkdir(parents=True)
            original = compat.PREFIX + '    "/bin",\n    "/sbin",\n    "/usr",\n]'
            original += "\n" + compat.CONNECT + "\n});"
            paths.write_text(original)
            execute.write_text(compat.ORIGINAL)
            version = '{"version":"2026.1207.0"}'
            (utils / "package.json").write_text(version)
            (adapter / "package.json").write_text('{"version":"other"}')
            with self.assertRaises(RuntimeError):
                compat.apply(root)
            self.assertEqual(paths.read_text(), original)
            (adapter / "package.json").write_text(version)
            compat.apply(root)
            compat.apply(root)
            self.assertEqual(execute.read_text(), compat.SCOPED)
            self.assertEqual(paths.read_text().count(compat.GUARDED), 1)

            script = """
const { EventEmitter } = require('node:events');
const { Socket } = require('node:net');
const assert = require('node:assert/strict');
const server = new EventEmitter();
""" + paths.read_text().split("]\n", 1)[1] + """
const first = new Socket(), other = new Socket();
for (const socket of [first, other]) server.emit("connect", {}, socket);
first.emit("error", Object.assign(new Error("write EPIPE"), { code: "EPIPE" }));
assert.ok(first.destroyed);
assert.ok(!other.destroyed);
other.destroy();
"""
            subprocess.run(["node", "-e", script], check=True)
            self.assertLess(
                paths.read_text().index("/usr"), paths.read_text().index("/bin")
            )

    @unittest.skipUnless(shutil.which("node"), "requires Node")
    def test_only_selected_skill_and_current_grant_are_mounted(self):
        source = (
            """
const path = require("node:path"), os = require("node:os"), assert = require("node:assert/strict")
const effectiveCodexHome = "/run/role"
const desiredSkillNames = ["chosen"]
const codexSkillEntries = [{key:"chosen", source:"/trusted/a"}, {key:"other", source:"/private/b"}]
const agent = {companyId:"studio"}
const home = path.join(os.tmpdir(), "paperclip-ai-studio-mygrant-abc123", "provider")
function paths(method, grantId, skillSourceHome=home, runtimeCredentialHome=home) {
  const config = {managedAiConnection: {method, grantId}}
  return ({"""
            + compat.SCOPED
            + """}).managedPaths
}
const ordinary = [{path: effectiveCodexHome,access:"rw"}, {path:"/trusted/a",access:"ro"}]
assert.deepEqual(paths("subscription","mygrant"), [...ordinary,{path:path.join(home,"auth.json"),access:"ro"}])
assert.deepEqual(paths("subscription","other"), ordinary)
assert.deepEqual(paths("subscription","mygrant",home,"/other"), ordinary)
assert.deepEqual(paths("api_key","mygrant"), ordinary)
agent.companyId = "lab"
assert.deepEqual(paths("subscription","mygrant"), ordinary)
"""
        )
        subprocess.run(["node", "-e", source], check=True)


class StudioSettings(unittest.TestCase):
    def test_native_subscription_keeps_outer_and_inner_sandboxes(self):
        from factory.paperclip_codex import profile

        project = "55bc4a48-007e-458a-9001-7f9022257231"
        p = profile(project, "pm", "subscription")
        self.assertEqual(p["model"], "gpt-6.3-astra")
        self.assertEqual(profile(project, "pm")["model"], "gpt-6.3-astra")
        designer = profile(project, "designer", "subscription")
        self.assertEqual(designer["model"], "gpt-6.3-astra")
        self.assertEqual(designer["modelReasoningEffort"], "medium")
        self.assertEqual(designer["command"], p["command"])
        self.assertEqual(designer["networkAllowlist"], p["networkAllowlist"])
        self.assertEqual(
            profile(project, "developer", "subscription")["model"], "gpt-6.2-sol"
        )
        self.assertEqual(p["filesystemScope"], "workspace")
        self.assertEqual(p["networkScope"], "allowlist")
        self.assertFalse(p["dangerouslyBypassApprovalsAndSandbox"])
        self.assertEqual(p["env"]["TMPDIR"], "/tmp")
        self.assertFalse(p["env"].get("http_proxy"))
        self.assertTrue(p["command"].endswith("/bin/codex"))
        self.assertFalse(set(p) & {"args", "extraArgs"})
