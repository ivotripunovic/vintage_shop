"""
Pricing, contact, privacy and terms pages behind the footer links (#98, #100).
"""

import re
from decimal import Decimal

from django.test import TestCase, override_settings
from django.urls import reverse

from core.checks import contact_email_set, legal_details_set
from core.test_waitlist import _middleware_with_coming_soon_gate
from sellers.models import INVOICE_DUE_DAYS, SellerTier, all_tier_settings


@override_settings(PRICING_ENABLED=True)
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


@override_settings(LEGAL_PAGES_ENABLED=True)
class ArchivedPricingTests(TestCase):
    """PRICING_ENABLED is off by default: no page and nothing pointing to it."""

    def test_page_not_found(self):
        self.assertEqual(self.client.get(reverse("pricing")).status_code, 404)

    def test_footer_has_no_link(self):
        response = self.client.get(reverse("home"))
        self.assertContains(response, reverse("contact"))
        self.assertNotContains(response, reverse("pricing"))

    def test_terms_skip_the_plans_section(self):
        response = self.client.get(reverse("terms"))
        self.assertNotContains(response, "Paketi i plaćanje")
        self.assertNotContains(response, reverse("pricing"))
        self.assertEqual(self._section_numbers(response), list(range(1, 9)))

    @override_settings(PRICING_ENABLED=True)
    def test_terms_number_every_section_when_enabled(self):
        response = self.client.get(reverse("terms"))
        self.assertContains(response, "5. Paketi i plaćanje")
        self.assertEqual(self._section_numbers(response), list(range(1, 10)))

    @staticmethod
    def _section_numbers(response):
        return [int(n) for n in re.findall(r"<h2>(\d+)\. ", response.content.decode())]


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


class ArchivedLegalPagesTests(TestCase):
    """LEGAL_PAGES_ENABLED is off by default: no pages, no links (#105)."""

    def assert_no_legal_links(self, response):
        for name in ["privacy", "terms"]:
            self.assertNotContains(response, reverse(name))

    def test_pages_not_found(self):
        for name in ["privacy", "terms"]:
            self.assertEqual(self.client.get(reverse(name)).status_code, 404, name)

    def test_footer_keeps_only_contact(self):
        response = self.client.get(reverse("home"))
        self.assertContains(response, reverse("contact"))
        self.assertNotContains(response, "Pravno")
        self.assert_no_legal_links(response)

    @override_settings(
        COMING_SOON=True,
        COMING_SOON_SECRET="",
        MIDDLEWARE=_middleware_with_coming_soon_gate(),
    )
    def test_behind_the_coming_soon_gate(self):
        gate_page = self.client.get("/")
        self.assert_no_legal_links(gate_page)
        self.assertContains(gate_page, "Email koristimo samo da vam javimo")
        for name in ["privacy", "terms"]:
            response = self.client.get(reverse(name))
            self.assertNotContains(response, "<header", status_code=404)

    @override_settings(DEBUG=False, LEGAL_NAME="", LEGAL_ADDRESS="", LEGAL_ID="")
    def test_no_deploy_warning_about_details(self):
        self.assertEqual(legal_details_set(None), [])


@override_settings(LEGAL_PAGES_ENABLED=True)
class LegalPagesTests(TestCase):
    @override_settings(
        LEGAL_NAME="Firma doo",
        LEGAL_ADDRESS="Ulica 1, Beograd",
        LEGAL_ID="MB 1, PIB 2",
        CONTACT_EMAIL="kontakt@example.com",
    )
    def test_pages_name_who_runs_the_site(self):
        for name in ["privacy", "terms"]:
            response = self.client.get(reverse(name))
            self.assertContains(response, "Firma doo, Ulica 1, Beograd")
            self.assertContains(response, "MB 1, PIB 2")
            self.assertContains(response, 'href="mailto:kontakt@example.com"')
            self.assertContains(response, "Nacrt")

    @override_settings(LEGAL_NAME="", LEGAL_ADDRESS="", LEGAL_ID="", CONTACT_EMAIL="")
    def test_without_details_falls_back_to_site_name(self):
        response = self.client.get(reverse("privacy"))
        self.assertContains(response, "Ko vodi sajt")
        self.assertNotContains(response, "mailto:")

    @override_settings(LEGAL_NAME="", LEGAL_ADDRESS="Ulica 1", LEGAL_ID="MB 1")
    def test_address_and_id_only_with_a_legal_name(self):
        response = self.client.get(reverse("terms"))
        self.assertNotContains(response, "Ulica 1")
        self.assertNotContains(response, "MB 1")

    @override_settings(
        COMING_SOON=True,
        COMING_SOON_SECRET="",
        MIDDLEWARE=_middleware_with_coming_soon_gate(),
    )
    def test_readable_behind_the_coming_soon_gate_without_site_nav(self):
        self.assertContains(self.client.get("/"), reverse("privacy"))  # gate page
        for name in ["privacy", "terms"]:
            response = self.client.get(reverse(name))
            self.assertContains(response, "Ko vodi sajt")
            self.assertNotContains(response, 'id="nav-categories"')
            self.assertNotContains(response, "<header")

    @override_settings(PRICING_ENABLED=True)
    def test_terms_use_the_invoice_due_days(self):
        response = self.client.get(reverse("terms"))
        self.assertContains(response, f"u roku od {INVOICE_DUE_DAYS} dana")
        self.assertContains(response, reverse("pricing"))
        self.assertContains(response, reverse("privacy"))

    def test_footer_has_no_placeholder_links(self):
        response = self.client.get(reverse("privacy"))
        self.assertNotContains(response, 'href="#"')
        self.assertContains(response, f'href="{reverse("terms")}"')

    def test_post_not_allowed(self):
        for name in ["privacy", "terms"]:
            self.assertEqual(self.client.post(reverse(name)).status_code, 405, name)

    @override_settings(DEBUG=False, LEGAL_NAME="x", LEGAL_ADDRESS="", LEGAL_ID="")
    def test_deploy_check_lists_missing_details(self):
        warnings = legal_details_set(None)
        self.assertEqual([w.id for w in warnings], ["core.W003"])
        self.assertIn("LEGAL_ADDRESS, LEGAL_ID", warnings[0].msg)
