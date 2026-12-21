import unittest

from app.core.ai_models import IMAGE_MODELS
from app.core.credits import IMAGE_CREDITS_BY_MODEL, image_cost, public_credit_prices


class ImageCreditPricingTests(unittest.TestCase):
    def test_every_public_image_model_has_a_server_price(self):
        prices = public_credit_prices()["image_by_model"]
        self.assertEqual(set(prices), {model.id for model in IMAGE_MODELS})
        for model in IMAGE_MODELS:
            self.assertEqual(image_cost(2, model.id), IMAGE_CREDITS_BY_MODEL[model.id] * 2)

    def test_unknown_or_omitted_model_uses_the_server_default(self):
        self.assertEqual(image_cost(3), image_cost(3, "unknown"))


if __name__ == "__main__":
    unittest.main()
