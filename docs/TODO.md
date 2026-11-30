# TODO

Quick, planned work that is not yet a GitHub issue. Bugs and enhancements go to
GitHub Issues (`gh issue create`), and entries here should link to their issue once
one exists.

Keep entries short. Move an item to `DAILY.md` or close its issue when it is done.

## Next

- [x] 'Objavi i dodaj sledeći' on the new-listing form for paid tiers (#95). Merged in PR #96.
- [x] Two-step category picker with title suggestions on the listing form (#93); sellers pick only leaf, non-curation categories. Merged in PR #94.
- [x] Every user can buy and sell (#89): drop the buyer/seller roles, open a shop at the first listing, remove the welcome-page choice. Full task: [features/everyone-can-sell.md](features/everyone-can-sell.md). Merged in PR #90.

## Later

- [ ] Chat: load older messages in long threads; the page only shows the latest 100, with a notice since #36 (follow-up from #31).
  Only worth doing if production threads get near 100 messages; check with
  `Conversation.objects.annotate(n=Count("messages")).aggregate(Max("n"))`

## Bugs

- [x] User dashboard is not present, links lead to non-existent content (from `DAILY.md`, 2026-05-07). Account settings and the seller dashboard exist now, and every internal link resolves (checked 2026-11-30).
- [ ] Footer links Cene, Privatnost, Uslovi and Kontakt are placeholders (`href="#"` in `templates/base.html`) with no pages behind them.
