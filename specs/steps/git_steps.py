"""Exercise a real Git transport with no network or shared working tree."""

import subprocess

from . import given, then, when


def git(cwd, *args):
    return subprocess.run(
        ["git", "-c", "user.name=Developer", "-c", "user.email=dev@example.org", *args],
        cwd=cwd,
        check=True,
        capture_output=True,
    ).stdout


def commit(w, title):
    git(w.dev, "add", ".")
    git(w.dev, "commit", "-m", title)
    return git(w.dev, "rev-parse", "HEAD").decode().strip()


def refs(w):
    return git(w.area, "ls-remote", w.remote)


@given(
    "a developer has bundled a new example and a fix with a matching independent review"
)
def isolated_candidate(w):
    w.dev = w.area / "developer"
    w.remote = (w.area / "origin").as_uri()
    git(w.area, "init", "--bare", "-b", "main", "origin")
    git(w.area, "init", "-b", "main", "developer")
    w.app = w.dev / "apps/example"
    (w.app / "specs").mkdir(parents=True)
    (w.app / "index.js").write_text("module.exports = 0")
    w.base = commit(w, "base")
    git(w.dev, "push", w.remote, "main")
    w.check = w.app / "specs/first.test.js"
    w.check.write_text("require('assert').equal(require('../index'), 1)")
    w.red = commit(w, "example")
    (w.app / "index.js").write_text("module.exports = 1")
    w.tip = commit(w, "implementation")
    w.branch = "paperclip/test-1"
    w.mismatch = False


@given("the delivery has (.*)", pattern=True)
def invalid(w, defect):
    if defect == "a conflicting branch":
        git(w.dev, "push", w.remote, f"{w.base}:refs/heads/{w.branch}")
    elif defect == "a different verdict":
        w.mismatch = True
    else:
        git(w.dev, "reset", "--soft", w.red)
        if defect == "a changed test":
            w.check.write_text("true")
        else:
            assert defect == "an out-of-scope file"
            (w.dev / "sibling").write_text("other project")
        w.tip = commit(w, "changed implementation")


@when("the authorized preview delivery is attempted")
@when("the authorized preview delivery is retried")
def publish_twice(w):
    from factory.git_preview import DeliveryError, publish

    w.before = refs(w)
    payload = git(w.dev, "bundle", "create", "-", w.base + "..HEAD")
    for _ in range(2):
        try:
            publish(
                w.remote,
                "main",
                w.base,
                "apps/example",
                w.branch,
                payload,
                (w.red, w.tip),
                (w.red, w.base if w.mismatch else w.tip),
            )
        except DeliveryError:
            w.stopped = True


@then("the preview points to the reviewed commit and the default branch is unchanged")
def verified(w):
    assert not getattr(w, "stopped", False)
    assert refs(w) == w.before + f"{w.tip}\trefs/heads/{w.branch}\n".encode()


@then("no remote reference changes")
def unchanged(w):
    assert w.stopped and refs(w) == w.before


@given("a protected Git integration blocked the reviewed commit for an unmapped author")
def blocked_author(w):
    w.provider_fixture = True
    w.preview_cfg = dict(
        repository="one/demo", directory="apps/site", vercelProject="prj_A"
    )
    w.preview_receipt = dict(branch="paperclip/task", commit="a" * 40)
    w.requests = []
    w.builds = ["dpl_blocked"]


@when("the pinned preview is requested twice")
def request_preview_twice(w):
    from factory.vercel_preview import protected_preview

    class Provider:
        team = "team"

        def api(self, path, method="GET", body=None, **query):
            if path == "/v9/projects/prj_A":
                return dict(
                    id="prj_A",
                    name="demo",
                    accountId=self.team,
                    rootDirectory="apps/site",
                    ssoProtection={"deploymentType": "all_except_custom_domains"},
                    link=dict(
                        type="github",
                        repoId=1,
                        org="one",
                        repo="demo",
                        productionBranch="main",
                    ),
                )
            if path == "/v9/projects/prj_A/env":
                return {"envs": []}
            if path == "/v6/deployments":
                return {"deployments": [dict(build(uid), uid=uid) for uid in w.builds]}
            if method == "POST" and path == "/v13/deployments":
                w.requests.append(body)
                w.builds.insert(0, "dpl_ok")
                return build("dpl_ok")
            assert path == "/v13/deployments/" + w.builds[0]
            return build(w.builds[0])

    def build(uid):
        return dict(
            id=uid,
            projectId="prj_A",
            target=None,
            url="site.vercel.app",
            readyState="READY" if uid == "dpl_ok" else "BLOCKED",
            readyStateReason="The deployment was blocked because Vercel couldn’t find a Git account for the commit author.",
            meta=dict(
                githubRepoId="1",
                githubCommitRef="paperclip/task",
                githubCommitSha="a" * 40,
            ),
        )

    w.urls = [
        protected_preview(Provider(), w.preview_cfg, w.preview_receipt)
        for _ in range(2)
    ]


@then(
    "Vercel receives one preview request for the same branch and SHA and returns one verified URL"
)
def confirm_preview(w):
    assert w.requests == [
        dict(
            name="demo",
            project="prj_A",
            gitSource=dict(type="github", repoId=1, ref="paperclip/task", sha="a" * 40),
        )
    ]
    assert w.urls == ["https://site.vercel.app"] * 2
