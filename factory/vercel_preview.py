"""Follow one authorized Git branch to a protected Vercel Preview."""

import re
import time

from .git_preview import DeliveryError, require

AUTHOR_BLOCK = "The deployment was blocked because Vercel couldn’t find a Git account for the commit author."


def project_for(client, cfg, branch):
    pid = cfg["vercelProject"]
    require(re.fullmatch(r"prj_[A-Za-z0-9]+", pid), "Pin a Vercel project ID")
    path = "/v9/projects/" + pid
    project = client.api(path)
    link = project.get("link") or {}
    require(
        project["id"] == pid
        and project["accountId"] == client.team
        and project["rootDirectory"] == cfg["directory"]
        and link.get("type") == "github"
        and link.get("repoId")
        and f"{link['org']}/{link['repo']}" == cfg["repository"]
        and link.get("productionBranch")
        and link["productionBranch"] != branch
        and (project.get("ssoProtection") or {}).get("deploymentType")
        in {"all_except_custom_domains", "all", "preview"}
        and not project.get("env")
        and client.api(path + "/env").get("envs") == [],
        "Expected a protected, empty-environment Vercel project linked to this application",
    )
    return project


def protected_preview(client, cfg, receipt, timeout=240):
    """Reuse native Git builds. Only retry a known author mismatch, once, via gitSource."""
    tip, branch = receipt["commit"], receipt["branch"]
    project = project_for(client, cfg, branch)
    pid, repo = project["id"], project["link"]["repoId"]

    def matches(row):
        meta = row.get("meta") or {}
        return (
            row.get("projectId") == pid
            and "target" in row
            and row["target"] in (None, "preview")
            and meta.get("githubRepoId") == str(repo)
            and meta.get("githubCommitRef") == branch
            and meta.get("githubCommitSha") == tip
        )

    deadline = time.monotonic() + timeout
    uid = None
    retried = False
    while True:
        if not uid:
            rows = client.api(
                "/v6/deployments",
                projectId=pid,
                limit=20,
                **{"meta-githubCommitSha": tip},
            )["deployments"]
            # The latest matching deployment owns the result, even on build failure.
            uid = next((r["uid"] for r in rows if matches(r)), None)
        if uid:
            require(re.fullmatch(r"dpl_[a-zA-Z0-9]+", uid), "Invalid deployment ID")
            row = client.api("/v13/deployments/" + uid)
            require(
                row["id"] == uid and matches(row), "Vercel preview identity mismatch"
            )
            state = row["readyState"]
            if state == "READY":
                require(
                    re.fullmatch(r"[a-z0-9-]+\.vercel\.app", row["url"]),
                    "Invalid preview host",
                )
                return "https://" + row["url"]
            if (
                state == "BLOCKED"
                and row.get("readyStateReason") == AUTHOR_BLOCK
                and not retried
            ):
                retried = True
                result = client.api(
                    "/v13/deployments",
                    "POST",
                    {
                        "name": project["name"],
                        "project": pid,
                        "gitSource": dict(
                            type="github", repoId=repo, ref=branch, sha=tip
                        ),
                    },
                )
                uid = result["id"]
                continue
            require(
                state in {"QUEUED", "INITIALIZING", "BUILDING", "PENDING"},
                "Preview stopped. Inspect the deployment in Vercel.",
            )
        if time.monotonic() >= deadline:
            raise DeliveryError(
                "No ready Vercel preview yet. Retry with the same grant."
            )
        time.sleep(5)
