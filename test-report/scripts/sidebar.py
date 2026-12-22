"""Page-aware PDF navigation. Coordinates are PDF points from the top left."""
import unicodedata
import pymupdf as fitz

PANEL = (14, 40, 148, 796)
CONTENT_TOP, CONTENT_BOTTOM = 60, 776


def wrap_label(label, font, size, width):
    # Measure using bold so the same breaks fit both active and inactive pages.
    lines, current = [], ''
    for ch in label:
        if current and font.text_length(current + ch, fontsize=size) > width:
            lines.append(current)
            current = ''
        current += ch
    if current:
        lines.append(current)
    return lines or ['']


def plan_sidebar(nav, bold_font):
    """Keep readable fixed type sizes and adaptive spacing, always top aligned."""
    rows = []
    page_width = max((bold_font.text_length(str(e['page']), fontsize=8.5) for e in nav), default=6)
    number_right = 138
    label_right = number_right - page_width - 10
    for index, entry in enumerate(nav):
        size = 9 if entry['level'] == 0 else 8.5
        x = 24 + 8 * entry['level']
        lines = wrap_label(entry['label'], bold_font, size, label_right - x)
        leading = 14 if entry['level'] == 0 else 13
        height = 12 + leading * len(lines)
        rows.append(dict(index=index, label=entry['label'], lines=lines, x=x,
                         size=size, leading=leading, height=height,
                         number_right=number_right, number_size=8.5))
    weights = [1 if nav[i]['level'] == 0 else .5 for i in range(1, len(nav))]
    available = CONTENT_BOTTOM - CONTENT_TOP
    used = sum(row['height'] for row in rows)
    if used + 4 * sum(weights) > available:
        raise ValueError('目录在可读字号下超出侧栏高度，请合理合并章节或缩短标题')
    gap = min(54, (available - used) / sum(weights)) if weights else 0
    y = CONTENT_TOP
    for i, row in enumerate(rows):
        row['top'] = y
        row['bottom'] = y + row['height']
        row['baseline'] = y + 6 + row['size']
        y = row['bottom'] + (gap * weights[i] if i < len(weights) else 0)
    return rows


def draw_sidebar(page, nav, rows, active_indices, regular_font, bold_font):
    page.draw_rect(fitz.Rect(PANEL), color=None, fill=(.92, .92, .92))
    for row, entry in zip(rows, nav):
        active = row['index'] in active_indices
        font = bold_font if active else regular_font
        color = (.10, .22, .34) if active else (.32, .37, .43)
        if active:
            page.draw_rect(fitz.Rect(19, row['top'], 143, row['bottom']),
                           color=None, fill=(.87, .92, .97))
            page.draw_rect(fitz.Rect(19, row['top'] + 5, 21, row['bottom'] - 5),
                           color=None, fill=(.18, .38, .58))
        writer = fitz.TextWriter(page.rect)
        for j, line in enumerate(row['lines']):
            writer.append((row['x'], row['baseline'] + j * row['leading']),
                          line, font=font, fontsize=row['size'])
        number = str(entry['page'])
        x = row['number_right'] - font.text_length(number, fontsize=row['number_size'])
        writer.append((x, row['baseline']), number, font=font, fontsize=row['number_size'])
        writer.write_text(page, color=color)
        page.insert_link({'kind': fitz.LINK_GOTO,
                          'from': fitz.Rect(19, row['top'], 143, row['bottom']),
                          'page': entry['page'] - 1,
                          'to': fitz.Point(165, max(42, 841.89 - entry['y'] - 25))})


def check_sidebar(pdf, rows, active_by_page):
    """Inspect the saved PDF's text/font/bounds, not only the drawing intent."""
    findings = []
    normalize = lambda s: ''.join(unicodedata.normalize('NFKC', s).split())
    for page in pdf:
        spans = [span for block in page.get_text('dict')['blocks']
                 for line in block.get('lines', []) for span in line['spans']
                 if span['bbox'][0] < 148]
        for row in rows:
            text_spans = [s for s in spans if row['top'] - 1 <= s['origin'][1] <= row['bottom'] + 1]
            active = row['index'] in active_by_page.get(page.number + 1, set())
            actual = ''.join(s['text'] for s in text_spans)
            if normalize(row['label']) not in normalize(actual):
                findings.append(dict(page=page.number + 1, index=row['index'], issue='label missing/clipped'))
            if not text_spans or any(('Bold' in s['font']) != active for s in text_spans):
                findings.append(dict(page=page.number + 1, index=row['index'], issue='incorrect active font'))
            for span in text_spans:
                x0, y0, x1, y1 = span['bbox']
                if x0 < 21 or x1 > 140 or y0 < row['top'] - 2 or y1 > row['bottom'] + 2:
                    findings.append(dict(page=page.number + 1, index=row['index'], issue='text outside row'))
        if len(page.get_links()) != len(rows):
            findings.append(dict(page=page.number + 1, issue='missing row link'))
    return findings

