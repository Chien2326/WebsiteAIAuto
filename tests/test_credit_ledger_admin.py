import unittest
from contextlib import contextmanager
from datetime import datetime, timezone

from app.services.admin import list_credit_ledger


class _Result:
    def __init__(self, one=None, many=()):
        self.one = one
        self.many = list(many)

    def fetchone(self):
        return self.one

    def fetchall(self):
        return self.many


class _Connection:
    def __init__(self):
        self.calls = []

    def execute(self, sql, params):
        self.calls.append((" ".join(sql.split()), params))
        if "SELECT count(*)" in sql:
            return _Result((1, 12, 4, 8))
        return _Result(many=[(
            "ledger-1", "1234abcd-1234-1234-1234-123456789abc",
            "deleted-1234abcd123412341234123456789abc@deleted.invalid",
            datetime(2026, 12, 20, tzinfo=timezone.utc), "bonus", 12,
            "Signup credits", 12, None, None,
        )])


class _Pool:
    def __init__(self):
        self.connection_obj = _Connection()

    def connection(self):
        @contextmanager
        def context():
            yield self.connection_obj
        return context()


class CreditLedgerAdminTests(unittest.TestCase):
    def test_filters_totals_and_balance_query_uses_full_history_window(self):
        pool = _Pool()
        result = list_credit_ledger(pool, 20, 0, "deleted", "bonus")
        self.assertEqual(result["total"], 1)
        self.assertEqual((result["total_added"], result["total_deducted"], result["net"]), (12, 4, 8))
        self.assertIn("PARTITION BY c.user_id ORDER BY c.created_at, c.id", pool.connection_obj.calls[1][0])
        self.assertIn("FROM ledger WHERE email ILIKE %s AND type = %s", pool.connection_obj.calls[1][0])
        self.assertEqual(pool.connection_obj.calls[1][1], ("%deleted%", "bonus", 20, 0))

    def test_deleted_account_label_and_note_are_localized_without_mutating_storage(self):
        item = list_credit_ledger(_Pool(), 20, 0)["items"][0]
        self.assertEqual(item["email"], "Tài khoản đã xóa · 1234ABCD")
        self.assertEqual(item["type_label"], "Credit tặng")
        self.assertEqual(item["description"], "Credit đăng ký")
        self.assertEqual(item["balance_after"], 12)


if __name__ == "__main__":
    unittest.main()
