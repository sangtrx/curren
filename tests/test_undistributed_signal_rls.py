"""Exact receiver visibility parity for the dated historical correction."""
import hashlib
import re
from pathlib import Path

from curren.store import CUSTOMER_HIDDEN_IDS, UNDISTRIBUTED_CUSTOMER_ALERT_IDS, WITHDRAWN_CUSTOMER_ALERT_IDS

ROOT = Path(__file__).resolve().parents[1]
SQL = (ROOT / "supabase/migrations/20261230182634_undistributed_customer_alerts_rls.sql").read_text()


def test_exact_historical_correction():
    ids = tuple(sorted(UNDISTRIBUTED_CUSTOMER_ALERT_IDS))
    assert len(ids) == len(set(ids)) == 117
    assert hashlib.sha256("\n".join(ids).encode()).hexdigest() == "5e3d53c091c45411a8555779565f5f8312ece3119e04f71b60f4e32c182a935d"
    assert set(re.findall(r"sig_[0-9a-f]{24}", SQL)) == set(ids)
    assert not set(ids) & set(WITHDRAWN_CUSTOMER_ALERT_IDS)
    assert len(set(CUSTOMER_HIDDEN_IDS)) == 120
    assert "ON public.signals AS RESTRICTIVE" in SQL
    assert "FOR SELECT TO anon" in SQL
    assert "id <> ALL" in SQL
    assert "withdrawn historical customer alerts hidden from anon" in SQL
    assert SQL.count("CREATE POLICY ") == 1
    assert not re.search(r"\b(?:DELETE FROM|TRUNCATE|DROP TABLE|UPDATE public\.signals|GRANT|REVOKE)\b", SQL, re.I)
