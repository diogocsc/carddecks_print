# -*- coding: utf-8 -*-
def migrate(cr, version):
    # 16.0.1.8.0 defaulted print_show_deck_name=True for every deck,
    # so existing True values are the old default, not an explicit
    # choice. New rule: with a back/cover image the name only shows
    # when explicitly enabled in the editor.
    cr.execute("""
        UPDATE carddecks_deck
           SET print_show_deck_name = FALSE
         WHERE print_show_deck_name IS TRUE
    """)
