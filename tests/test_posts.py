import unittest
from contextlib import contextmanager

from app.services.posts import list_published, published_categories


class FakeConnection:
    def __init__(self, calls):
        self.calls = calls

    def execute(self, query, params=None):
        self.calls.append((query, params))
        return self

    def fetchone(self):
        return (0,)

    def fetchall(self):
        return []


class FakePool:
    def __init__(self):
        self.calls = []

    @contextmanager
    def connection(self):
        yield FakeConnection(self.calls)


class PublishedPostQueryTests(unittest.TestCase):
    def test_search_and_category_are_combined_in_count_and_page_queries(self):
        pool = FakePool()

        list_published(pool, "guide", 10, 0, "video ai")

        self.assertEqual(len(pool.calls), 2)
        for query, params in pool.calls:
            self.assertIn("category = %s", query)
            self.assertIn("title ILIKE %s OR excerpt ILIKE %s", query)
            self.assertEqual(params[:5], ("guide", "guide", "video ai", "%video ai%", "%video ai%"))

    def test_categories_only_include_published_rows(self):
        pool = FakePool()

        published_categories(pool)

        query, _ = pool.calls[0]
        self.assertIn("WHERE status = 'published'", query)
        self.assertIn("GROUP BY category", query)

    def test_admin_list_combines_title_category_and_status_filters_server_side(self):
        from app.services.posts import list_all

        pool = FakePool()
        list_all(pool, 20, 40, "c9", "guide", "draft")

        self.assertEqual(len(pool.calls), 2)
        for query, params in pool.calls:
            self.assertIn("title ILIKE %s", query)
            self.assertIn("category = %s", query)
            self.assertIn("status = %s", query)
            self.assertEqual(params[:6], ("c9", "%c9%", "guide", "guide", "draft", "draft"))

    def test_old_slug_redirect_only_returns_published_target(self):
        from app.services.posts import get_slug_redirect

        class RedirectConnection(FakeConnection):
            def fetchone(self):
                return None

        class RedirectPool(FakePool):
            @contextmanager
            def connection(self):
                yield RedirectConnection(self.calls)

        pool = RedirectPool()
        self.assertIsNone(get_slug_redirect(pool, "old-article"))
        query, params = pool.calls[0]
        self.assertIn("p.status = 'published'", query)
        self.assertEqual(params, ("old-article",))


if __name__ == "__main__":
    unittest.main()
