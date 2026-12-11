"""Install the reviewed factory storage contract in the explicitly bound product database."""

import hashlib
import re
import urllib.parse
from pathlib import Path

from .product_providers import ProvisionError, request

SQL = Path(__file__).resolve().parents[1] / "templates/product/database/storage.sql"
VERIFY = """SELECT EXISTS (
    SELECT 1 FROM storage.buckets WHERE id='user-documents' AND public=false AND file_size_limit=5242880
  ) AND (SELECT relrowsecurity FROM pg_class WHERE oid='storage.objects'::regclass)
  AND (SELECT count(*)=3 FROM pg_policies
    WHERE schemaname='storage' AND tablename='objects'
      AND ((policyname='Darkroom user-documents boundary' AND permissive='RESTRICTIVE' AND cmd='ALL')
        OR (policyname='Darkroom read own product files' AND cmd='SELECT' AND permissive='PERMISSIVE' AND roles=ARRAY['authenticated']::name[])
        OR (policyname='Darkroom write own product files' AND cmd='INSERT' AND permissive='PERMISSIVE' AND roles=ARRAY['authenticated']::name[]))
  ) AS ready"""


def checked_ref(project_ref, public_url):
    if not isinstance(project_ref, str) or not re.fullmatch(
        "[a-z0-9]{20}", project_ref
    ):
        raise ProvisionError(
            "Unsupported Supabase project reference.", provider="Supabase"
        )
    if public_url != f"https://{project_ref}.supabase.co":
        raise ProvisionError(
            "The auth origin does not match the dedicated database.",
            provider="Supabase",
        )
    return project_ref


def safe_dsn(project_ref, dsn):
    """Allow only the assigned Supabase database. Do not accept arbitrary libpq options."""
    try:
        url = urllib.parse.urlsplit(dsn)
        host = url.hostname or ""
        user = urllib.parse.unquote(url.username or "")
        password = urllib.parse.unquote(url.password or "")
        if (
            url.scheme not in ("postgres", "postgresql")
            or not password
            or url.path != "/postgres"
            or url.port not in (None, 5432)
        ):
            raise ValueError()
        if not (
            (host == "db." + project_ref + ".supabase.co" and user == "postgres")
            or (
                re.fullmatch(r"[a-z0-9-]+\.pooler\.supabase\.com", host)
                and user == "postgres." + project_ref
            )
        ):
            raise ValueError()
        return dict(
            host=host,
            port=5432,
            dbname="postgres",
            user=user,
            password=password,
            sslmode="verify-full",
            sslrootcert=str(
                SQL.parents[3] / "deploy/vercel/storage/supabase-root-2021.crt"
            ),
            connect_timeout=6,
        )
    except (TypeError, ValueError):
        raise ProvisionError(
            "The database connection does not identify this product.",
            provider="Supabase",
        ) from None


def install(
    project_ref, public_url, *, management_token=None, dsn=None, connector=None
):
    checked_ref(project_ref, public_url)
    migration = SQL.read_text()
    if management_token:
        endpoint = f"https://api.supabase.com/v1/projects/{project_ref}/database/query"
        headers = {"Authorization": "Bearer " + management_token}
        # The fixed factory asset is the only SQL ever accepted by this path.
        request(
            "Supabase",
            endpoint,
            "POST",
            {"query": "BEGIN;\n" + migration + "\nCOMMIT;"},
            headers,
        )
        status = request(
            "Supabase", endpoint, "POST", {"query": VERIFY, "read_only": True}, headers
        )
        ready = (
            isinstance(status, list)
            and len(status) == 1
            and status[0].get("ready") is True
        )
    else:
        params = safe_dsn(project_ref, dsn or "")
        if connector is None:
            try:
                import psycopg
            except ImportError:
                raise ProvisionError(
                    "Install the optional product database driver or bind a Supabase management grant.",
                    provider="Supabase",
                ) from None
            connector = psycopg.connect
        try:
            with connector(**params) as connection:
                connection.execute(migration, prepare=False)
                ready = connection.execute(VERIFY).fetchone()[0] is True
                if not ready:
                    raise ProvisionError(
                        "Storage policy verification failed.", provider="Supabase"
                    )
        except ProvisionError:
            raise
        except Exception:
            # DB drivers include connection details in some errors.
            raise ProvisionError(
                "The product database did not confirm its storage policy. Verify network access and database authorization.",
                provider="Supabase",
                code=503,
            ) from None
    if not ready:
        raise ProvisionError(
            "The private bucket and storage policies could not be verified.",
            provider="Supabase",
        )
    return {
        "status": "ready",
        "project_ref": project_ref,
        "bucket": "user-documents",
        "schema_sha256": hashlib.sha256(migration.encode()).hexdigest(),
    }


def google_settings(project_ref, public_config):
    checked_ref(project_ref, public_config.get("url", ""))
    info = request(
        "Supabase Auth",
        public_config["url"] + "/auth/v1/settings",
        headers={"apikey": public_config["publishableKey"]},
    )
    return {
        "provider": "google",
        "enabled": info.get("external", {}).get("google") is True,
        "interactive_session": "unverified",
    }
