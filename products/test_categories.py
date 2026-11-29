"""
Tests for the listing form's categories: which ones sellers may choose, the
grouped select and the picker's data (#93).
"""

from decimal import Decimal

from django.test import SimpleTestCase, TestCase

from sellers.testing import make_seller

from .categories import (
    CATEGORY_KEYWORDS,
    CategoryTree,
    name_stems,
    normalize,
    picker_data,
    recent_category_ids,
)
from .forms import ProductForm
from .management.commands.seed_categories import CATEGORIES, make_slug
from .models import Product, ProductCategory, ProductCondition


def seed_slugs(nodes, parent_slug=None):
    """Every slug seed_categories creates, built the same way."""
    slugs = []
    for node in nodes:
        name = node if isinstance(node, str) else node["name"]
        parent = ProductCategory(slug=parent_slug) if parent_slug else None
        slug = make_slug(name, parent)
        slugs.append(slug)
        if isinstance(node, dict):
            slugs += seed_slugs(node.get("children", []), slug)
    return slugs


class KeywordTests(SimpleTestCase):
    def test_keywords_name_seeded_categories(self):
        unknown = set(CATEGORY_KEYWORDS) - set(seed_slugs(CATEGORIES))
        self.assertEqual(unknown, set())

    def test_keywords_are_normalized_stems(self):
        for slug, stems in CATEGORY_KEYWORDS.items():
            for stem in stems:
                self.assertEqual(stem, normalize(stem), slug)
                self.assertRegex(stem, r"^[a-z]+\$?$", slug)
                # Short prefixes match too much: "cas" would catch časopis
                if len(stem) < 4:
                    self.assertTrue(stem.endswith("$"), (slug, stem))

    def test_normalize_drops_diacritics(self):
        self.assertEqual(
            normalize("Čaše, ĆUP, šal, žica, Đurđevak"),
            "case, cup, sal, zica, djurdjevak",
        )

    def test_name_stems_drop_vowels_short_and_common_words(self):
        self.assertEqual(name_stems("Stone lampe"), ["ston", "lamp"])
        self.assertEqual(name_stems("Kuća"), [])  # "kuc" is too short
        self.assertEqual(name_stems("Kamp oprema"), ["kamp"])


class CategoryTestData(TestCase):
    """Kuća › Rasveta › {Lusteri, Stone lampe}, Moda › Obuća, Upcycled, Novo."""

    def setUp(self):
        def make(name, slug, parent=None, order=0, **fields):
            return ProductCategory.objects.create(
                name=name, slug=slug, parent=parent, order=order, **fields
            )

        self.novo = make("Novo", "novo", order=0, sellers_can_choose=False)
        self.moda = make("Moda", "moda", order=1)
        self.obuca = make("Obuća", "moda-obuca", self.moda)
        self.kuca = make("Kuća", "kuca", order=2)
        self.rasveta = make("Rasveta", "kuca-rasveta", self.kuca)
        self.stone = make("Stone lampe", "kuca-rasveta-stone-lampe", self.rasveta, 0)
        self.lusteri = make("Lusteri", "kuca-rasveta-lusteri", self.rasveta, 1)
        self.upcycled = make("Upcycled", "upcycled", order=3)
        self.condition = ProductCondition.objects.create(name="Dobro")


class ChoosableTests(CategoryTestData):
    def test_only_leaves_sellers_can_choose(self):
        self.assertEqual(
            set(ProductCategory.objects.choosable()),
            {self.obuca, self.stone, self.lusteri, self.upcycled},
        )

    def test_form_rejects_parents_and_curation(self):
        for category in [self.novo, self.kuca, self.rasveta]:
            form = self._form(category.id)
            self.assertFalse(form.is_valid(), category)
            self.assertIn("category", form.errors)
        self.assertTrue(self._form(self.lusteri.id).is_valid())

    def test_edit_keeps_a_listing_in_a_category_no_longer_offered(self):
        product = Product.objects.create(
            seller=make_seller(),
            title="Lampa",
            description="Mesing",
            price=Decimal("4500"),
            category=self.rasveta,
            condition=self.condition,
        )
        form = self._form(self.rasveta.id, instance=product)
        self.assertTrue(form.is_valid(), form.errors)
        # ...but a new listing can't use it
        self.assertFalse(self._form(self.rasveta.id).is_valid())

    def test_select_is_grouped_by_top_level_in_menu_order(self):
        choices = ProductForm().fields["category"].choices
        self.assertEqual(
            choices,
            [
                ("", "Izaberite kategoriju"),
                ("Moda", [(self.obuca.id, "Obuća")]),
                (
                    "Kuća",
                    [
                        (self.stone.id, "Rasveta › Stone lampe"),
                        (self.lusteri.id, "Rasveta › Lusteri"),
                    ],
                ),
                (self.upcycled.id, "Upcycled"),
            ],
        )

    def _form(self, category_id, instance=None):
        data = {
            "title": "Lampa",
            "description": "Stona lampa",
            "price": "4500",
            "category": category_id,
            "condition": self.condition.id,
        }
        return ProductForm(data=data, instance=instance)


class PickerDataTests(CategoryTestData):
    def _ids(self):
        return set(ProductCategory.objects.choosable().values_list("id", flat=True))

    def test_groups_sections_by_middle_level(self):
        groups = CategoryTree().picker(self._ids())
        self.assertEqual(
            groups,
            [
                {
                    "name": "Moda",
                    "id": None,
                    "sections": [
                        {"name": "", "items": [{"id": self.obuca.id, "name": "Obuća"}]}
                    ],
                },
                {
                    "name": "Kuća",
                    "id": None,
                    "sections": [
                        {
                            "name": "Rasveta",
                            "items": [
                                {"id": self.stone.id, "name": "Stone lampe"},
                                {"id": self.lusteri.id, "name": "Lusteri"},
                            ],
                        }
                    ],
                },
                {"name": "Upcycled", "id": self.upcycled.id, "sections": []},
            ],
        )

    def test_categories_carry_full_path_and_stems(self):
        data = picker_data(CategoryTree(), self._ids(), seller=None)
        stone = data["categories"][str(self.stone.id)]
        self.assertEqual(stone["path"], ["Kuća", "Rasveta", "Stone lampe"])
        for stem in ["rasvet", "ston", "lamp", "abazur"]:
            self.assertIn(stem, stone["stems"])
        self.assertNotIn(str(self.novo.id), data["categories"])
        self.assertEqual(data["recent"], [])

    def test_tree_loads_in_one_query(self):
        ids = self._ids()
        with self.assertNumQueries(1):
            tree = CategoryTree()
            tree.picker(ids)
            tree.choices(ids, None)


class RecentCategoryTests(CategoryTestData):
    def test_most_used_first_then_most_recent_without_deleted(self):
        seller = make_seller()

        def listing(category):
            return Product.objects.create(
                seller=seller,
                title="x",
                description="x",
                price=Decimal("100"),
                category=category,
                condition=self.condition,
            )

        listing(self.obuca)
        listing(self.lusteri)
        listing(self.lusteri)
        listing(self.stone)
        listing(self.upcycled).soft_delete()
        ids = {self.obuca.id, self.lusteri.id, self.stone.id, self.upcycled.id}
        self.assertEqual(
            recent_category_ids(seller, ids),
            [self.lusteri.id, self.stone.id, self.obuca.id],
        )
