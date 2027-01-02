# -*- coding: utf-8 -*-
import logging

from odoo import models

_logger = logging.getLogger(__name__)


class CardDeckDeckPdfAccess(models.Model):
    _inherit = 'carddecks.deck'

    def _pdf_is_for_sale(self):
        self.ensure_one()
        return bool(
            getattr(self, 'listing_status', False) == 'for_sale'
            or getattr(self, 'marketplace_for_sale_credits', False)
            or getattr(self, 'marketplace_for_sale', False))

    def _pdf_is_premium(self):
        self.ensure_one()
        return bool(
            getattr(self, 'deck_type', False) == 'premium'
            or getattr(self, 'listing_status', False)
            == 'listed_premium')

    def _pdf_visible(self):
        """Same visibility as the /decks listing: public + approved
        (legacy decks with no approval_status count as approved)."""
        self.ensure_one()
        return bool(self.is_public) and (
            not self.approval_status
            or self.approval_status == 'approved')

    def _pdf_user_owns(self, user):
        self.ensure_one()
        owns = getattr(self, 'marketplace_user_owns', None)
        if owns is not None:
            try:
                return bool(owns(user))
            except Exception:
                _logger.exception('print PDF: owns check failed')
        # Marketplace is a separate module and must not become a
        # dependency here (circular in the current graph), so check
        # the registry only when it happens to be installed.
        if 'carddecks_marketplace.entitlement' not in self.env:
            return False
        try:
            return bool(self.env[
                'carddecks_marketplace.entitlement'].sudo().search_count([
                    ('deck_id', '=', self.id),
                    ('user_id', '=', user.id),
                    ('active', '=', True)]))
        except Exception:
            _logger.exception('print PDF: entitlement check failed')
            return False

    def _pdf_user_is_premium(self, user):
        try:
            plan = self.env['user.subscription'].sudo(
            ).get_effective_plan_type(user.id)
        except Exception:
            _logger.exception('print PDF: premium check failed')
            return False
        return plan == 'premium'

    def pdf_download_state(self, user=None):
        """Short QWeb-friendly access state for the print-shop PDF.

        Returns 'allowed', 'for_sale' (buy first), 'premium'
        (premium first) or False (hide: visitor/private deck).
        Rules: registered users may export decks visible to them;
        for-sale decks only owner/buyer/admin; premium decks only
        premium/owner/admin; private decks only owner/admin.
        """
        self.ensure_one()
        user = user or self.env.user
        if not user or user._is_public():
            return False
        if getattr(self, 'pdf_download_disabled', False) and not user.has_group('base.group_system'):
            return False
        if (self.creator_user_id.id == user.id
                or user.has_group('base.group_system')):
            return 'allowed'
        if self._pdf_is_for_sale():
            return 'allowed' if self._pdf_user_owns(user) else 'for_sale'
        if not self._pdf_visible():
            return False
        if self._pdf_is_premium() and not self._pdf_user_is_premium(user):
            return 'premium'
        return 'allowed'

    def pdf_sale_badge_label(self, lang=None):
        """For-sale badge wins over Free/Try Out/Premium."""
        self.ensure_one()
        if not self._pdf_is_for_sale():
            return False
        en = (lang or '').startswith('en')
        price = getattr(self, 'marketplace_price_credits', False)
        try:
            price = int(price or 0)
        except (TypeError, ValueError):
            price = 0
        if price:
            return ('For sale · %s credits' % price if en
                    else 'À venda · %s créditos' % price)
        return 'For sale' if en else 'À venda'

    def pdf_download_alt(self, lang=None):
        return 'Download PDF' if (lang or '').startswith('en') else 'Descarregar PDF'

    def pdf_download_title(self, state, lang=None):
        en = (lang or '').startswith('en')
        if state == 'for_sale':
            return ('PDF available after buying this deck' if en
                    else 'PDF disponível após comprares este baralho')
        if state == 'premium':
            return ('PDF available with Premium' if en
                    else 'PDF disponível com Premium')
        return 'Export PDF' if en else 'Exportar PDF'

    def pdf_download_label(self, state, lang=None):
        en = (lang or '').startswith('en')
        if state == 'for_sale':
            return 'PDF after purchase' if en else 'PDF após compra'
        if state == 'premium':
            return 'PDF with Premium' if en else 'PDF com Premium'
        return 'Export PDF' if en else 'Exportar PDF'
