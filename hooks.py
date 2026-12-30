# -*- coding: utf-8 -*-
"""Adopt the PDF records previously owned by carddecks_ai.

Swap sequence per environment (no dependency either way between
the modules): install this module first, while the old
carddecks_ai (< 16.0.1.42.0, still containing the PDF) is
installed, then upgrade carddecks_ai.  This pre-init hook runs
before this module's XML/CSV data is loaded: it reassigns
ownership (ir_model_data.module) of the PDF
views/templates, actions, menus, rules and ACLs from carddecks_ai
to carddecks_print, so the data load below updates those very
records (e.g. the menus get their new parent menu_carddecks_print_root)
instead of creating a second copy of each.  (The old
carddecks_ai templates/menus briefly duplicate the PDF entry
points until its upgrade deletes them; same models/table/columns,
so no data is at risk.)  Record ids, the download log table
(carddecks_pdf_download), the ranking view and the card_back_*
columns are preserved; model/field xmlids are left to the registry
reflect, which re-homes them to the module now defining the models.

Idempotent and safe on a fresh database (no carddecks_ai xmlids:
no-op) and when a carddecks_print copy already exists (that name is
left alone; carddecks_ai's 16.0.1.42.0 pre-migrate removes the
stale carddecks_ai duplicate in that case).

Keep XMLIDS in sync with carddecks_ai
migrations/16.0.1.42.0/pre-migrate.py.
"""
import logging

_logger = logging.getLogger(__name__)

OLD_MODULE = 'carddecks_ai'
NEW_MODULE = 'carddecks_print'
# carddecks_ai version that performs the swap; used as the backup
# table's migration_version in both places so hook + migration
# backups deduplicate against each other.
SWAP_VERSION = '16.0.1.42.0'
BACKUP_TABLE = 'carddecks_ai_view_arch_backup'

VIEW_XMLIDS = (
    'view_pdf_download_tree',
    'view_pdf_download_search',
    'view_pdf_download_ranking_tree',
    'view_pdf_download_ranking_search',
    'deck_list_print_pdf_button',
    'deck_detail_print_pdf_button',
    'my_decks_print_pdf_button',
)
XMLIDS = VIEW_XMLIDS + (
    'action_pdf_download',
    'action_pdf_download_ranking',
    'menu_pdf_download',
    'menu_pdf_download_ranking',
    'rule_pdf_download_admin',
    'rule_pdf_download_ranking_admin',
    'access_pdf_download_admin',
    'access_pdf_download_ranking_admin',
)


def _reassign_xmlids(cr):
    """Move ir_model_data ownership ai -> print where no print copy
    exists yet, and clear noupdate so this module's data load can
    update the records (arch, menu parent, ...)."""
    cr.execute("""
        UPDATE ir_model_data imd
        SET module = %s, noupdate = FALSE
        WHERE imd.module = %s
          AND imd.name IN %s
          AND NOT EXISTS (
              SELECT 1 FROM ir_model_data other
              WHERE other.module = %s AND other.name = imd.name)
        RETURNING imd.name
    """, (NEW_MODULE, OLD_MODULE, XMLIDS, NEW_MODULE))
    moved = sorted(row[0] for row in cr.fetchall())
    if moved:
        _logger.info(
            'carddecks_print pre-init: adopted %s record(s) from '
            'carddecks_ai: %s.', len(moved), ', '.join(moved))
    cr.execute("""
        SELECT name FROM ir_model_data
        WHERE module = %s AND name IN %s
    """, (OLD_MODULE, XMLIDS))
    left = sorted(row[0] for row in cr.fetchall())
    if left:
        _logger.warning(
            'carddecks_print pre-init: carddecks_ai copies left in '
            'place because carddecks_print copies already exist '
            '(carddecks_ai pre-migrate removes them): %s.',
            ', '.join(left))
    return moved


def _clean_view_arch(cr):
    """Drop stale translated arch copies of the PDF views (same
    issue as carddecks_ai migrations 16.0.1.37.0/39.0: an old pt_PT
    arch_db copy keeps rendering after upgrade).  These templates
    handle PT/EN themselves, so keeping only en_US is safe.  Full
    arch JSON is backed up first."""
    cr.execute("""
        SELECT column_name FROM information_schema.columns
        WHERE table_name = 'ir_ui_view' AND column_name = 'arch_db'
    """)
    if not cr.fetchone():
        return
    cr.execute("""
        SELECT imd.name, v.id, v.arch_db::text
        FROM ir_model_data imd
        JOIN ir_ui_view v ON v.id = imd.res_id
        WHERE imd.module = %s AND imd.model = 'ir.ui.view'
          AND imd.name IN %s
          AND jsonb_typeof(v.arch_db) = 'object'
          AND (SELECT count(*) FROM jsonb_object_keys(v.arch_db)) > 1
    """, (NEW_MODULE, VIEW_XMLIDS))
    rows = cr.fetchall()
    if not rows:
        return
    cr.execute("""
        CREATE TABLE IF NOT EXISTS %s (
            id SERIAL PRIMARY KEY,
            module VARCHAR NOT NULL,
            xmlid VARCHAR NOT NULL,
            res_id INTEGER NOT NULL,
            migration_version VARCHAR NOT NULL,
            arch TEXT,
            backed_up_at TIMESTAMP NOT NULL DEFAULT NOW()
        )
    """ % BACKUP_TABLE)
    for name, res_id, arch in rows:
        cr.execute("""
            INSERT INTO %s (module, xmlid, res_id, migration_version, arch)
            SELECT %%s, %%s, %%s, %%s, %%s
            WHERE NOT EXISTS (
                SELECT 1 FROM %s backup
                WHERE backup.module = %%s AND backup.xmlid = %%s
                  AND backup.res_id = %%s
                  AND backup.migration_version = %%s)
        """ % (BACKUP_TABLE, BACKUP_TABLE),
            (NEW_MODULE, name, res_id, SWAP_VERSION, arch,
             NEW_MODULE, name, res_id, SWAP_VERSION))
    # Keep en_US when present; if it is missing the remaining copies
    # are stale translations only, so clear them and let the data
    # load write the current arch.
    cr.execute("""
        UPDATE ir_ui_view v
        SET arch_db = CASE WHEN v.arch_db ? 'en_US'
                           THEN jsonb_build_object(
                               'en_US', v.arch_db->'en_US')
                           ELSE '{}'::jsonb END
        FROM ir_model_data imd
        WHERE imd.res_id = v.id AND imd.module = %s
          AND imd.model = 'ir.ui.view' AND imd.name IN %s
          AND jsonb_typeof(v.arch_db) = 'object'
          AND (SELECT count(*) FROM jsonb_object_keys(v.arch_db)) > 1
    """, (NEW_MODULE, VIEW_XMLIDS))
    _logger.info(
        'carddecks_print pre-init: backed up and dropped stale '
        'translated arch for %s view(s): %s.',
        len(rows), ', '.join(sorted(row[0] for row in rows)))


def pre_init_hook(cr):
    _reassign_xmlids(cr)
    _clean_view_arch(cr)


def post_init_hook(cr, registry):
    """Fresh install on a database that already has decks: prefill
    blank box texts with the deck name (same one-time backfill as
    the 16.0.1.13.0 migration)."""
    from odoo import SUPERUSER_ID, api
    env = api.Environment(cr, SUPERUSER_ID, {})
    env['carddecks.deck'].search([])._fill_print_box_text_defaults()
