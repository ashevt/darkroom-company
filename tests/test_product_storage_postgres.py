"""Optional real PostgreSQL check of the shipped Supabase Storage policies.

DARKROOM_TEST_PG_BIN must point to a PostgreSQL bin directory. This starts an
isolated cluster with Unix sockets only and never connects to an existing DB.
"""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from factory.product_database import SQL, VERIFY

try:
    import psycopg
except ImportError:
    psycopg = None


@unittest.skipUnless(
    os.environ.get("DARKROOM_TEST_PG_BIN") and psycopg,
    "Install psycopg and supply PostgreSQL binaries for the isolated RLS proof.",
)
class StoragePolicyTest(unittest.TestCase):
    def test_owner_reuses_files_while_other_and_anon_cannot_read_or_write(self):
        binaries = Path(os.environ["DARKROOM_TEST_PG_BIN"])
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            data = root / "data"
            subprocess.run(
                [
                    binaries / "initdb",
                    "-D",
                    data,
                    "--username=postgres",
                    "--auth=trust",
                    "--no-locale",
                    "--encoding=UTF8",
                ],
                check=True,
                capture_output=True,
                timeout=40,
            )
            subprocess.run(
                [
                    binaries / "pg_ctl",
                    "-D",
                    data,
                    "-l",
                    root / "pg.log",
                    "-o",
                    f"-k {root} -c listen_addresses='' -p 55323",
                    "-w",
                    "start",
                ],
                check=True,
                capture_output=True,
                timeout=40,
            )
            try:
                with psycopg.connect(
                    host=str(root),
                    port=55323,
                    dbname="postgres",
                    user="postgres",
                    autocommit=True,
                ) as db:
                    db.execute(
                        """
                    CREATE ROLE authenticated; CREATE ROLE anon;
                    CREATE SCHEMA auth; CREATE SCHEMA storage;
                    CREATE FUNCTION auth.uid() RETURNS uuid LANGUAGE sql STABLE AS $$ SELECT nullif(current_setting('test.uid', true),'')::uuid $$;
                    CREATE FUNCTION storage.foldername(text) RETURNS text[] LANGUAGE sql IMMUTABLE AS $$ SELECT string_to_array($1,'/') $$;
                    CREATE TABLE storage.buckets (id text PRIMARY KEY,name text,public boolean,file_size_limit bigint);
                    CREATE TABLE storage.objects (bucket_id text,name text);
                    ALTER TABLE storage.objects ENABLE ROW LEVEL SECURITY;
                    GRANT USAGE ON SCHEMA storage,auth TO authenticated,anon;
                    GRANT SELECT,INSERT ON storage.objects TO authenticated,anon;
                    -- Deliberately broad existing grant makes this a meaningful isolation test.
                    CREATE POLICY legacy_access ON storage.objects FOR ALL TO PUBLIC USING (true) WITH CHECK (true);
                    """,
                        prepare=False,
                    )
                    for _ in range(2):
                        with db.transaction():
                            db.execute(SQL.read_text(), prepare=False)
                            self.assertTrue(db.execute(VERIFY).fetchone()[0])
                    a, b = (
                        "11111111-1111-1111-1111-111111111111",
                        "22222222-2222-2222-2222-222222222222",
                    )

                    def identity(role, uid):
                        db.execute("RESET ROLE")
                        db.execute("SELECT set_config('test.uid',%s,false)", (uid,))
                        db.execute("SET ROLE " + role)

                    identity("authenticated", a)
                    db.execute(
                        "INSERT INTO storage.objects VALUES ('user-documents',%s)",
                        (a + "/form.txt",),
                    )
                    identity("authenticated", b)
                    self.assertEqual(db.execute("SELECT * FROM storage.objects").fetchall(), [])
                    with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                        db.execute(
                            "INSERT INTO storage.objects VALUES ('user-documents',%s)",
                            (a + "/forged.txt",),
                        )
                    identity("anon", "")
                    self.assertEqual(db.execute("SELECT * FROM storage.objects").fetchall(), [])
                    identity("authenticated", a)
                    self.assertEqual(
                        db.execute("SELECT name FROM storage.objects").fetchall(),
                        [(a + "/form.txt",)],
                    )
            finally:
                subprocess.run(
                    [binaries / "pg_ctl", "-D", data, "-m", "immediate", "-w", "stop"],
                    check=True,
                    capture_output=True,
                    timeout=30,
                )
