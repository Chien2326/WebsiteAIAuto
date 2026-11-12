"""Credit packages sold for money. Prices are in VND; edit them here.

1 credit ≈ 1.000đ at the base package, with bonus credits on larger packages.
Check these against your actual provider (Pollinations) costs before launch.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class CreditPackage:
    id: str
    name: str
    credits: int
    price_vnd: int
    bonus_percent: int = 0
    featured: bool = False

    def public(self) -> dict[str, object]:
        return {
            "id": self.id,
            "name": self.name,
            "credits": self.credits,
            "price_vnd": self.price_vnd,
            "bonus_percent": self.bonus_percent,
            "featured": self.featured,
        }


PACKAGES: tuple[CreditPackage, ...] = (
    CreditPackage("starter", "Khởi đầu", 50, 50_000),
    CreditPackage("plus", "Phổ biến", 110, 100_000, bonus_percent=10, featured=True),
    CreditPackage("pro", "Chuyên nghiệp", 240, 200_000, bonus_percent=20),
    CreditPackage("studio", "Studio", 650, 500_000, bonus_percent=30),
)
PACKAGES_BY_ID = {package.id: package for package in PACKAGES}
