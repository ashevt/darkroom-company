-- Infrastructure-owned. Apply inside one transaction on the project's dedicated database.
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '15s';
SELECT pg_advisory_xact_lock(hashtext('darkroom/private-product-storage/v1'));

DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_class WHERE oid='storage.objects'::regclass AND relrowsecurity)
  THEN RAISE EXCEPTION 'Product storage RLS is disabled'; END IF;
  IF EXISTS (SELECT 1 FROM storage.buckets WHERE id='user-documents' AND (public OR file_size_limit IS DISTINCT FROM 5242880))
  THEN RAISE EXCEPTION 'Conflicting pre-existing user-documents bucket'; END IF;
END $$;

INSERT INTO storage.buckets (id,name,public,file_size_limit)
VALUES ('user-documents','user-documents',false,5242880)
ON CONFLICT (id) DO NOTHING;

-- Existing permissive policies combine with OR. A restrictive boundary prevents an
-- unrelated grant from exposing this bucket across users. It leaves other buckets alone.
DROP POLICY IF EXISTS "Darkroom user-documents boundary" ON storage.objects;
CREATE POLICY "Darkroom user-documents boundary" ON storage.objects
AS RESTRICTIVE FOR ALL TO PUBLIC
USING (bucket_id <> 'user-documents' OR (storage.foldername(name))[1] = (SELECT auth.uid())::text)
WITH CHECK (bucket_id <> 'user-documents' OR (storage.foldername(name))[1] = (SELECT auth.uid())::text);

DROP POLICY IF EXISTS "Darkroom read own product files" ON storage.objects;
CREATE POLICY "Darkroom read own product files" ON storage.objects
FOR SELECT TO authenticated USING (bucket_id='user-documents' AND (storage.foldername(name))[1] = (SELECT auth.uid())::text);

DROP POLICY IF EXISTS "Darkroom write own product files" ON storage.objects;
CREATE POLICY "Darkroom write own product files" ON storage.objects
FOR INSERT TO authenticated WITH CHECK (bucket_id='user-documents' AND (storage.foldername(name))[1] = (SELECT auth.uid())::text);
