# TODO

Quick, planned work that is not yet a GitHub issue. Bugs and enhancements go to
GitHub Issues (`gh issue create`), and entries here should link to their issue once
one exists.

Keep entries short. Move an item to `DAILY.md` or close its issue when it is done.

## Next

## Later

- [ ] Chat: load older messages in long threads; the page only shows the latest 100, with a notice since #36 (follow-up from #31).
  Only worth doing if production threads get near 100 messages; check with
  `Conversation.objects.annotate(n=Count("messages")).aggregate(Max("n"))`

## Bugs

- [ ] Privatnost and Uslovi (#100) are drafts: get the text legally reviewed, set `LEGAL_NAME`, `LEGAL_ADDRESS`, `LEGAL_ID` in the production `.env`, then remove the draft notice in `templates/core/_legal_header.html`. Archived until then (#105): set `LEGAL_PAGES_ENABLED=True` before launch.
