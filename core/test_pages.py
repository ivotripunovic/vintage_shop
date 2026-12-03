"""
Pricing and contact pages behind the footer links (#98).
"""

from decimal import Decimal

from django.test import TestCase, override_settings
from django.urls import reverse

from core.checks import contact_email_set
from sellers.models import SellerTier, all_tier_settings


class PricingPageTests(TestCase):
    def test_tiers_cheapest_first(self):
        tiers = all_tier_settings()
        self.assertEqual([t["tier"] for t in tiers], ["garazna", "odrzivo", "premijum"])
        self.assertEqual([t["has_store"] for t in tiers], [False, True, True])

    def test_admin_values_win_over_defaults(self):
        SellerTier.objects.update_or_create(
            tier="odrzivo",
            defaults={
                "monthly_listing_limit": 80,
                "monthly_price": Decimal("7000"),
                "listing_expiry_days": None,
            },
        )
        response = self.client.get(reverse("pricing"))
        self.assertContains(response, "Do 80 novih oglasa mesečno")
        self.assertContains(response, "7.000")
        self.assertNotContains(response, "Do 50 novih oglasa")

    def test_tiers_in_one_query(self):
        with self.assertNumQueries(1):
            all_tier_settings()

    def test_same_price_lists_the_smaller_plan_first(self):
        SellerTier.objects.update_or_create(
            tier="odrzivo", defaults={"monthly_price": Decimal("0")}
        )
        self.assertEqual(
            [t["tier"] for t in all_tier_settings()],
            ["garazna", "odrzivo", "premijum"],
        )

    def test_falls_back_to_defaults_without_admin_rows(self):
        SellerTier.objects.all().delete()
        self.assertEqual(all_tier_settings()[1]["monthly_listing_limit"], 50)

    def test_page_shows_every_tier(self):
        response = self.client.get(reverse("pricing"))
        self.assertContains(response, "Besplatno")
        self.assertContains(response, "Do 10 novih oglasa mesečno")
        self.assertContains(response, "Oglas traje 30 dana")
        self.assertContains(response, "Neograničen broj novih oglasa")
        self.assertContains(response, "Oglasi ne ističu")
        self.assertContains(response, reverse("contact"))

    def test_footer_links_to_pages(self):
        response = self.client.get(reverse("pricing"))
        self.assertContains(response, f'href="{reverse("pricing")}"')
        self.assertContains(response, f'href="{reverse("contact")}"')


class ContactPageTests(TestCase):
    @override_settings(CONTACT_EMAIL="kontakt@example.com")
    def test_shows_contact_email(self):
        response = self.client.get(reverse("contact"))
        self.assertContains(response, 'href="mailto:kontakt@example.com"')

    @override_settings(CONTACT_EMAIL="", INSTAGRAM_URL="", FACEBOOK_URL="")
    def test_without_contact_details_only_the_listing_note(self):
        response = self.client.get(reverse("contact"))
        self.assertNotContains(response, "mailto:")
        self.assertNotContains(response, ">Instagram</a>")
        self.assertContains(response, "Pošalji poruku prodavcu")

    @override_settings(CONTACT_EMAIL="", INSTAGRAM_URL="https://instagram.com/x")
    def test_social_link_without_email(self):
        response = self.client.get(reverse("contact"))
        self.assertNotContains(response, "mailto:")
        self.assertContains(response, ">Instagram</a>")

    def test_post_not_allowed(self):
        for name in ["contact", "pricing", "install_app"]:
            self.assertEqual(self.client.post(reverse(name)).status_code, 405, name)

    @override_settings(DEBUG=False, CONTACT_EMAIL="")
    def test_deploy_check_warns_without_contact_email(self):
        self.assertEqual([w.id for w in contact_email_set(None)], ["core.W002"])
