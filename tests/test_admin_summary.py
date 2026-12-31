from __future__ import annotations

import unittest
from contextlib import contextmanager
from datetime import date

from app.services import admin


class FakeCursor:
    def __init__(self, row=None, rows=None):
        self.row = row
        self.rows = rows or []

    def fetchone(self):
        return self.row

    def fetchall(self):
        return self.rows


class FakeConnection:
    def __init__(self, responses):
        self.responses = list(responses)
        self.queries = []

    def execute(self, query, params=None):
        self.queries.append((query, params))
        response = self.responses.pop(0)
        return response


class FakePool:
    def __init__(self, responses):
        self.connection_obj = FakeConnection(responses)

    @contextmanager
    def connection(self):
        yield self.connection_obj


class AdminSummaryTests(unittest.TestCase):
    def test_one_day_range_includes_full_hcm_day_and_empty_series_are_returned(self):
        pool = FakePool([
            FakeCursor(row=(1, 0, 0)), FakeCursor(rows=[]), FakeCursor(rows=[]),
            FakeCursor(rows=[]), FakeCursor(rows=[]),
            FakeCursor(row=(0, 0, 0, 0)), FakeCursor(row=(0, 0, 0, 0, 0)), FakeCursor(row=(0,)),
        ])
        result = admin.summary(pool, date(2026, 12, 21), date(2026, 12, 21))
        self.assertEqual(result["days"], 1)
        self.assertEqual(result["daily_generations"], [])
        generation_query, params = pool.connection_obj.queries[3]
        self.assertIn("generate_series", generation_query)
        self.assertEqual(params, (date(2026, 12, 21), date(2026, 12, 21)))
        self.assertIn("g.created_at >=", generation_query)
        self.assertIn("g.created_at <", generation_query)

    def test_rejects_reversed_and_overlong_ranges_before_querying(self):
        for start, end in ((date(2026, 12, 2), date(2026, 12, 1)), (date(2025, 12, 21), date(2026, 12, 22))):
            pool = FakePool([])
            with self.assertRaises(admin.AdminError):
                admin.summary(pool, start, end)
            self.assertEqual(pool.connection_obj.queries, [])

    def test_summary_counts_only_terminal_generations_and_returns_top_error_codes(self):
        pool = FakePool([
            FakeCursor(row=(12, 2, 0)),
            FakeCursor(rows=[("image", 4, 2, 6, 12), ("video", 0, 0, 0, 0), ("website", 1, 0, 1, 10)]),
            FakeCursor(rows=[("PROVIDER_UNAVAILABLE", 2), ("SYSTEM_ERROR", 1)]),
            FakeCursor(rows=[]), FakeCursor(rows=[]),
            FakeCursor(row=(5, 3, 8, 12.5)), FakeCursor(row=(100000, 4, 1)), FakeCursor(row=(0,)),
        ])
        result = admin.summary(pool)
        self.assertEqual(result["generations"]["image"]["completed"], 4)
        self.assertEqual(result["generations"]["image"]["failed"], 2)
        self.assertEqual(result["generations"]["image"]["total"], 6)
        self.assertEqual(result["error_reasons"][0], {"code": "PROVIDER_UNAVAILABLE", "count": 2})
        generation_query = pool.connection_obj.queries[1][0]
        self.assertIn("status IN ('completed', 'failed')", generation_query)
        error_query = pool.connection_obj.queries[2][0]
        self.assertIn("status = 'failed'", error_query)
        self.assertIn("LIMIT 5", error_query)

    def test_error_code_filter_lists_only_failed_rows(self):
        row = ("id", "image", "failed", "prompt", 3, None, None, None, "Dịch vụ tạm gián đoạn", "PROVIDER_UNAVAILABLE", "req", "admin@example.com", "Model", 0, None, None)
        pool = FakePool([FakeCursor(row=(1,)), FakeCursor(rows=[row])])
        items, total = admin.list_generations(pool, None, 20, 0, "PROVIDER_UNAVAILABLE")
        self.assertEqual(total, 1)
        self.assertEqual(items[0]["error_code"], "PROVIDER_UNAVAILABLE")
        self.assertIn("g.status='failed'", pool.connection_obj.queries[0][0])
        self.assertIn("PROVIDER_UNAVAILABLE", pool.connection_obj.queries[0][1])
        self.assertEqual(items[0]["model"], "Model")
        self.assertEqual(items[0]["refunded_credits"], 0)
        self.assertIn("Kh\u00f4ng r\u00f5", pool.connection_obj.queries[1][0])

    def test_unrefunded_filter_uses_credit_ledger(self):
        pool = FakePool([FakeCursor(row=(1,)), FakeCursor(rows=[])])
        admin.list_generations(pool, "image", 20, 0, status_filter="unrefunded")
        count_query = pool.connection_obj.queries[0][0]
        self.assertIn("ct.type='generation_refund'", count_query)
        self.assertIn("g.cost_credits > COALESCE", count_query)
        self.assertIn("g.status='failed'", count_query)

    def test_generation_id_filter_can_open_linked_ledger_item(self):
        pool = FakePool([FakeCursor(row=(1,)), FakeCursor(rows=[])])
        admin.list_generations(pool, "image", 20, 0, generation_id="generation-uuid")
        query, params = pool.connection_obj.queries[0]
        self.assertIn("g.id = %s::uuid", query)
        self.assertEqual(params[-1], "generation-uuid")

    def test_error_detail_redacts_secrets_in_text_and_nested_fields(self):
        detail = admin._redact_sensitive({
            "real_message": "Authorization: Bearer abc.def.ghi api_key=secret-value",
            "input_data": {"access_token": "top-secret", "prompt": "?api_key=url-secret"},
        })
        self.assertNotIn("abc.def.ghi", detail["real_message"])
        self.assertNotIn("secret-value", detail["real_message"])
        self.assertEqual(detail["input_data"]["access_token"], "[REDACTED]")
        self.assertNotIn("url-secret", detail["input_data"]["prompt"])


if __name__ == "__main__":
    unittest.main()
