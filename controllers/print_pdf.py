# -*- coding: utf-8 -*-
"""Print-ready PDF export of a deck, for a print shop / POD dropshipping.

Layout (what POD printers such as Doxzoo/QPMN ask for):
- Poker card 63x88 mm + 3 mm bleed on every side -> page 69x94 mm.
- Two pages per card, alternating: page 1 = front of card 1,
  page 2 = back of card 1, page 3 = front of card 2, ...
- Last page: tuck-box dieline - side/front/side/back panels plus a
  side glue flap, dust flaps on both side panels (top and bottom), a
  top lid with tuck flap and a bottom panel with glue flap. Solid
  line = cut, dashed line = fold; legend/dimensions in the margin.
- The deck name appears (deck option, default on) in a bottom band on card backs and
  the box front, whatever image is used (cover, custom back, logo
  fallback), with the text inside the 5 mm safe area.
- Optional ?marks=1 adds a 6 mm margin around each card page with crop
  marks outside the bleed (default off: POD printers want exact size).

reportlab ships with Odoo itself, so no extra dependency on the server.
Images are RGB (digital print shops accept RGB; convert to CMYK only if
the shop explicitly asks). Text uses Helvetica (built-in, latin-1).
"""
import io
import logging
import os

_logger = logging.getLogger(__name__)

try:
    from odoo import http
    from odoo.http import request
except ImportError:  # allow importing build_deck_pdf outside Odoo (tests)
    http = None
    request = None

MM = 72.0 / 25.4
CARD_W, CARD_H = 63 * MM, 88 * MM
BLEED = 3 * MM
PAGE_W, PAGE_H = CARD_W + 2 * BLEED, CARD_H + 2 * BLEED
SAFE = 5 * MM  # keep text at least this far from the trim edge

WHITE = (1, 1, 1)  # paper white: no ink spent on backgrounds
TEAL = (0.05, 0.45, 0.48)
CORAL = (0.94, 0.42, 0.35)
DARK = (0.16, 0.16, 0.18)


def _txt(s):
    s = s or ''
    for src, dst in (('\u2014', '-'), ('\u2013', '-'), ('\u2018', "'"),
                     ('\u2019', "'"), ('\u201c', '"'), ('\u201d', '"'),
                     ('\u2026', '...')):
        s = s.replace(src, dst)
    return s.encode('latin-1', 'replace').decode('latin-1')


def _wrap(c, text, font, size, max_width):
    from reportlab.pdfbase.pdfmetrics import stringWidth
    lines = []
    for paragraph in _txt(text).split('\n'):
        words, line = [], ''
        for word in paragraph.split():
            while stringWidth(word, font, size) > max_width and len(word) > 1:
                cut = len(word) - 1
                while cut > 1 and stringWidth(word[:cut], font,
                                              size) > max_width:
                    cut -= 1
                words.append(word[:cut])
                word = word[cut:]
            words.append(word)
        for word in words:
            trial = (line + ' ' + word).strip()
            if stringWidth(trial, font, size) <= max_width or not line:
                line = trial
            else:
                lines.append(line)
                line = word
        if line:
            lines.append(line)
    return lines


def _draw_centered(c, text, cx, cy, max_width, max_height,
                   font='Helvetica-Bold', start_size=15, color=DARK):
    """Draw wrapped text centered at (cx, cy), shrinking to fit."""
    size = start_size
    while size > 7:
        lines = _wrap(c, text, font, size, max_width)
        if len(lines) * size * 1.3 <= max_height:
            break
        size -= 1
    lines = _wrap(c, text, font, size, max_width)
    c.setFillColorRGB(*color)
    c.setFont(font, size)
    y = cy + (len(lines) * size * 1.3) / 2 - size
    for line in lines:
        c.drawCentredString(cx, y, line)
        y -= size * 1.3
    return size


def _draw_image_cover(c, image_bytes, x, y, w, h):
    """Draw image filling (x, y, w, h), center-cropped. True on success."""
    try:
        from reportlab.lib.utils import ImageReader
        reader = ImageReader(io.BytesIO(image_bytes))
        iw, ih = reader.getSize()
        scale = max(w / iw, h / ih)
        dw, dh = iw * scale, ih * scale
        c.saveState()
        path = c.beginPath()
        path.rect(x, y, w, h)
        c.clipPath(path, stroke=0, fill=0)
        c.drawImage(reader, x + (w - dw) / 2, y + (h - dh) / 2, dw, dh,
                        mask='auto')
        c.restoreState()
        return True
    except Exception:
        _logger.exception('print PDF: could not draw image')
        return False


_LOGO_CACHE = []


def _logo_bytes():
    """Relational Games logo bundled with the module (card-back/box
    fallback when a deck has no cover). None if the asset is missing."""
    if not _LOGO_CACHE:
        base = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            '..', 'static', 'img',
                            'relational-games-logo.png')
        data = None
        try:
            with open(base, 'rb') as fh:
                data = fh.read()
        except Exception:
            try:  # repo stores it base64-encoded (text-only push tooling)
                import base64
                with open(base + '.b64', 'rb') as fh:
                    data = base64.b64decode(fh.read())
            except Exception:
                _logger.exception('print PDF: logo asset missing %s', base)
        _LOGO_CACHE.append(data)
    return _LOGO_CACHE[0]


def _draw_image_contain(c, image_bytes, x, y, w, h):
    """Draw image fitted inside (x, y, w, h), keeping transparency."""
    try:
        from reportlab.lib.utils import ImageReader
        reader = ImageReader(io.BytesIO(image_bytes))
        iw, ih = reader.getSize()
        scale = min(w / iw, h / ih)
        dw, dh = iw * scale, ih * scale
        c.drawImage(reader, x + (w - dw) / 2, y + (h - dh) / 2, dw, dh,
                    mask='auto')
        return True
    except Exception:
        _logger.exception('print PDF: could not draw logo')
        return False


def _name_band_metrics(deck_name, text_width, bottom_safe):
    """Font size / lines / band height for the deck-name band.

    bottom_safe: distance from the band's bottom edge to the lowest text
    extent, so the name stays >= SAFE from the trim/fold edge. The band
    grows upwards for long names instead of shrinking text below 8 pt.
    """
    name = _txt(deck_name) or 'Relational Games'
    size = 14.0
    lines = _wrap(None, name, 'Helvetica-Bold', size, text_width)
    while len(lines) > 2 and size > 8:
        size -= 0.5
        lines = _wrap(None, name, 'Helvetica-Bold', size, text_width)
    text_h = len(lines) * size * 1.3
    band_h = max(20 * MM, bottom_safe + text_h + 4 * MM)
    return name, size, lines, text_h, band_h


def _draw_name_band(c, deck_name, x, y, w, text_width, bottom_safe):
    """Teal band with the deck name in white, always drawn (on top of any
    cover/back/logo image) so the name is present and legible whatever
    the image underneath. Returns the band height."""
    name, size, lines, text_h, band_h = _name_band_metrics(
        deck_name, text_width, bottom_safe)
    c.saveState()
    c.setFillColorRGB(*TEAL)
    if hasattr(c, 'setFillAlpha'):
        c.setFillAlpha(0.94)
    c.rect(x, y, w, band_h, stroke=0, fill=1)
    c.restoreState()
    c.setFillColorRGB(1, 1, 1)
    c.setFont('Helvetica-Bold', size)
    ty = y + bottom_safe + text_h - size
    for line in lines:
        c.drawCentredString(x + w / 2, ty, line)
        ty -= size * 1.3
    return band_h


def _crop_marks(c, ox, oy):
    """Crop marks at trim corners, in the margin outside the bleed."""
    c.saveState()
    c.setStrokeColorRGB(0, 0, 0)
    c.setLineWidth(0.25)
    gap, length = 1.5 * MM, 4 * MM
    for tx in (ox + BLEED, ox + BLEED + CARD_W):
        for ty in (oy + BLEED, oy + BLEED + CARD_H):
            sx = -1 if tx < ox + PAGE_W / 2 else 1
            sy = -1 if ty < oy + PAGE_H / 2 else 1
            c.line(tx + sx * gap, ty, tx + sx * (gap + length), ty)
            c.line(tx, ty + sy * gap, tx, ty + sy * (gap + length))
    c.restoreState()


def _face(c, deck_name, card, ox, oy):
    text = card.get('text') or ''
    image = card.get('image')
    drawn = False
    if image:
        if card.get('image_has_text_below') and text:
            img_h = PAGE_H * 0.64
            drawn = _draw_image_cover(c, image, ox, oy + PAGE_H - img_h,
                                      PAGE_W, img_h)
            if drawn:
                _draw_centered(c, text, ox + PAGE_W / 2,
                               oy + (PAGE_H - img_h) / 2,
                               CARD_W - 2 * SAFE, PAGE_H - img_h - 2 * SAFE,
                               start_size=13)
        else:
            # Image without "display text below image": image only,
            # the card text is not printed (it is already part of /
            # represented by the image). If the image cannot be drawn,
            # fall through to the text-only layout below.
            drawn = _draw_image_cover(c, image, ox, oy, PAGE_W, PAGE_H)
    if not drawn:
        # Text-only card: paper white, teal border inside the safe area.
        inset = BLEED + SAFE
        c.setStrokeColorRGB(*TEAL)
        c.setLineWidth(1.2)
        c.roundRect(ox + inset, oy + inset, PAGE_W - 2 * inset,
                    PAGE_H - 2 * inset, 4 * MM, stroke=1, fill=0)
        c.setFillColorRGB(*TEAL)
        c.setFont('Helvetica', 7.5)
        c.drawCentredString(ox + PAGE_W / 2, oy + PAGE_H - inset - 6 * MM,
                            _txt(deck_name)[:60])
        _draw_centered(c, text, ox + PAGE_W / 2, oy + PAGE_H / 2,
                       CARD_W - 2 * SAFE - 4 * MM, CARD_H - 30 * MM,
                       start_size=15)
        c.setFillColorRGB(*CORAL)
        c.circle(ox + PAGE_W / 2, oy + inset + 6 * MM, 1.6 * MM,
                 stroke=0, fill=1)


def _back(c, deck_name, cover, ox, oy, show_name=True):
    # No background fill: paper white shows through transparent artwork.
    # When the name is shown it sits in its own strip BELOW the image:
    # the image area shrinks, nothing is overlaid on the artwork.
    band_h = (_name_band_metrics(deck_name, CARD_W - 2 * SAFE,
                                 BLEED + SAFE)[4]
              if show_name else 0)
    drawn = bool(cover) and _draw_image_cover(
        c, cover, ox, oy + band_h, PAGE_W, PAGE_H - band_h)
    if not drawn:
        # No cover/back image: Relational Games logo on paper white,
        # above the name strip.
        inset = BLEED + SAFE
        logo = _logo_bytes()
        logo_y = oy + band_h + 8 * MM
        if not (logo and _draw_image_contain(
                c, logo, ox + inset, logo_y,
                PAGE_W - 2 * inset, oy + PAGE_H - inset - logo_y)):
            if show_name:
                _draw_centered(c, deck_name, ox + PAGE_W / 2,
                               oy + band_h + (PAGE_H - band_h) / 2,
                               CARD_W - 2 * SAFE - 4 * MM, 40 * MM,
                               start_size=17, color=TEAL)
        c.setFillColorRGB(*TEAL)
        c.setFont('Helvetica', 8)
        c.drawCentredString(ox + PAGE_W / 2, oy + band_h + 3 * MM,
                            'relationalgames.com')
    # Deck name strip below the image (unless the deck opted out);
    # text kept >= SAFE from trim.
    if show_name:
        _draw_name_band(c, deck_name, ox, oy, PAGE_W,
                        CARD_W - 2 * SAFE, BLEED + SAFE)


def _box_geometry(n_cards):
    """Tuck-box net dimensions in mm, for 63x88 mm cards (69x94 with
    bleed). Front/back get 2 mm clearance over the card trim size so the
    deck actually fits; depth grows with the card count (~0.35 mm/card).
    Returns a dict so tests/print shops can check the dieline maths."""
    depth = max(12.0, min(30.0, n_cards * 0.35 + 2.5))
    return {
        'width': 65.0,          # front/back panel width (63 card + 2)
        'height': 90.0,         # front/back/side panel height (88 + 2)
        'depth': depth,         # side panel width / box thickness
        'glue_flap': 12.0,      # side glue flap, after the back panel
        'tuck_flap': 16.0,      # closing flap beyond the top lid panel
        'bottom_glue': 12.0,    # glue flap beyond the bottom panel
        # Small dust flaps on top/bottom of BOTH side panels.
        'dust_flap': max(11.0, min(18.0, depth * 0.85)),
        'margin': 12.0,         # page margin holding the legend
    }


def _fill_polygon(c, points, color):
    path = c.beginPath()
    path.moveTo(*points[0])
    for point in points[1:]:
        path.lineTo(*point)
    path.close()
    c.saveState()
    c.setFillColorRGB(*color)
    c.drawPath(path, stroke=0, fill=1)
    c.restoreState()


def _draw_fitted_centred(c, text, cx, cy, max_w, start_size=10.0,
                         color=None):
    """One centred line, shrunk until it fits max_w (no overflow)."""
    text = _txt(text or '').strip()
    if not text:
        return
    from reportlab.pdfbase.pdfmetrics import stringWidth
    size = start_size
    while size > 5 and stringWidth(text, 'Helvetica-Bold', size) > max_w:
        size -= 0.5
    if stringWidth(text, 'Helvetica-Bold', size) > max_w:
        # Still too long at minimum size: ellipsize to fit.
        while text and stringWidth(text + '...', 'Helvetica-Bold',
                                   size) > max_w:
            text = text[:-1]
        text = (text + '...') if text else ''
        if not text:
            return
    c.saveState()
    c.setFillColorRGB(*(color or TEAL))
    c.setFont('Helvetica-Bold', size)
    c.drawCentredString(cx, cy - size * 0.35, text)
    c.restoreState()


def _box_page(c, deck_name, description, cover, n_cards,
              page_size=None, lang='pt', show_name=True,
              box_texts=None, box_back=None):
    """Tuck-box net (dieline), last page.

    Panel row, left to right: side, front, side, back, glue flap.
    Top: dust flaps on both side panels + lid panel on the front with a
    tuck flap beyond it (inserts inside the back). Bottom: dust flaps on
    both side panels + bottom panel on the front with a glue flap beyond
    it (glued inside the back). Solid line = cut, dashed line = fold.
    """
    g = _box_geometry(n_cards)
    W, H, D = g['width'] * MM, g['height'] * MM, g['depth'] * MM
    glue, tuck = g['glue_flap'] * MM, g['tuck_flap'] * MM
    bglue, dust = g['bottom_glue'] * MM, g['dust_flap'] * MM
    margin = g['margin'] * MM
    inset = min(3.5 * MM, D * 0.3)  # dust-flap trapezoid taper

    net_w = D + W + D + W + glue
    bottom_ext = D + bglue
    top_ext = D + tuck
    net_h = bottom_ext + H + top_ext
    if page_size:
        # Home A4 (landscape): same net, centred with printer-safe
        # margins. Net is 166-202 x 142-178mm depending on depth,
        # so it always fits 297x210mm at 100%.
        page_w, page_h = page_size
        ox = (page_w - net_w) / 2
        oy = max(margin, (page_h - net_h) / 2 - 4 * MM)
    else:
        page_w, page_h = net_w + 2 * margin, net_h + 2 * margin
        ox, oy = margin, margin
    c.setPageSize((page_w, page_h))
    side1_x = ox
    front_x = ox + D
    side2_x = front_x + W
    back_x = side2_x + D
    glue_x = back_x + W
    end_x = glue_x + glue
    mid_y = oy + bottom_ext          # bottom edge of the panel row
    top_y = mid_y + H                # top edge of the panel row
    lid_top = top_y + D              # lid panel / tuck flap hinge
    tuck_tip = lid_top + tuck
    bot_panel_y = mid_y - D          # bottom panel / glue flap hinge
    bot_tip = bot_panel_y - bglue

    # No coloured/white fills on flaps, lid, bottom or side panels:
    # transparent (paper) background to save ink. Only the cut/fold
    # lines and any configured text are printed there.
    box_texts = box_texts or {}
    _draw_fitted_centred(c, (box_texts.get('top') or '').strip(),
                         front_x + W / 2, top_y + D / 2,
                         W - 8 * MM, start_size=min(10.0, D / MM * 0.55))
    _draw_fitted_centred(c, (box_texts.get('bottom') or '').strip(),
                         front_x + W / 2, bot_panel_y + D / 2,
                         W - 8 * MM, start_size=min(10.0, D / MM * 0.55))

    # Front panel: cover image with the name strip below it (image
    # shrinks; the name is never overlaid on the artwork).
    band_h = (_name_band_metrics(deck_name, W - 2 * SAFE, SAFE)[4]
              if show_name else 0)
    if not (cover and _draw_image_cover(c, cover, front_x,
                                        mid_y + band_h, W, H - band_h)):
        logo = _logo_bytes()
        if logo:
            _draw_image_contain(c, logo, front_x + SAFE,
                                mid_y + band_h + 3 * MM,
                                W - 2 * SAFE, H - band_h - 6 * MM)
    if show_name:
        _draw_name_band(c, deck_name, front_x, mid_y, W,
                        W - 2 * SAFE, SAFE)
    # Back panel: configured image if any (transparency already
    # flattened onto paper white), otherwise name + description.
    # With an image, the deck name only appears if show_name, in its
    # own strip below the image (never overlaid).
    drawn_back = False
    if box_back:
        back_band_h = band_h if show_name else 0
        drawn_back = _draw_image_cover(
            c, box_back, back_x, mid_y + back_band_h, W,
            H - back_band_h)
        if drawn_back and show_name:
            _draw_name_band(c, deck_name, back_x, mid_y, W,
                            W - 2 * SAFE, SAFE)
    if not drawn_back:
        if show_name:
            _draw_centered(c, deck_name, back_x + W / 2,
                           top_y - 16 * MM, W - 2 * SAFE, 18 * MM,
                           start_size=13, color=TEAL)
        if description:
            _draw_centered(c, description, back_x + W / 2,
                           mid_y + H / 2, W - 2 * SAFE, 45 * MM,
                           font='Helvetica', start_size=9.5)
        c.setFillColorRGB(*TEAL)
        c.setFont('Helvetica', 8)
        c.drawCentredString(back_x + W / 2, mid_y + 8 * MM,
                            'relationalgames.com')
    # Side panels: rotated configured text (blank = blank),
    # shrunk/ellipsized to fit the panel height.
    for side_x, key in ((side1_x, 'left'), (side2_x, 'right')):
        text = (box_texts.get(key) or '').strip()
        c.saveState()
        c.translate(side_x + D / 2, mid_y + H / 2)
        c.rotate(90)
        _draw_fitted_centred(c, text, 0, 0, H - 12 * MM,
                             start_size=min(10.0, D / MM * 0.6))
        c.restoreState()
    # Flap labels (hidden once assembled; they tell the print shop and
    # whoever folds a proof what each flap is for).
    c.setFillColorRGB(0.45, 0.45, 0.45)
    c.setFont('Helvetica', 6)
    c.drawCentredString(front_x + W / 2, lid_top + tuck / 2 - 2,
                        'ABA DE FECHO - TUCK')
    c.drawCentredString(front_x + W / 2, bot_tip + bglue / 2 - 2,
                        'COLA - GLUE')
    for sx in (side1_x, side2_x):
        c.drawCentredString(sx + D / 2, top_y + dust / 2 - 2, 'ABA')
        c.drawCentredString(sx + D / 2, mid_y - dust / 2 - 2, 'ABA')
    c.saveState()
    c.translate(glue_x + glue / 2, mid_y + H / 2)
    c.rotate(90)
    c.setFont('Helvetica', 6)
    c.drawCentredString(0, -2, 'COLA - GLUE')
    c.restoreState()

    # Fold lines (dashed): panel hinges, dust-flap hinges, lid/tuck and
    # bottom/glue hinges.
    c.saveState()
    c.setStrokeColorRGB(0.45, 0.45, 0.45)
    c.setLineWidth(0.4)
    c.setDash(3, 3)
    for x in (front_x, side2_x, back_x, glue_x):
        c.line(x, mid_y, x, top_y)
    for sx in (side1_x, side2_x):
        c.line(sx, top_y, sx + D, top_y)
        c.line(sx, mid_y, sx + D, mid_y)
    c.line(front_x, top_y, front_x + W, top_y)
    c.line(front_x, mid_y, front_x + W, mid_y)
    c.line(front_x + 3 * MM, lid_top, front_x + W - 3 * MM, lid_top)
    c.line(front_x + 3 * MM, bot_panel_y,
           front_x + W - 3 * MM, bot_panel_y)
    c.setDash()
    # Cut line (solid): outline of the whole net.
    outline = [
        (side1_x, top_y), (side1_x + inset, top_y + dust),
        (side1_x + D - inset, top_y + dust), (front_x, top_y),
        (front_x, lid_top), (front_x + 3 * MM, lid_top),
        (front_x + 3 * MM, lid_top + 5 * MM),
        (front_x + 6 * MM, tuck_tip), (front_x + W - 6 * MM, tuck_tip),
        (front_x + W - 3 * MM, lid_top + 5 * MM),
        (front_x + W - 3 * MM, lid_top), (front_x + W, lid_top),
        (side2_x, top_y), (side2_x + inset, top_y + dust),
        (side2_x + D - inset, top_y + dust), (back_x, top_y),
        (glue_x, top_y), (end_x, top_y - 4 * MM),
        (end_x, mid_y + 4 * MM), (glue_x, mid_y), (back_x, mid_y),
        (side2_x + D - inset, mid_y - dust),
        (side2_x + inset, mid_y - dust), (side2_x, mid_y),
        (front_x + W, mid_y), (front_x + W, bot_panel_y),
        (front_x + W - 3 * MM, bot_panel_y),
        (front_x + W - 3 * MM, bot_panel_y - 5 * MM),
        (front_x + W - 6 * MM, bot_tip), (front_x + 6 * MM, bot_tip),
        (front_x + 3 * MM, bot_panel_y - 5 * MM),
        (front_x + 3 * MM, bot_panel_y), (front_x, bot_panel_y),
        (front_x, mid_y), (side1_x + D - inset, mid_y - dust),
        (side1_x + inset, mid_y - dust), (side1_x, mid_y),
    ]
    path = c.beginPath()
    path.moveTo(*outline[0])
    for point in outline[1:]:
        path.lineTo(*point)
    path.close()
    c.setStrokeColorRGB(0.15, 0.15, 0.15)
    c.setLineWidth(0.7)
    c.drawPath(path, stroke=1, fill=0)
    c.restoreState()

    # Legend + dimensions in the page margin, outside the cut area.
    c.setFillColorRGB(0.35, 0.35, 0.35)
    c.setFont('Helvetica-Bold', 8)
    en = (lang or '').startswith('en')
    c.drawString(margin, page_h - 7 * MM, _txt(
        'Tuck box - dieline' if en and page_size else
        'Caixa tuck - planificação' if page_size else
        'Caixa tuck - planificação / Tuck box - dieline'))
    c.setFont('Helvetica', 7.5)
    c.drawString(
        margin, page_h - 10.5 * MM,
        _txt(('Solid = cut, dashed = fold | front/back '
              '%.0fx%.0f, side %.1f (%d cards), glue %.0f, '
              'tuck %.0f, dust flaps %.1f mm' if en and page_size else
              'Contínua = corte, tracejada = vinco | frente/verso '
              '%.0fx%.0f, lateral %.1f (%d cartas), colagem %.0f, '
              'fecho %.0f, abas %.1f mm') % (
                 g['width'], g['height'], g['depth'], n_cards,
                 g['glue_flap'], g['tuck_flap'], g['dust_flap'])))
    if page_size:
        c.drawString(margin, 7 * MM, _txt(
            'Print at 100% on heavier paper. Cut the solid line, '
            'score/fold the dashed lines, glue the side and bottom '
            'flaps.' if en else
            'Imprime a 100% em papel grosso. Corta pela linha '
            'contínua, vinca/dobra nas tracejadas e cola as abas '
            'lateral e do fundo.'))
    c.showPage()


def build_deck_pdf(deck_name, description, cover_bytes, cards,
                   marks=False, include_box=True, back_bytes=None,
                   show_name=True, box_texts=None, box_back_bytes=None):
    """cards: list of {'text', 'image' (bytes or None),
    'image_has_text_below' (bool)}. Returns PDF bytes."""
    from reportlab.pdfgen import canvas
    buf = io.BytesIO()
    margin = 6 * MM if marks else 0
    page = (PAGE_W + 2 * margin, PAGE_H + 2 * margin)
    c = canvas.Canvas(buf, pagesize=page)
    c.setTitle(_txt(deck_name) + ' - print')
    for card in cards:
        c.setPageSize(page)
        _face(c, deck_name, card, margin, margin)
        if marks:
            _crop_marks(c, margin, margin)
        c.showPage()
        c.setPageSize(page)
        _back(c, deck_name,
              cover_bytes if back_bytes is None else back_bytes,
              margin, margin, show_name=show_name)
        if marks:
            _crop_marks(c, margin, margin)
        c.showPage()
    if include_box:
        _box_page(c, deck_name, description, cover_bytes, len(cards),
                  show_name=show_name, box_texts=box_texts,
                  box_back=box_back_bytes)
    c.save()
    return buf.getvalue()


A4_W, A4_H = 210 * MM, 297 * MM


def _draw_card_cell(c, draw, x, y):
    """Draw a print-shop card page scaled into a 63x88mm home cell."""
    c.saveState()
    c.translate(x, y)
    c.scale(CARD_W / PAGE_W, CARD_H / PAGE_H)
    draw(0, 0)
    c.restoreState()


def _cut_lines(c, x0, y0, cols=3, rows=3):
    c.saveState()
    c.setStrokeColorRGB(0.55, 0.55, 0.55)
    c.setLineWidth(0.35)
    for i in range(cols + 1):
        x = x0 + i * CARD_W
        c.line(x, y0, x, y0 + rows * CARD_H)
    for j in range(rows + 1):
        y = y0 + j * CARD_H
        c.line(x0, y, x0 + cols * CARD_W, y)
    c.restoreState()


def build_home_pdf(deck_name, description, cover_bytes, cards,
                   back_bytes=None, lang='pt', show_name=True,
                   box_texts=None, box_back_bytes=None):
    """A4 home printing: instructions, then front/back sheets.

    3x3 cards of 63x88mm per A4 page. Backs are mirrored
    horizontally so duplex printing flipping on the long edge aligns
    each back with its front.
    """
    from reportlab.pdfgen import canvas
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(A4_W, A4_H))
    en = (lang or '').startswith('en')
    c.setTitle(_txt(deck_name) + (' - print at home (A4)' if en
                                  else ' - imprimir em casa (A4)'))
    # Instructions page.
    _draw_centered(c, deck_name, A4_W/2, A4_H - 38*MM, 170*MM, 30*MM,
                   start_size=24, color=TEAL)
    lines = ([
        'Print at home (A4)', '',
        'Print double-sided, flip on long edge, at 100% scale',
        '(do not use "fit to page").', '',
        'Each sheet has 9 cards (63 x 88 mm): fronts, then backs.',
        'Cut along the grey lines.',
        'Heavier paper (200-300 g/m2) works best.',
        'The last page is a tuck box for the deck.',
    ] if en else [
        'Imprimir em casa (A4)', '',
        'Imprime frente e verso, virar pela margem longa,',
        'à escala de 100% (sem "ajustar à página").', '',
        'Cada folha tem 9 cartas (63 x 88 mm): frentes, depois versos.',
        'Corta pelas linhas cinzentas.',
        'Papel mais grosso (200-300 g/m2) resulta melhor.',
        'A última página é a caixa do baralho.',
    ])
    c.setFillColorRGB(*DARK); c.setFont('Helvetica', 13)
    y = A4_H - 75*MM
    for line in lines:
        c.drawCentredString(A4_W/2, y, _txt(line)); y -= 8*MM
    if description:
        _draw_centered(c, description, A4_W/2, 70*MM, 160*MM, 55*MM,
                       font='Helvetica', start_size=11)
    c.showPage()
    x0 = (A4_W - 3 * CARD_W) / 2
    y0 = (A4_H - 3 * CARD_H) / 2
    back = cover_bytes if back_bytes is None else back_bytes
    for start in range(0, len(cards), 9):
        chunk = cards[start:start + 9]
        for backs in (False, True):
            c.setPageSize((A4_W, A4_H))
            for i, card in enumerate(chunk):
                col, row = i % 3, 2 - (i // 3)
                if backs:
                    col = 2 - col  # mirror for long-edge duplex
                x, y = x0 + col * CARD_W, y0 + row * CARD_H
                if backs:
                    _draw_card_cell(c, lambda ox, oy: _back(c, deck_name, back, ox, oy, show_name=show_name), x, y)
                else:
                    _draw_card_cell(c, lambda ox, oy, card=card: _face(c, deck_name, card, ox, oy), x, y)
            _cut_lines(c, x0, y0)
            c.showPage()
    # Final page: tuck box on A4 landscape, same geometry/artwork
    # (cover or card back, deck name on the front if enabled).
    _box_page(c, deck_name, description, cover_bytes or back,
              len(cards), page_size=(A4_H, A4_W), lang=lang,
              show_name=show_name, box_texts=box_texts,
              box_back=box_back_bytes)
    c.save()
    return buf.getvalue()


def _rasterize_svg(data):
    """SVG bytes -> PNG bytes (reportlab cannot draw SVG). None if no
    converter is available. cairosvg preferred; svglib fallback."""
    # Common case here: SVG wrapping an embedded raster image
    # (<image href="data:image/jpeg;base64,...">) - extract it directly,
    # no converter needed.
    import base64
    import re
    m = re.search(rb'data:image/(?:jpeg|png|webp);base64,([A-Za-z0-9+/=\s]+)',
                  data)
    if m:
        try:
            return base64.b64decode(m.group(1))
        except Exception:
            pass
    try:
        import cairosvg
        return cairosvg.svg2png(bytestring=data, output_width=750,
                                output_height=1050)
    except ImportError:
        pass
    except Exception:
        _logger.exception('print PDF: cairosvg failed')
        return None
    try:
        from svglib.svglib import svg2rlg
        from reportlab.graphics import renderPM
        drawing = svg2rlg(io.BytesIO(data))
        if drawing is None:
            return None
        scale = max(750 / drawing.width, 1050 / drawing.height)
        drawing.width *= scale
        drawing.height *= scale
        drawing.scale(scale, scale)
        return renderPM.drawToString(drawing, fmt='PNG')
    except Exception:
        _logger.exception('print PDF: SVG rasterize failed '
                          '(install cairosvg)')
        return None


def _flatten_image(data):
    """Composite transparency onto white and normalise colour mode.

    ReportLab can render transparent PNGs (e.g. a card-back logo) on
    black when the alpha is not honoured; flattening with Pillow
    (shipped with Odoo) makes the printed result predictable while
    preserving the artwork colours. CMYK/palette images become RGB.
    Returns the original bytes if Pillow cannot read them."""
    if not data:
        return data
    try:
        from PIL import Image
        img = Image.open(io.BytesIO(data))
        img.load()
        has_alpha = (img.mode in ('RGBA', 'LA')
                     or (img.mode == 'P' and 'transparency' in img.info))
        if not has_alpha and img.mode in ('RGB', 'L'):
            return data
        if has_alpha:
            rgba = img.convert('RGBA')
            bg = Image.new('RGBA', rgba.size,
                           (255, 255, 255, 255))
            img = Image.alpha_composite(bg, rgba).convert('RGB')
        else:
            img = img.convert('RGB')
        out = io.BytesIO()
        img.save(out, format='PNG')
        return out.getvalue()
    except Exception:
        _logger.exception('print PDF: image flatten failed')
        return data


def _normalize_image(data):
    if data and b'<svg' in data[:2048].lower():
        data = _rasterize_svg(data)
    return _flatten_image(data)


def _usable_image(data):
    if not data:
        return None
    try:
        from PIL import Image
        img = Image.open(io.BytesIO(data))
        img.verify()
        return data
    except Exception:
        return None


def _fetch_image(record, binary_field='image', url_field='url'):
    """Usable image bytes from binary field, else URL.

    A stale/invalid binary value must not block the URL fallback
    (deck 109: cover binary worked, card images only via URL)."""
    import base64
    raw = getattr(record, binary_field, None)
    if raw:
        try:
            data = _usable_image(_normalize_image(base64.b64decode(raw)))
            if data:
                return data
            _logger.warning('print PDF: unusable binary image on %s %s, '
                            'falling back to URL', record._name, record.id)
        except Exception:
            _logger.exception('print PDF: binary image failed, '
                              'falling back to URL')
    url = getattr(record, url_field, None)
    if url and url.startswith('/rg-images/'):
        # Private-repo proxy URL: fetch from GitHub with the token,
        # a plain HTTP GET has no host/access for it.
        data = record.env['carddecks.images.github'].fetch(
            url[len('/rg-images/'):])
        if data:
            return _usable_image(_normalize_image(data))
        return None
    if url:
        import requests
        headers = {'User-Agent': 'RelationalGames print PDF',
                   'Accept': 'image/*,*/*;q=0.8'}
        for attempt in range(2):
            try:
                resp = requests.get(url, timeout=(3, 20), headers=headers)
                if resp.status_code == 200 and resp.content:
                    data = _usable_image(_normalize_image(resp.content))
                    if data:
                        return data
                    _logger.warning('print PDF: unusable image from %s '
                                    '(%s bytes, %s)', url,
                                    len(resp.content),
                                    resp.headers.get('Content-Type'))
                    return None
                _logger.warning('print PDF: image fetch %s -> HTTP %s',
                                url, resp.status_code)
            except Exception:
                _logger.exception('print PDF: image fetch failed %s '
                                  '(attempt %s)', url, attempt + 1)
    return None


if http is not None:

    class PrintPdfController(http.Controller):

        @http.route(['/deck/<int:deck_id>/print-pdf',
                     '/my/deck/<int:deck_id>/print-pdf'], type='http',
                    auth='public', website=True)
        def deck_print_pdf(self, deck_id, marks=None, mode=None, **kwargs):
            env = request.env
            deck = env['carddecks.deck'].sudo().browse(deck_id)
            if not deck.exists():
                return request.redirect('/decks')
            if env.user._is_public():
                # Visitors must register/log in first, then come
                # straight back to the PDF.
                return request.redirect(
                    '/web/login?redirect=/deck/%d/print-pdf%s'
                    % (deck.id, '?mode=home' if mode == 'home' else ''))
            if deck.pdf_download_state(env.user) != 'allowed':
                # Refused (incl. for-sale deck not bought): no PDF,
                # and no download is logged.
                return request.redirect('/decks')
            cards = env['carddecks.card'].sudo().search(
                [('deck', '=', deck.id)], order='id')
            data = [{
                'text': card.cardText or '',
                'image': _fetch_image(card),
                'image_has_text_below': bool(card.image_has_text_below),
            } for card in cards]
            if deck.card_back_use_cover:
                back = None  # reuse cover
            else:
                back = _fetch_image(deck, 'card_back_image',
                                    'card_back_url') or b''
            cover = _fetch_image(deck)
            # With a back/cover image the name is hidden unless the
            # owner explicitly enabled it; without an image the name
            # is always shown (otherwise the back would be blank).
            show_name = bool(deck.print_show_deck_name
                             or not (cover or back or deck.card_back_use_cover))
            box_texts = {
                'left': deck.print_box_left_text or '',
                'right': deck.print_box_right_text or '',
                'top': deck.print_box_top_text or '',
                'bottom': deck.print_box_bottom_text or '',
            }
            # Box back panel image, per deck option.
            box_source = getattr(deck, 'print_box_back_source', 'custom')
            if box_source == 'cover':
                box_back = cover
            elif box_source == 'card_back':
                box_back = cover if back is None else (back or None)
            elif box_source == 'custom':
                box_back = _fetch_image(deck, 'print_box_back_image',
                                        'print_box_back_url')
            else:
                box_back = None
            home = mode == 'home'
            _lang = getattr(request, 'lang', None)
            lang_code = (getattr(_lang, 'code', None)
                         or env.context.get('lang') or '')
            if home:
                pdf = build_home_pdf(deck.name or '',
                                     deck.description or '',
                                     cover, data,
                                     back_bytes=back, lang=lang_code,
                                     show_name=show_name,
                                     box_texts=box_texts,
                                     box_back_bytes=box_back)
            else:
                pdf = build_deck_pdf(deck.name or '',
                                     deck.description or '',
                                     cover, data,
                                     marks=bool(marks), back_bytes=back,
                                     show_name=show_name,
                                     box_texts=box_texts,
                                     box_back_bytes=box_back)
            # Log the successful export (owner/admin included).
            # Refused attempts never reach here. A logging failure
            # must not break the download itself.
            try:
                env['carddecks.pdf.download'].sudo().create({
                    'user_id': env.user.id,
                    'deck_id': deck.id,
                    'deck_name': deck.name or '',
                    'lang': lang_code,
                    'mode': 'home' if home else 'print_shop',
                    'with_crop_marks': bool(marks),
                    'card_count': len(cards),
                })
            except Exception:
                _logger.exception('print PDF: download log failed')
            filename = 'baralho-%d-%s.pdf' % (deck.id, 'casa-a4' if home else 'grafica')
            return request.make_response(pdf, headers=[
                ('Content-Type', 'application/pdf'),
                ('Content-Disposition',
                 'attachment; filename="%s"' % filename),
            ])

        @http.route('/my/deck/<int:deck_id>/card-back', type='http',
                    auth='user', website=True, methods=['POST'], csrf=True)
        def deck_card_back_save(self, deck_id, **kwargs):
            import base64
            env = request.env
            deck = env['carddecks.deck'].sudo().browse(deck_id)
            if not deck.exists() or (
                    deck.creator_user_id.id != env.user.id
                    and not env.user.has_group('base.group_system')):
                return request.redirect('/my/decks')
            vals = {
                'pdf_download_disabled': bool(kwargs.get('pdf_download_disabled')),
                'card_back_use_cover': bool(kwargs.get('card_back_use_cover')),
                'print_show_deck_name': bool(
                    kwargs.get('print_show_deck_name')),
                'card_back_url': (kwargs.get('card_back_url') or '').strip()
                or False,
                'print_box_left_text': (
                    kwargs.get('print_box_left_text') or '').strip()
                or False,
                'print_box_right_text': (
                    kwargs.get('print_box_right_text') or '').strip()
                or False,
                'print_box_top_text': (
                    kwargs.get('print_box_top_text') or '').strip()
                or False,
                'print_box_bottom_text': (
                    kwargs.get('print_box_bottom_text') or '').strip()
                or False,
                'print_box_back_source': (
                    kwargs.get('print_box_back_source')
                    if kwargs.get('print_box_back_source') in (
                        'none', 'cover', 'card_back', 'custom')
                    else 'none'),
                'print_box_back_url': (
                    kwargs.get('print_box_back_url') or '').strip()
                or False,
            }
            upload = kwargs.get('card_back_file')
            if upload is not None and getattr(upload, 'filename', ''):
                vals['card_back_image'] = base64.b64encode(upload.read())
            box_upload = kwargs.get('print_box_back_file')
            if box_upload is not None and getattr(
                    box_upload, 'filename', ''):
                vals['print_box_back_image'] = base64.b64encode(
                    box_upload.read())
                vals['print_box_back_source'] = 'custom'
            if kwargs.get('print_box_back_clear'):
                vals['print_box_back_image'] = False
            deck.write(vals)
            return request.redirect('/my/deck/%d/edit' % deck.id)
