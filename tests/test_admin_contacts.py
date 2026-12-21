import unittest
from contextlib import contextmanager

from app.services.admin import list_contacts


class ContactConnection:
    def __init__(self, calls):
        self.calls = calls

    def execute(self, query, params=()):
        self.calls.append((query, params))
        return self

    def fetchone(self):
        return (0,)

    def fetchall(self):
        return []


class ContactPool:
    def __init__(self):
        self.calls = []

    @contextmanager
    def connection(self):
        yield ContactConnection(self.calls)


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


if __name__ == "__main__":
    unittest.main()
