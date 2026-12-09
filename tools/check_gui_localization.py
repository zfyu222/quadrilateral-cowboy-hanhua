"""Check the settings labels and underlying cvar routes in a built text PK4."""

import argparse
from pathlib import Path
from zipfile import ZipFile

from extract_pk4 import PROJECT
from gui_layout import CHOICE_KEYS, CHOICE_LISTS, CHOICE_TEXT, property_value, window_headers


def choices(data):
    for kind, name, start, end in window_headers(data):
        if kind == b'choicedef':
            yield name, data[start:end]


def check(path):
    with ZipFile(PROJECT / 'Game/base/pak001.pk4') as original, ZipFile(path) as patched:
        menu = 'guis/mainmenu.gui'
        source, target = choices(original.read(menu)), choices(patched.read(menu))
        dictionary = patched.read('strings/english.lang')
        mail = patched.read('script/deck_world_mail.script')
    translated = 0
    for (source_name, old), (target_name, new) in zip(source, target, strict=True):
        cvar = property_value(old, b'cvar')
        if source_name != target_name:
            raise ValueError(f'Choice window changed for {cvar!r}')
        for key in (b'cvar', b'choices', b'values', b'choicetype', b'gui', b'liveupdate', b'updategroup'):
            expected = property_value(old, key)
            if key == b'choices' and expected and expected.strip(b'"') in CHOICE_LISTS:
                items = expected.strip(b'"').split(b';')
                expected = b'";' + b';'.join(CHOICE_KEYS.get(item, item) for item in items) + b';"'
                translated += 1
            if property_value(new, key) != expected:
                raise ValueError(f'Wrong {key!r} in choice for {cvar!r}')
    if translated != 21:
        raise ValueError(f'Expected 21 localized settings controls, got {translated}')
    for english, chinese in CHOICE_TEXT.items():
        if b'"' + CHOICE_KEYS[english] + b'"\t"' + chinese.encode('utf-8') + b'"' not in dictionary:
            raise ValueError(f'Missing dictionary text for {english!r}')
    if 'deck_print("<邮件结束>")'.encode('utf-8') not in mail:
        raise ValueError('Terminal mail end marker still needs localization')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pk4', type=Path)
    check(parser.parse_args().pk4)
    print('21 localized choice menus preserve their original values and modes.')
