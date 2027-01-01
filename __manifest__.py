# -*- coding: utf-8 -*-
{
    'name': 'Card Decks Print',
    'version': '16.0.1.17.0',
    'author': 'Diogo Cordeiro',
    'summary': 'Print-shop and A4 home PDF export of decks, download log and '
               'most-downloaded ranking',
    'category': 'Website',
    # carddecks: carddecks.deck / carddecks.card models and fields.
    # carddecks_game_premium: My Decks / deck editor templates and
    #   listing_status / deck_type / approval fields used by the
    #   access rules.
    # subscription_plans: /decks listing + deck detail templates and
    #   user.subscription premium check.
    # carddecks_marketplace is deliberately NOT a dependency (it
    # depends on carddecks_ai; depending on it here would be circular
    # in the current graph): buyer entitlement is checked through the
    # registry only when that module happens to be installed.
    # No dependency on carddecks_ai, and carddecks_ai does not
    # depend on this module either (clean architecture). Swap:
    # install this module first (pre-init hook adopts the PDF
    # records from the old carddecks_ai), then upgrade
    # carddecks_ai to >= 16.0.1.42.0. See README.
    # carddecks_images: fetch /rg-images/ proxy URLs server-side.
    'depends': ['carddecks', 'carddecks_game_premium',
                'subscription_plans', 'carddecks_images'],
    'pre_init_hook': 'pre_init_hook',
    'post_init_hook': 'post_init_hook',
    'external_dependencies': {'python': ['reportlab']},
    'data': [
        'security/ir.model.access.csv',
        'security/rules.xml',
        'views/print_views.xml',
        'views/print_templates.xml',
    ],
    'installable': True,
    'application': False,
    'license': 'LGPL-3',
}
