-- #454/#464: Restrict anonymous visibility of exact provider-withdrawn late backfills.
-- Telegram and Discord original/customer-facing messages were deleted and
-- linked source approval manifests retracted these IDs. Preserve internal
-- historical source/accounting rows and all other legitimate losses.
-- The existing security-invoker public views inherit this RLS rule.
DO $preflight$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
    WHERE n.nspname='public' AND c.relname='signals'
      AND c.relkind='r' AND c.relrowsecurity
  ) OR NOT EXISTS (
    SELECT 1 FROM pg_policies
    WHERE schemaname='public' AND tablename='signals'
      AND policyname='public can read delayed or terminal signals'
      AND permissive='PERMISSIVE' AND cmd='SELECT' AND 'anon'=ANY(roles)
  ) THEN
    RAISE EXCEPTION 'Curren public RLS baseline changed; refuse withdrawal migration';
  END IF;
END $preflight$;

CREATE POLICY "withdrawn historical customer alerts hidden from anon"
ON public.signals AS RESTRICTIVE
FOR SELECT TO anon
USING (
  id <> ALL (ARRAY[
    'sig_4da0306eb63091484e63e75c',
    'sig_594ea628378c090e519735e1',
    'sig_cc5d7cd6c44bc0820b43abd0'
  ]::text[])
);

COMMENT ON POLICY "withdrawn historical customer alerts hidden from anon" ON public.signals
IS 'sangtrx/sang-workspace#454/#464: exact three provider-deleted late backfills. No source, private ledger or trading mutation. Retain all other losses.';
