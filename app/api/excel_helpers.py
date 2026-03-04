"""
Excel export helper functions for wall quantity statistics.

Extracted from app.py to reduce file size. These functions handle:
- Wall thickness parsing from category names
- Layer classification (outer/inner/other walls)
- Excel worksheet formatting with openpyxl

No Flask dependencies -- pure data transformation and formatting.
"""
import re


def extract_thickness_cm(name):
    """From category name parse wall thickness (cm), e.g. '15cm外牆' -> 15. Returns None if not found."""
    m = re.search(r'(\d+(?:\.\d+)?)\s*cm', name, re.IGNORECASE)
    return float(m.group(1)) if m else None


def classify_layer(name):
    """
    Classify by category name, return (section, row_label, sub_label).
    section: '外牆' | '內牆' | '其他'
    row_label: final row name (with thickness prefix, e.g. '15cm外牆')
    sub_label: '梁下' | '版下' | ''
    """
    t = extract_thickness_cm(name)
    tcm = f"{int(t)}cm" if t is not None and t == int(t) else (f"{t}cm" if t is not None else "")

    if '帷幕' in name:
        return ('外牆', '帷幕外牆', '')
    if '連續壁' in name:
        return ('外牆', f"{tcm}連續壁" if tcm else '連續壁', '')
    if '外牆' in name:
        return ('外牆', f"{tcm}外牆" if tcm else '外牆', '')
    if '輕隔間' in name:
        return ('內牆', '輕隔間', '')
    if '輕質灌漿' in name:
        return ('內牆', '輕質灌漿牆', '')
    if '內牆' in name:
        sub = '梁下' if '梁下' in name else ('版下' if '版下' in name else '')
        label = f"{tcm}RC內牆" if tcm else 'RC內牆'
        return ('內牆', label, sub)
    if '陽台' in name:
        return ('其他', '陽台牆', '')
    if 'RC' in name or '剪力' in name:
        return ('其他', f"{tcm}RC(剪力)牆" if tcm else 'RC(剪力)牆', '')
    return ('其他', name, '')


def build_excel_sheet(ws, layers, category_meta):
    """
    Write wall quantity statistics to an openpyxl worksheet (fixed format).
    layers: [{"layer": str, "centerlineLengthM": float}]
    category_meta: {category_name: {"wall_thickness": float|None, "height_formula": str|None}}

    Fixed row layout (minimum):
    Row 1-4:   Title and headers
    Row 5:     Blank row
    Row 6-10:  Floor slabs (min 5 rows)
    Row 11:    Blank row
    Row 12:    Outer wall section header
    Row 13-16: Outer wall data (min 4 rows)
    Row 17:    Blank row
    Row 18:    Inner wall section header
    Row 19:    Below-beam RC inner wall
    Row 20:    Below-slab RC inner wall
    Row 21:    Light partition (fixed)
    Row 22:    Light grout wall (fixed)
    Row 23:    Balcony wall (fixed, no blank row before inner wall)
    Row 24+:   Other types
    """
    from openpyxl.styles import PatternFill, Font, Alignment, Border, Side

    # -- Styles --
    RED_FILL     = PatternFill("solid", fgColor="CC0000")
    GRAY_FILL    = PatternFill("solid", fgColor="D9D9D9")
    SECTION_FILL = PatternFill("solid", fgColor="F2F2F2")
    WHITE_FONT   = Font(bold=True, color="FFFFFF", size=12)
    BOLD         = Font(bold=True)
    SMALL        = Font(size=9, italic=True, color="595959")
    SECT_FONT    = Font(bold=True, italic=True)

    thin   = Side(style='thin')
    BORDER = Border(left=thin, right=thin, top=thin, bottom=thin)
    CENTER = Alignment(horizontal='center', vertical='center')
    LEFT   = Alignment(horizontal='left', vertical='center')

    NUM_COLS = 5  # A ~ E

    # -- Helper writers --
    def _border_row(r):
        for c in range(1, NUM_COLS + 1):
            ws.cell(row=r, column=c).border = BORDER

    def _blank_row(r):
        _border_row(r)

    def _section_header(r, label):
        cell = ws.cell(row=r, column=1, value=label)
        cell.font = SECT_FONT
        cell.fill = SECTION_FILL
        cell.alignment = LEFT
        cell.border = BORDER
        for c in range(2, NUM_COLS + 1):
            sc = ws.cell(row=r, column=c)
            sc.fill = SECTION_FILL
            sc.border = BORDER

    def _data_row(r, label='', length='', thickness='',
                  unit_weight='---', height='---'):
        ws.cell(row=r, column=1, value=label).border = BORDER
        ws.cell(row=r, column=1).alignment = LEFT

        disp_len = round(length, 2) if isinstance(length, (int, float)) and length > 0 else ''
        ws.cell(row=r, column=2, value=disp_len).border = BORDER
        ws.cell(row=r, column=2).alignment = CENTER

        ws.cell(row=r, column=3, value=thickness or '').border = BORDER
        ws.cell(row=r, column=3).alignment = CENTER

        ws.cell(row=r, column=4, value=unit_weight).border = BORDER
        ws.cell(row=r, column=4).alignment = CENTER

        ws.cell(row=r, column=5, value=height).border = BORDER
        ws.cell(row=r, column=5).alignment = CENTER

    # -- Rows 1-4: Fixed headers --
    ws.merge_cells('A1:E1')
    c = ws['A1']
    c.value = '請輸入下表資訊'
    c.fill = RED_FILL; c.font = WHITE_FONT; c.alignment = CENTER; c.border = BORDER

    ws.merge_cells('B2:E2')
    ws['A2'].value = ''; ws['A2'].border = BORDER
    c = ws['B2']
    c.value = '牆板資訊'
    c.fill = GRAY_FILL; c.font = BOLD; c.alignment = CENTER; c.border = BORDER

    for col, h in enumerate(['', '面積/牆長', '版厚/牆厚', '單位重', '女兒牆高'], 1):
        c = ws.cell(row=3, column=col, value=h)
        c.font = BOLD; c.alignment = CENTER; c.border = BORDER

    for col, u in enumerate(['', 'm2/m', 'cm', 'tf/m2', 'm'], 1):
        c = ws.cell(row=4, column=col, value=u)
        c.font = SMALL; c.alignment = CENTER; c.border = BORDER

    # -- Row 5: Blank --
    _blank_row(5)

    # -- Rows 6-10: Floor slabs (min 5 rows) --
    _section_header(6, '樓板：')
    for r in range(7, 11):
        _data_row(r, '', '', '', '---', '---')

    # -- Row 11: Blank --
    _blank_row(11)

    # -- Classify layers --
    outer_items = []            # 外牆
    inner_beam_items = []       # 梁下 RC 內牆
    inner_slab_items = []       # 版下 RC 內牆
    light_partition_len = 0.0   # 輕隔間 total length
    light_grout_len = 0.0       # 輕質灌漿牆 total length
    balcony_items = []          # 陽台牆
    other_items = []            # 剪力牆 etc.

    for item in layers:
        name = item.get('layer', '')
        length = item.get('centerlineLengthM', 0)
        frontend_category = item.get('category', '') or ''

        section, row_label, sub_label = classify_layer(name)

        # Prefer frontend-assigned category classification (外牆/內牆/其他)
        if frontend_category in ('外牆', '內牆', '其他'):
            section = frontend_category

        t = extract_thickness_cm(name)
        if t is None and name in category_meta:
            wt = category_meta[name].get('wall_thickness')
            if wt:
                t = wt / 10.0  # mm -> cm

        entry = {
            'name': name,
            'row_label': row_label,
            'length': length,
            'thickness': round(t, 1) if t is not None else None,
        }

        if section == '外牆':
            outer_items.append(entry)
        elif section == '內牆':
            if '輕隔間' in name:
                light_partition_len += length
            elif '輕質灌漿' in name:
                light_grout_len += length
            elif sub_label == '梁下':
                inner_beam_items.append(entry)
            elif sub_label == '版下':
                inner_slab_items.append(entry)
            else:
                # RC 內牆 without explicit 梁下/版下 -> default to 梁下
                inner_beam_items.append(entry)
        elif section == '其他':
            if '陽台' in name:
                h = 1.2  # default height
                if name in category_meta:
                    hf = category_meta[name].get('height_formula', '')
                    try:
                        hv = float(hf)
                        h = round(hv / 1000.0, 3) if hv > 10 else round(hv, 3)
                    except (ValueError, TypeError):
                        pass
                entry['height'] = h
                if entry['thickness'] is None:
                    entry['thickness'] = 12  # default 12 cm
                balcony_items.append(entry)
            else:
                other_items.append(entry)

    # -- Row 12: 外牆 section header --
    _section_header(12, '外牆：')

    # -- Rows 13+: 外牆 data (min 4 rows) --
    row = 13
    for entry in outer_items:
        is_curtain = '帷幕' in entry['name']
        _data_row(
            row,
            label=entry['row_label'],
            length=entry['length'],
            thickness='' if is_curtain else (entry['thickness'] or ''),
            unit_weight=0.1 if is_curtain else '---',
            height='---',
        )
        row += 1
    # Pad to min 4 data rows (rows 13-16)
    while row < 17:
        _data_row(row)
        row += 1

    # -- Blank row after 外牆 --
    _blank_row(row)
    row += 1

    # -- 內牆 section header --
    _section_header(row, '內牆：')
    row += 1

    # -- 梁下 RC 內牆 (at least 1 row) --
    if inner_beam_items:
        for entry in inner_beam_items:
            _data_row(row, entry['row_label'], entry['length'],
                      entry['thickness'] or '', '---', '---')
            row += 1
    else:
        _data_row(row, '梁下RC內牆', '', '', '---', '---')
        row += 1

    # -- 版下 RC 內牆 (at least 1 row) --
    if inner_slab_items:
        for entry in inner_slab_items:
            _data_row(row, entry['row_label'], entry['length'],
                      entry['thickness'] or '', '---', '---')
            row += 1
    else:
        _data_row(row, '版下RC內牆', '', '', '---', '---')
        row += 1

    # -- 輕隔間 (always present) --
    _data_row(row, '輕隔間',
              light_partition_len if light_partition_len > 0 else '',
              '---', 0.1, '---')
    row += 1

    # -- 輕質灌漿牆 (always present) --
    _data_row(row, '輕質灌漿牆',
              light_grout_len if light_grout_len > 0 else '',
              '---', 0.12, '---')
    row += 1

    # -- 陽台牆 (always present, NO blank row before) --
    if balcony_items:
        for entry in balcony_items:
            _data_row(row, '陽台牆', entry['length'],
                      entry['thickness'], '---', entry['height'])
            row += 1
    else:
        _data_row(row, '陽台牆', '', 12, '---', 1.2)
        row += 1

    # -- Other custom types (剪力牆 etc.) --
    for entry in other_items:
        _data_row(row, entry['row_label'], entry['length'],
                  entry['thickness'] or '', '---', '---')
        row += 1

    # -- Column widths --
    ws.column_dimensions['A'].width = 22
    ws.column_dimensions['B'].width = 14
    ws.column_dimensions['C'].width = 12
    ws.column_dimensions['D'].width = 10
    ws.column_dimensions['E'].width = 12
    ws.row_dimensions[1].height = 22

    return row
