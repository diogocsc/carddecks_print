# -*- coding: utf-8 -*-
from odoo import fields, models


class CardDeckDeckCardBack(models.Model):
    _inherit = 'carddecks.deck'

    card_back_use_cover = fields.Boolean(
        string='Use cover as card back', default=True,
        help='Print/PDF card back reuses the deck cover image.')
    print_show_deck_name = fields.Boolean(
        string='Show deck name on card back/cover', default=False,
        help='Print/PDF: explicitly show the deck name under the card-'
             'back/cover image. Without an image the name is always '
             'shown.')
    print_box_left_text = fields.Char(
        string='Box left side text',
        help='Print/PDF tuck box: text on the left side panel. '
             'Empty = deck name.')
    print_box_right_text = fields.Char(
        string='Box right side text',
        help='Print/PDF tuck box: text on the right side panel. '
             'Empty = deck name.')
    print_box_top_text = fields.Char(
        string='Box top flap text',
        help='Print/PDF tuck box: text on the top lid panel. '
             'Empty = deck name.')
    print_box_bottom_text = fields.Char(
        string='Box bottom flap text',
        help='Print/PDF tuck box: text on the bottom panel. '
             'Empty = deck name.')
    card_back_url = fields.Char(string='Card back image URL')
    card_back_image = fields.Binary(string='Card back image', attachment=True)
