"""Fix narrow Chinese GUI labels and localize options without changing cvar values."""

import re
import struct


WINDOW = re.compile(rb'(?i)\b(windowdef|choicedef)[ \t]+(\w+)\s*\{')
BRACE = re.compile(rb'"(?:\\.|[^"\\])*"|[{}]')


def measured_width(text, index, font, scale):
    size = 12 if scale <= 0.30 else 24 if scale <= 0.60 else 48
    family = f'{font}/' if font else ''
    archive, entry = index[f'fonts/english/{family}fontimage_{size}.dat']
    glyphs = archive.read(entry)
    factor, = struct.unpack_from('<f', glyphs, 256 * 80)
    total = 0
    for char in re.sub(r'\^[0-9]', '', text):
        code = ord(char)
        total += 43 if code > 127 else struct.unpack_from('<i', glyphs, code * 80 + 16)[0] * factor
    return total * scale


CHOICE_TEXT = {
    b'NO': '否',
    b'YES': '是',
    b'BILINEAR': '双线性',
    b'TRILINEAR': '三线性',
    b'Auto': '自动',
    b'MOUSELOOK': '鼠标视角',
    b'DIRECT': '直接操控',
}
CHOICE_KEYS = {label: f'#str_{190100 + i}'.encode('ascii')
               for i, label in enumerate(CHOICE_TEXT)}
CHOICE_LISTS = {
    b'NO;YES', b'YES;NO', b'NO;2x;4x;8x;16x', b'NO;2x;4x;8x',
    b'BILINEAR;TRILINEAR', b'4:3;16:9;16:10;21:9;Auto', b'MOUSELOOK;DIRECT',
}

# Each rule covers a named visual family, including its alternate and hover states.
# Counts are for the supported Steam build and guard against stale selectors.
LAYOUTS = {
    'guis/hud.gui': [
        (rb'tab(?:_(?:orange|blue|glow)|flash)?', 5, '0.32'),
        (rb'f1(?:_(?:orange|blue|on))?', 4, '0.29'),
        (rb'f[345](?:_(?:orange|blue))?', 9, '0.32'),
        (rb'weapon[0-9]text', 10, '0.40'),
        (rb'ammo_ammounttext', 1, '0.31'),
        (rb'camstatus', 1, '0.35'),
        (rb'mapbuttons_(?:button|wheel)', 2, '0.32'),
        (rb'message[0-2]_color', 3, '0.39'),
        (rb'casertextobj_value', 1, '0.34'),
    ],
    'guis/mainmenu.gui': [
        (rb'tooltip_(?:credits|moregames|shutdown)', 3, '0.28'),
        (rb'icon_(?:return|lastsaved|campaign|extras|mods|options|reportabug)_text', 7, '0.34'),
        (rb'titlebar_text', 12, '0.39'),
        (rb'extrasList_\w+', 11, '0.36'),
        (rb'button_workshop', 1, '0.35'),
        (rb'reportabug_description', 1, '0.40'),
        (rb'sendbutton', 1, '0.40'),
    ],
    'guis/map/satsuma.gui': [(rb'month', 12, '0.34')],
    'guis/takenotes.gui': [(rb'(?:esc|enter)window', 2, '0.35')],
    'guis/deckgui.gui': [(rb'network_no', 1, '0.34')],
    'guis/savestation.gui': [(rb'text2', 1, '2.15')],
}


def property_match(body, key):
    return re.search(rb'(?mi)^([ \t]*' + key + rb'[ \t]+)([^\r\n]+)', body)


def property_value(body, key):
    match = property_match(body, key)
    return match[2].strip() if match else None


def replace_property(body, key, value):
    match = property_match(body, key)
    if not match:
        raise ValueError(f'Missing GUI property: {key!r}')
    return body[:match.start(2)] + value + body[match.end(2):]


def align_chinese_label(body):
    rect = property_value(body, b'rect')
    if not rect or not re.fullmatch(rb'[^,]+,[^,]+,[^,]+,\s*(?:1[4-9]|2[0-2])', rect):
        return body
    if property_match(body, b'textaligny'):
        return replace_property(body, b'textaligny', b'3')
    scale = property_match(body, b'textscale')
    newline = b'\r\n' if b'\r\n' in body else b'\n'
    indent = re.match(rb'[ \t]*', scale[1])[0]
    return body[:scale.end()] + newline + indent + b'textaligny\t3' + body[scale.end():]


def window_headers(data):
    from extract_pk4 import mask_comments

    clean = mask_comments(data)
    for window in WINDOW.finditer(clean):
        start = window.end()
        end = next(token.start() for token in BRACE.finditer(clean, start)
                   if token[0] in (b'{', b'}'))
        yield window[1].lower(), window[2], start, end


def choice_keys(table):
    for english, chinese in CHOICE_TEXT.items():
        key = CHOICE_KEYS[english]
        if b'"' + key + b'"' in table:
            raise ValueError(f'GUI language key already exists: {key!r}')
        yield b'\t"' + key + b'"\t"' + chinese.encode('utf-8') + b'"\n'


def localize_choices(body):
    choices = property_value(body, b'choices')
    if not choices or choices.strip(b'"') not in CHOICE_LISTS:
        return body
    labels = choices.strip(b'"').split(b';')
    mode = property_value(body, b'choicetype')
    values = property_value(body, b'values')
    if mode == b'1' and (not values or len(values.strip(b'"').split(b';')) != len(labels)):
        raise ValueError('A localized cvar choice is missing its original explicit values')
    if mode not in (b'0', b'1'):
        raise ValueError(f'Unrecognized choice storage mode: {mode!r}')
    # Leading empty entry avoids localization of the whole property as one key.
    # The parser skips empty entries and resolves individual keys at separators.
    localized = b';' + b';'.join(CHOICE_KEYS.get(k, k) for k in labels) + b';'
    body = replace_property(body, b'choices', b'"' + localized + b'"')
    return align_chinese_label(replace_property(body, b'textscale', b'0.36'))


def fit_windows(path, data):
    if path not in LAYOUTS:
        return data
    rules = [(re.compile(name, flags=re.I), count, scale.encode('ascii'))
             for name, count, scale in LAYOUTS[path]]
    hits = [0] * len(rules)
    choices = 0
    last = 0
    parts = []
    for kind, name, start, end in window_headers(data):
        original = data[start:end]
        body = original
        if path == 'guis/mainmenu.gui' and kind == b'choicedef':
            body = localize_choices(body)
            choices += body != original
        if kind == b'windowdef' and property_value(body, b'text'):
            for i, (selector, _, scale) in enumerate(rules):
                if selector.fullmatch(name):
                    body = align_chinese_label(replace_property(body, b'textscale', scale))
                    hits[i] += 1
                    break
        if name == b'icon_extras_text' and path == 'guis/mainmenu.gui':
            body = replace_property(body, b'rect', b'-10,37,70,15')
        if name in (b'mapbuttons_button', b'mapbuttons_wheel') and path == 'guis/hud.gui':
            text = property_value(body, b'text')
            body = replace_property(body, b'text', b'"' + text[1:-1].lstrip() + b'"')
            body = replace_property(body, b'textalignx', b'20')
        if re.fullmatch(rb'message[0-2]_color', name) and path == 'guis/hud.gui':
            body = replace_property(body, b'rect', b'0,0,460,21')
        if body != original:
            if start < last:
                raise ValueError(f'Overlapping GUI edits in {path}')
            parts.extend((data[last:start], body))
            last = end
    expected_hits = [count for _, count, _ in rules]
    if hits != expected_hits or (path == 'guis/mainmenu.gui' and choices != 21):
        raise ValueError(f'{path}: expected {expected_hits}, got {hits}; {choices} translated choice windows')
    parts.append(data[last:])
    result = b''.join(parts)
    if path == 'guis/hud.gui':
        # Widen the stationary and transition bounds together. The animation
        # starts from its original center point and keeps its original timing.
        result, transitions = re.subn(
            rb'(?m)(^\s*transition\s+"hudmessage[0-2]::rect"[^\r\n]*)',
            lambda match: re.sub(rb'"160 (60|83|106) 320 21"', rb'"90 \1 460 21"', match[0]),
            result,
        )
        if transitions != 18:
            raise ValueError(f'Expected 18 HUD message transitions, found {transitions}')
    return result
