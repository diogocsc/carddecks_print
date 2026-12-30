# -*- coding: utf-8 -*-
from odoo import fields, models


class CardDeckDeckCardBack(models.Model):
    _inherit = 'carddecks.deck'

    card_back_use_cover = fields.Boolean(
        string='Use cover as card back', default=True,
        help='Print/PDF card back reuses the deck cover image.')
    card_back_url = fields.Char(string='Card back image URL')
    card_back_image = fields.Binary(string='Card back image', attachment=True)
