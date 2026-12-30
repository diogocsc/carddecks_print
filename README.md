# Card Decks Print

Print-shop PDF export for Relational Games decks, extracted from
`carddecks_ai` (the PDF feature has nothing to do with AI).

## What it does

- `/deck/<id>/print-pdf` (alias `/my/deck/<id>/print-pdf`): any
  registered user may export a deck visible to them in the `/decks`
  listing (public + approved), free of credits. For-sale decks: only
  owner, buyer or admin. Premium decks: only premium users, owner or
  admin. Private/unapproved decks: owner/admin only. Visitors are
  redirected to login and back to the PDF.
- Layout: poker card 63×88 mm + 3 mm bleed (69×94 mm pages), front/back
  alternating, tuck-box dieline on the last page, deck name always on
  the card back and box front. `?marks=1` adds crop marks.
- Card back: reuse the cover, a custom image URL or an uploaded image
  (deck editor panel, `POST /my/deck/<id>/card-back`); Relational Games
  logo fallback when a deck has no cover.
- Entry points: PDF badge on each listing card (featured + grid, on the
  tag row), button on the deck page, My Decks badge and deck-editor
  panel. PT/EN labels follow the selected website language.
- Every successful export is logged (user, deck, date/time, language,
  crop marks, card count; owner/admin included, refused attempts not
  logged) in **Card Decks Print → PDF Downloads**, admin only.
- **Card Decks Print → Most Downloaded**: ranking of most downloaded
  decks (total, last 30 days, unique users, last download), admin only.

## Dependencies

`carddecks`, `carddecks_game_premium`, `subscription_plans`.
`carddecks_marketplace` is deliberately not a dependency (circular in
the current graph): buyer entitlement is checked through the registry
only when that module happens to be installed.
Python: `reportlab` (ships with Odoo).

## Migration note (swap from carddecks_ai)

`carddecks_ai` >= 16.0.1.42.0 no longer contains the PDF code
and **depends on this module**, so the swap is a single upgrade:
clone this repo into the addons path next to the other
`carddecks_*` modules, pull `carddecks_ai`, then upgrade
`carddecks_ai` only. Odoo installs `carddecks_print` first
(dependency), its `pre_init_hook` (`hooks.py`) reassigns
ownership of the PDF views/templates, actions, menus, rules
and ACLs from `carddecks_ai` to `carddecks_print` before this
module's data load updates them (menus move under
**Card Decks Print**), and `carddecks_ai`'s 16.0.1.42.0
pre-migrate cleans up any duplicate/stale-arch leftovers.
Model names (`carddecks.pdf.download`,
`carddecks.pdf.download.ranking`), tables, routes and deck
fields (`card_back_use_cover`, `card_back_url`,
`card_back_image`) are unchanged, so the download log and
ranking survive. Do **not** install this module alongside a
`carddecks_ai` older than 16.0.1.42.0 (duplicate models,
routes and templates). Verify in staging before production.
