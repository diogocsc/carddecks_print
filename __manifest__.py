# -*- coding: utf-8 -*-
{
    'name': 'Card Decks Print',
    'version': '16.0.1.1.0',
    'author': 'Diogo Cordeiro',
    'summary': 'Print-shop PDF export of decks, download log and '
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
    # carddecks_ai >= 16.0.1.42.0 depends on this module (the
    # reverse of the old layout, where the PDF lived inside it):
    # upgrading carddecks_ai installs this module first and the
    # pre-init hook adopts its PDF records. Do not add a
    # dependency on carddecks_ai here (circular).
    'depends': ['carddecks', 'carddecks_game_premium',
                'subscription_plans'],
    'pre_init_hook': 'pre_init_hook',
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
