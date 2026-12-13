import unittest
from unittest.mock import MagicMock, patch

from factory import product_database as pd
from factory.product_providers import ProvisionError, Vercel

REF = "a" * 20
ORIGIN = "https://" + REF + ".supabase.co"


class ProductDataTest(unittest.TestCase):
    def test_only_exact_scoped_database_can_be_reached(self):
        dsn = "postgresql://postgres." + REF + ":test@region.pooler.supabase.com/postgres?sslmode=disable"
        self.assertEqual(pd.safe_dsn(REF, dsn)["sslmode"], "verify-full")
        for bad in (
            dsn.replace(REF, "b" * 20),
            dsn.replace("pooler.supabase.com", "invalid.example"),
            dsn.replace("/postgres?", ":1234/postgres?"),
        ):
            with self.assertRaises(ProvisionError):
                pd.safe_dsn(REF, bad)
        with self.assertRaises(ProvisionError):
            pd.checked_ref(REF, ORIGIN + "/")

    def test_manager_runs_fixed_migration_on_one_ref_and_checks_private_bucket(self):
        with patch.object(pd, "request", side_effect=[[], [{"ready": True}]]) as api:
            self.assertEqual(
                pd.install(REF, ORIGIN, management_token="test")["bucket"],
                "user-documents",
            )
        self.assertEqual(len(api.call_args_list), 2)
        self.assertEqual(
            api.call_args_list[0].args[1],
            "https://api.supabase.com/v1/projects/" + REF + "/database/query",
        )
        self.assertIn("AS RESTRICTIVE", api.call_args_list[0].args[3]["query"])
        with patch.object(pd, "request", side_effect=[[], [{"ready": False}]]):
            with self.assertRaises(ProvisionError):
                pd.install(REF, ORIGIN, management_token="test")

    def test_public_config_reads_only_variables_from_the_bound_store(self):
        provider = Vercel("secret", "team")
        names = [
            "NEXT_PUBLIC_SUPABASE_URL",
            "NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY",
            "POSTGRES_URL_NON_POOLING",
            "NEXT_PUBLIC_SUPABASE_URL",
        ]
        data = [
            {
                "key": k,
                "id": str(i),
                "target": ["preview"],
                "contentHint": {"storeId": "store_a" if i < 3 else "store_b"},
            }
            for i, k in enumerate(names)
        ]
        provider.api = MagicMock(
            side_effect=[
                {"envs": data},
                {"value": ORIGIN},
                {"value": "sb_publishable_test"},
            ]
        )
        config = provider.public_product_config({"id": "p", "store_id": "store_a"})
        self.assertEqual(config, {"url": ORIGIN, "publishableKey": "sb_publishable_test"})
        self.assertEqual(provider.api.call_count, 3)

    def test_free_marketplace_grant_has_no_paid_or_prepayment_fields(self):
        v = Vercel("test", "team")
        plan = dict(id="free", scope="installation", paymentMethodRequired=False)
        install = dict(id="icfg_ab", teamId="team", slug="supabase",
                       billingPlan=plan, vendorBillingPlan=plan)
        v.api = MagicMock(side_effect=[[install], {"store": {"id": "store_test"}}])
        grant = {
            "installation_id": "icfg_ab",
            "product_id": "iap_cd",
            "max_monthly_cents": 0,
        }
        v.free_product_store({"id": "prj_a", "name": "darkroom-ex"}, grant)
        body = v.api.call_args.args[2]
        self.assertEqual(
            set(body),
            {
                "name",
                "integrationConfigurationId",
                "integrationProductIdOrSlug",
                "externalId",
                "source",
            },
        )
        for changes in (
            dict(teamId="foreign"), dict(slug="other"), dict(billingPlan=None),
            dict(billingPlan=dict(plan, id="pro")), dict(vendorBillingPlan={"id": "pro"}),
            dict(billingPlan=dict(plan, paymentMethodRequired=True)),
        ):
            v.api = MagicMock(return_value=[dict(install, **changes)])
            with self.assertRaises(ProvisionError):
                v.free_product_store({"id": "p", "name": "n"}, grant)
            v.api.assert_called_once_with("/v2/integrations/configurations", view="account")
        for bad in (
            {**grant, "billingPlanId": "paid"},
            {**grant, "max_monthly_cents": 1},
        ):
            with self.assertRaises(ProvisionError):
                v.free_product_store({"id": "p", "name": "n"}, bad)
