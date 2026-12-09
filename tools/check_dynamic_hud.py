"""Check dynamic Chinese HUD strings from game data without starting the game."""

import argparse
import re
from pathlib import Path
from zipfile import ZipFile

from extract_pk4 import PROJECT, read_index
from gui_layout import measured_width, property_value, window_headers


def read_resource(index, name):
    archive, entry = index[name]
    return archive.read(entry)


def translated_text(document, pattern):
    for match in re.finditer(pattern, document, re.M):
        yield match[1].decode('utf-8').replace(r'\n', '\n')


def check(path):
    base = PROJECT / 'Game/base'
    with ZipFile(base / 'pak000.pk4') as core, ZipFile(base / 'pak001.pk4') as update, ZipFile(path) as patch:
        index = read_index((core, update, patch))
        hud = read_resource(index, 'guis/hud.gui')
        layout = {}
        for _, window, start, end in window_headers(hud):
            if window in (b'objtext', b'casertextobj_value', b'camstatus', b'message0_color',
                          b'message1_color', b'message2_color'):
                block = hud[start:end]
                rect = property_value(block, b'rect')
                w = int(rect.split(b',')[2])
                s = float(property_value(block, b'textscale'))
                raw = property_value(block, b'font')
                font = raw.strip(b'"').decode().split('/')[-1] if raw else ''
                x = max(0, int(property_value(block, b'textalignx') or b'0'))
                layout[window] = (w - 2 - x, s, font)
        if len(layout) != 6:
            raise ValueError('Original HUD dynamic bindings could not all be resolved')
        if any(layout[f'message{i}_color'.encode()] != layout[b'message0_color'] for i in (1, 2)):
            raise ValueError('HUD notification slots must have the same geometry')
        transitions = re.findall(rb'transition\s+"hudmessage[0-2]::rect"[^\r\n]+', hud)
        if len(transitions) != 18 or any(b'460 21"' not in line or b'320 21"' in line for line in transitions):
            raise ValueError('Notification transitions disagree with expanded rectangles')
        objectives = [t for name in index if name.startswith('maps/') and name.endswith('.map')
                      for t in translated_text(read_resource(index, name), rb'^\s*"objective"\s+"([^"\r\n]+)"')]
        if len(objectives) != 62:
            raise ValueError(f'Unexpected objective coverage: {len(objectives)} rows')
        lang = read_resource(index, 'strings/english.lang')

        def term(key):
            pattern = rb'^\s*"' + key + rb'"\s+"([^"\r\n]+)"'
            return next(translated_text(lang, pattern))

        player_script = read_resource(index, 'script/ai_player.script').decode('utf-8', errors='surrogateescape')
        blink = re.findall(r'hudMessage\(\s*_blinkCount\s*\+\s*"([^"\r\n]+)"([^\r\n]*)', player_script)
        assigned = [(label, ending) for label, ending in blink if '+ blinkcommands' in ending]
        unassigned = [label for label, ending in blink if ending.strip() == ');']
        if ([label for label, _ in assigned] != [' 次眨眼: ']
                or unassigned != [' 次眨眼: <未绑定>'] * 2):
            raise ValueError('Unexpected composed blink notifications')

        # Use a bounded game-script example for the player-controlled command.
        command = 'light15.off();wait(1);door1.open(3)'
        messages = [
            term(b'#str_02114'),
            term(b'#str_02115') % '象鼻虫机器人',
            term(b'#str_02119') % command,
            '3' + assigned[0][0] + command,
            '3' + unassigned[0],
        ]
        photos = term(b'#str_190001') % (99, 99)

        def fit(label, values, window, lines=1):
            width, scale, font = layout[window]
            for value in values:
                # The target GUI handles line wrapping itself. Check the
                # total advance plus an extra full CJK glyph per wrapped line.
                widths = [measured_width(line, index, font, scale) for line in value.splitlines()]
                slots = sum(max(1, int((item + 43 * scale) / width) + 1) for item in widths) if lines > 1 else len(widths)
                if slots > lines or (lines == 1 and max(widths, default=0) > width):
                    raise ValueError(f'{label} exceeds {width}px at {scale}: {value}')

        fit('mission objective', objectives, b'objtext')
        fit('casing objective', objectives, b'casertextobj_value', lines=2)
        fit('photo progress', [photos], b'camstatus')
        fit('formatted notification', messages, b'message0_color')
    print(f'{len(objectives)} goals, {len(messages)} composed notifications, and photo progress fit the offline HUD checks.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pk4', type=Path)
    check(parser.parse_args().pk4)
