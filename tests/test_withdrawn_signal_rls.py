"""Fail-closed source contract for the public RLS withdrawal hotfix (#464)."""
import re
import unittest
from pathlib import Path

from curren.store import WITHDRAWN_CUSTOMER_ALERT_IDS

ROOT = Path(__file__).resolve().parents[1]
SQL = (ROOT / "supabase/migrations/20261229110916_withdrawn_customer_alerts_rls.sql").read_text()
WITHDRAWN = {
    "sig_4da0306eb63091484e63e75c",
    "sig_594ea628378c090e519735e1",
    "sig_cc5d7cd6c44bc0820b43abd0",
}

class WithdrawnSignalRlsTests(unittest.TestCase):
    def test_exact_withdrawn_ids_no_other_admission_change(self):
        self.assertEqual(set(re.findall(r"sig_[0-9a-f]{24}", SQL)), WITHDRAWN)
        self.assertEqual(len(WITHDRAWN), 3)
        self.assertEqual(set(WITHDRAWN_CUSTOMER_ALERT_IDS), WITHDRAWN)
        self.assertIn("ON public.signals AS RESTRICTIVE", SQL)
        self.assertIn("FOR SELECT TO anon", SQL)
        self.assertIn("id <> ALL", SQL)
        self.assertIn("public can read delayed or terminal signals", SQL)
        self.assertIn("c.relrowsecurity", SQL)
        self.assertNotRegex(SQL.lower(), r"\b(?:truncate|drop table|delete from|update public\.signals|grant|revoke)\b")
    def test_source_preserves_private_ledger_and_permissive_policy(self):
        self.assertEqual(SQL.count("CREATE POLICY "), 1)
        self.assertNotIn("ALTER POLICY", SQL)
        self.assertNotIn("ALTER TABLE", SQL)
        self.assertNotIn("TO service_role", SQL)
        self.assertNotIn("TO authenticated", SQL)

if __name__ == "__main__":
    unittest.main()
