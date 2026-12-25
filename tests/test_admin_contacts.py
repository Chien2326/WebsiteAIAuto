import unittest
from contextlib import contextmanager

from app.services.admin import list_contacts


class ContactConnection:
    def __init__(self, calls, rows=None):
        self.calls = calls
        self.rows = rows or []

    def execute(self, query, params=()):
        self.calls.append((query, params))
        return self

    def fetchone(self):
        return (0,)

    def fetchall(self):
        return self.rows


class ContactPool:
    def __init__(self, rows=None):
        self.calls = []
        self.rows = rows or []

    @contextmanager
    def connection(self):
        yield ContactConnection(self.calls, self.rows)


class AdminContactQueryTests(unittest.TestCase):
    def test_search_and_status_are_filtered_on_server_and_unhandled_sort_first(self):
        pool = ContactPool()

        list_contacts(pool, False, "alex@example.test", 20, 40)

        self.assertEqual(len(pool.calls), 2)
        count_query, count_params = pool.calls[0]
        page_query, page_params = pool.calls[1]
        self.assertIn("c.name ILIKE %s OR c.email ILIKE %s OR c.subject ILIKE %s", count_query)
        self.assertIn("ORDER BY c.handled_at ASC NULLS FIRST", page_query)
        self.assertIn("lower(u.email) = lower(c.email)", page_query)
        expected = (False, False, "%alex@example.test%", "%alex@example.test%", "%alex@example.test%")
        self.assertEqual(count_params, expected)
        self.assertEqual(page_params, (*expected, 20, 40))

    def test_contact_returns_verified_owner_and_attached_context_ids(self):
        row = (12, "A", "a@example.test", "Lỗi", "Body", None, None, None, None,
               "user-id", "generation-id", None, "user-id")
        items, total = list_contacts(ContactPool([row]), None, "", 20, 0)
        self.assertEqual(total, 0)
        self.assertTrue(items[0]["sender_verified"])
        self.assertEqual(items[0]["generation_id"], "generation-id")
        self.assertEqual(items[0]["matched_user_id"], "user-id")


if __name__ == "__main__":
    unittest.main()
