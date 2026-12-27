# Seller tiers: upgrades and billing

Sellers can't change their own tier. An admin does it by hand in Django admin
(`/admin/`), and also follows up on payment and renewal.

## Tiers

| Tier | Price per month | New listings per month | Listing expires after | Store page |
|------|-----------------|------------------------|-----------------------|------------|
| Garažna (default) | 0 RSD | 10 | 30 days | No |
| Održivo | 6,500 RSD | 50 | Never | Yes |
| Premijum | 9,000 RSD | Unlimited | Never | Yes |

These are the defaults in the code. The values in use are edited in admin under
**Seller Tiers**, so check there first.

## Upgrade a seller

1. In admin, open **Sellers** and tick the seller. A user is listed there only
   after uploading a photo for a listing or saving their first one.
2. Choose the action **Move to Premijum** or **Move to Održivo** and click **Go**.
   The tier field on the seller's own page is read-only, so that every tier
   change also updates the billing.
3. Open **Invoices**, find the new invoice and send the seller the amount, due
   date and payment details yourself. The site does not send or show invoices to
   sellers.
4. When the payment arrives, tick the invoice and run **Mark selected invoices as
   verified**.

## What the upgrade does

- The new tier applies at once, before the invoice is paid.
- The active subscription is cancelled and a new one starts at the new price.
- Pending invoices are cancelled. A new one is created, due in 8 days, for a
  period of 30 days.
- The seller can have a store. Their dashboard shows "Podesi prodavnicu" until
  the store has a name.
- Listings that are already published keep their old expiry date. Once expired,
  they have to be published again, and then follow the new tier.

## Late payment

Run **Mark selected invoices as overdue** on the pending invoice. This suspends
the seller: their store and listing pages return a 404. Marking the invoice as
verified later reactivates them.

Known gap: a suspended seller's listings still appear in the browse and category
results, but clicking one leads to the 404.

## Downgrade a seller

Use the action **Move to Garažna**. The subscription is replaced and pending
invoices are cancelled. No invoice is created while the tier is free. The store
page is hidden, but its name and address are kept in case the seller moves up
again.

## Not automatic

Someone has to do these by hand:

- Sending invoices to sellers.
- Renewals: no invoice is created for the next month. The date is under
  **Seller Subscriptions**, in the renewal date column.
- Marking unpaid invoices as overdue.
- Moving a seller who stops paying back to Garažna.

## In the code

- `sellers/models.py`: `Seller.change_tier()`, `DEFAULT_TIER_SETTINGS`, `STORE_TIERS`
- `sellers/admin.py`: the "Move to ..." actions
- `billing/models.py`: `Invoice.mark_verified()`, `Invoice.mark_overdue()`
