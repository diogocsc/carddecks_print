# -*- coding: utf-8 -*-
"""Log of print-shop PDF exports (who downloaded which deck, when).

One record per successful export, including owner/admin downloads.
Refused attempts (visitor, private deck) are not logged.
Admin-only visibility (base.group_system) via ACL + record rule.
"""
from odoo import fields, models, tools


class PdfDownload(models.Model):
    _name = 'carddecks.pdf.download'
    _description = 'Print-shop PDF download'
    _order = 'create_date desc'

    user_id = fields.Many2one(
        'res.users', string='User', required=True, index=True,
        ondelete='cascade')
    deck_id = fields.Many2one(
        'carddecks.deck', string='Deck', required=True, index=True,
        ondelete='cascade')
    deck_name = fields.Char(string='Deck name')
    lang = fields.Char(string='Language')
    with_crop_marks = fields.Boolean(string='Crop marks')
    mode = fields.Selection(
        [('print_shop', 'Print shop'), ('home', 'Print at home (A4)')],
        string='Mode', default='print_shop')
    card_count = fields.Integer(string='Cards')


class PdfDownloadRanking(models.Model):
    """Most-downloaded decks (admin ranking over the download log)."""
    _name = 'carddecks.pdf.download.ranking'
    _description = 'Most downloaded decks (PDF)'
    _auto = False
    _order = 'download_count desc'

    deck_id = fields.Many2one('carddecks.deck', string='Deck', readonly=True)
    deck_name = fields.Char(string='Deck name', readonly=True)
    download_count = fields.Integer(string='Downloads (total)', readonly=True)
    downloads_30d = fields.Integer(
        string='Downloads (last 30 days)', readonly=True)
    unique_users = fields.Integer(string='Unique users', readonly=True)
    last_download = fields.Datetime(string='Last download', readonly=True)

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute("""
            CREATE VIEW %s AS (
                SELECT
                    row_number() OVER (ORDER BY COUNT(*) DESC) AS id,
                    d.deck_id AS deck_id,
                    MAX(d.deck_name) AS deck_name,
                    COUNT(*) AS download_count,
                    COUNT(*) FILTER (
                        WHERE d.create_date >= NOW() - INTERVAL '30 days'
                    ) AS downloads_30d,
                    COUNT(DISTINCT d.user_id) AS unique_users,
                    MAX(d.create_date) AS last_download
                FROM carddecks_pdf_download d
                GROUP BY d.deck_id
            )
        """ % self._table)
