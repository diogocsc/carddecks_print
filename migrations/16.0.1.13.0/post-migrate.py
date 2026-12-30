# -*- coding: utf-8 -*-
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    # Box texts used to fall back to the deck name when blank, with
    # the name only shown as a placeholder in the editor. Now the
    # fields are prefilled with the deck name and blank means blank
    # on the box, so backfill existing blank fields once with the
    # current deck name.
    env = api.Environment(cr, SUPERUSER_ID, {})
    env['carddecks.deck'].search([])._fill_print_box_text_defaults()
