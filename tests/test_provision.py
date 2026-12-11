import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from factory.product_providers import ProvisionError, Vercel, marker
from factory.provision import Provisioner, _digest


class Hosting:
    def __init__(self):
        self.deployments = {}
        self.sends = 0
        self.status = "ready"
        self.lose_reply = False
        self.target = "staging"

    def project(self, company, project):
        return {"id": marker(company,project),"name":"sample","team":"test"}

    def store(self, project, store):
        return {"id":store,"status":"available"}

    def find_deployment(self, project, operation, target):
        return next((d for d in self.deployments.values() if d["meta"]["darkroomOperation"]==operation),None)

    def create(self, project, files, revision, op, target):
        self.sends += 1
        oid = str(self.sends)
        self.deployments[oid] = {"id":oid, "projectId":project["id"], "readyState":"READY",
                                "url":"demo.vercel.app","target":self.target if target=="preview" else "production",
                                "meta":{"darkroomRevision":revision,"darkroomOperation":op}}
        if self.lose_reply:
            self.lose_reply = False
            raise ProvisionError("Vercel response was unavailable.",provider="Vercel",code=503)
        return self.deployments[oid]

    def deployment(self, identity):
        return self.deployments[identity]

    def probe(self, url, revision):
        return self.status


class ProjectProvisionTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = sqlite3.connect(Path(self.tmp.name)/"db")
        self.addCleanup(self.db.close)
        self.scope=("company-a","project-a")
        self.env=patch.dict(os.environ, {"DARKROOM_PRODUCT_REPO_ROOT":self.tmp.name,"DARKROOM_LOCAL_GIT_PILOT":"/".join(self.scope),
                                       "DARKROOM_SUPABASE_BINDINGS":json.dumps({"company-a":{"project-a":"database-a"}})})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.host = Hosting()
        self.s = Provisioner(self.db,vercel=self.host)

    def setup_project(self):
        result=self.s.provision(*self.scope)
        self.assertEqual(result["setup_status"],"ready",result)
        return self.s.snapshot(*self.scope)

    def test_repeated_provision_returns_same_real_repository_and_versioned_roles(self):
        first=self.setup_project()
        self.setup_project()
        self.assertEqual(self.s.snapshot(*self.scope),first)
        for name in ("developer","pm","reviewer"):self.assertIn(f"roles/{name}.md",first["files"])
        self.assertIn("public/account/index.html",first["files"])
        self.assertIn("database/storage.sql",first["files"])
        self.assertEqual(len(list(Path(self.tmp.name).glob("*.git"))),1)
        self.assertEqual(self.s.status("company-b","project-a")["resources"],{})

    def test_commit_and_pr_retry_and_accept_specific_preview(self):
        first=self.setup_project()
        args=(*self.scope,"run-2",first["revision"],{"public/index.html":"<p>Changed</p>"},"Fix wording")
        change=self.s.submit(*args)
        self.assertIsNone(change["pr_url"])
        self.assertIn(first["revision"],change["review_ref"])
        self.assertEqual(self.s.submit(*args),change)
        self.assertEqual(self.s.snapshot(*self.scope)["revision"],first["revision"])
        before=change["revision"]
        self.s.preview(*self.scope,before)
        self.s.accept(*self.scope,before)
        self.assertEqual(self.s.snapshot(*self.scope)["files"]["public/index.html"],"<p>Changed</p>")
        self.assertEqual(self.s.snapshot(*self.scope,first["revision"]),first)

    def test_stale_branch_and_forbidden_paths_do_not_advance(self):
        first=self.setup_project()
        self.s.submit(*self.scope,"r",first["revision"],{"public/one.txt":"1"},"First")
        with self.assertRaises(ProvisionError):self.s.submit(*self.scope,"r",first["revision"],{"public/two.txt":"2"},"Racing edit")
        for path in ("public/../roles/pm.md","roles/pm.md",".github/workflows/leak.yml","public/.env","database/storage.sql"):
            with self.assertRaises(ProvisionError):self.s.submit(*self.scope,"r",first["revision"],{path:"x"},"Different edit")

    def test_lost_deploy_response_reconciles_one_receipt(self):
        snap=self.setup_project()
        self.host.lose_reply=True
        with self.assertRaises(ProvisionError):self.s.preview(*self.scope,snap["revision"])
        restarted = Provisioner(self.db,vercel=self.host)
        result=restarted.preview(*self.scope,snap["revision"])
        self.assertEqual((result["status"],self.host.sends),("ready",1))
        self.assertEqual(restarted.verify(*self.scope,snap["revision"]),result)

    def test_mismatched_revision_or_provider_target_blocks_acceptance(self):
        snap=self.setup_project()
        self.host.target="production"
        with self.assertRaises(ProvisionError):self.s.preview(*self.scope,snap["revision"])
        self.host.deployments["1"]["target"]="staging"
        self.host.status="revision_mismatch"
        self.assertEqual(self.s.verify(*self.scope,snap["revision"])["status"],"revision_mismatch")
        with self.assertRaises(ProvisionError):self.s.accept(*self.scope,snap["revision"])

    def test_budget_authority_and_cross_tenant_release_cannot_promote(self):
        snap=self.setup_project()
        self.s.preview(*self.scope,snap["revision"])
        with self.assertRaises(ProvisionError):self.s.release(*self.scope,snap["revision"],authorized_revision=snap["revision"],release_owner=False)
        with self.assertRaises(ProvisionError):self.s.release(*self.scope,snap["revision"],authorized_revision="different",release_owner="operator")
        with self.assertRaises(ProvisionError):self.s.verify("company-b",self.scope[1],snap["revision"])
        self.assertEqual(self.host.sends,1)

    def test_preview_explicitly_uses_nonproduction_provider_target(self):
        provider=Vercel("token","team")
        captured={}
        def send(path,method,body):captured.update(body);return {}
        provider.api=send
        provider.create({"name":"new","id":"prj_1"},{"public/index.html":"html","docs/private.md":"secret"},"a"*40,"op")
        self.assertEqual(captured["target"],"staging")
        self.assertEqual([e["file"] for e in captured["files"]],["index.html",".well-known/darkroom-revision.json"])

    def test_no_cross_tenant_supabase_binding(self):
        with patch.dict(os.environ, {"DARKROOM_SUPABASE_BINDINGS":'{"company-a":{"project-a":"shared"},"b":{"p":"shared"}}'}):
            result=self.s.provision(*self.scope)
            self.assertEqual(result["setup_status"],"pending")
            self.assertIn("cannot be shared",result["resources"]["supabase"]["detail"])


if __name__ == "__main__": unittest.main()
