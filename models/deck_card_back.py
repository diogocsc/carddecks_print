# -*- coding: utf-8 -*-
from odoo import api, fields, models


class CardDeckDeckCardBack(models.Model):
    _inherit = 'carddecks.deck'

    pdf_download_disabled = fields.Boolean(
        string='Hide PDF download', default=False,
        help='When enabled, the PDF download is hidden for this deck '
             'and the PDF route refuses everyone except administrators '
             '(licensed decks that must not be printed/downloaded).')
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
             'Prefilled with the deck name; empty = blank on the box.')
    print_box_right_text = fields.Char(
        string='Box right side text',
        help='Print/PDF tuck box: text on the right side panel. '
             'Prefilled with the deck name; empty = blank on the box.')
    print_box_top_text = fields.Char(
        string='Box top flap text',
        help='Print/PDF tuck box: text on the top lid panel. '
             'Prefilled with the deck name; empty = blank on the box.')
    print_box_bottom_text = fields.Char(
        string='Box bottom flap text',
        help='Print/PDF tuck box: text on the bottom panel. '
             'Prefilled with the deck name; empty = blank on the box.')
    card_back_url = fields.Char(string='Card back image URL')
    card_back_image = fields.Binary(string='Card back image', attachment=True)
    print_box_back_source = fields.Selection([
        ('none', 'No image (name and description)'),
        ('cover', 'Use deck cover'),
        ('card_back', 'Use card back'),
        ('custom', 'Custom image'),
    ], string='Box back image source', default='custom', required=True,
        help='Print/PDF tuck box: image drawn on the back panel.')
    print_box_back_url = fields.Char(string='Box back image URL')
    print_box_back_image = fields.Binary(
        string='Box back image', attachment=True)


    BOX_TEXT_FIELDS = (
        'print_box_left_text', 'print_box_right_text',
        'print_box_top_text', 'print_box_bottom_text',
    )

    @staticmethod
    def _box_default_name(vals):
        name = vals.get('name')
        if isinstance(name, dict):
            name = (name.get('pt_PT') or name.get('en_US')
                    or next((v for v in name.values() if v), ''))
        return (name or '').strip()

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            name = self._box_default_name(vals)
            if name:
                for field in self.BOX_TEXT_FIELDS:
                    # Only prefill when the caller did not supply the
                    # field at all: an explicit blank stays blank.
                    if field not in vals:
                        vals[field] = name
        return super().create(vals_list)

    def _fill_print_box_text_defaults(self):
        """One-time backfill (migration / fresh install): blank box
        texts get the current deck name, so the editor shows them
        filled. Afterwards blank means blank."""
        for deck in self:
            name = (deck.name or '').strip()
            if not name:
                continue
            vals = {field: name for field in self.BOX_TEXT_FIELDS
                    if not (deck[field] or '').strip()}
            if vals:
                deck.write(vals)
