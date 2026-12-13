"""Pinned Paperclip Linux workspace fixes. Re-evaluate on every upgrade."""

import json
import sys
from pathlib import Path

# Upstream 716610ca (#23018). On usr-merged Linux, /bin is a symlink.
PREFIX = "const SYSTEM_READ_PATHS = [\n"
# Selected skills from upstream aafa46bd's Codex adapter. The temporary
# subscription source is a local fix. Use the server's per-run selection,
# never resolve a target from the agent-writable skill or credential links.
ORIGINAL = 'managedPaths: [{ path: effectiveCodexHome, access: "rw" }],'
SCOPED = """managedPaths: [
                        { path: effectiveCodexHome, access: "rw" },
                        ...codexSkillEntries.filter(entry => desiredSkillNames.includes(entry.key))
                            .map(entry => ({ path: entry.source, access: "ro" })),
                        ...(config.managedAiConnection?.method === "subscription"
                            && skillSourceHome && skillSourceHome === runtimeCredentialHome
                            && path.dirname(path.dirname(skillSourceHome)) === os.tmpdir()
                            && path.basename(skillSourceHome) === "provider"
                            && path.basename(path.dirname(skillSourceHome)).startsWith(
                                `paperclip-ai-${agent.companyId}-${config.managedAiConnection.grantId}-`)
                            ? [{ path: path.join(skillSourceHome, "auth.json"), access: "ro" }] : []),
                    ],"""


# CONNECT transfers ownership of the socket from HTTP to the proxy. A
# disconnected client can emit EPIPE after pipe() detaches its own handler.
CONNECT = 'server.on("connect", (request, clientSocket, head) => {'
GUARDED = CONNECT + '\n        clientSocket.on("error", () => clientSocket.destroy());'


def apply(folder):
    updates = {}
    for name, file, before, after in (
        (
            "adapter-utils",
            "local-process-sandbox.js",
            PREFIX + '    "/bin",\n    "/sbin",\n    "/usr",',
            PREFIX + '    "/usr",\n    "/bin",\n    "/sbin",',
        ),
        ("adapter-utils", "local-process-sandbox.js", CONNECT, GUARDED),
        ("adapter-codex-local", "server/execute.js", ORIGINAL, SCOPED),
    ):
        module = folder / "node_modules/@paperclipai" / name
        if (
            json.loads((module / "package.json").read_text())["version"]
            != "2026.1207.0"
        ):
            raise RuntimeError("Recheck sandbox compatibility before upgrading")
        source = module / "dist" / file
        original = updates.get(source) or source.read_text()
        if original.count(after) == 1 and before not in original.replace(after, ""):
            continue
        if original.count(before) != 1 or after in original:
            raise RuntimeError("Unexpected sandbox layout")
        updates[source] = original.replace(before, after)
    for source, content in updates.items():
        temporary = source.with_suffix(".js.tmp")
        temporary.write_text(content)
        temporary.chmod(0o644)
        temporary.replace(source)


if __name__ == "__main__":
    apply(Path(sys.argv[1]))
