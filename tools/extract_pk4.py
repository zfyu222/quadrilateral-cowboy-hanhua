"""Inventory the installed PK4s and extract localized resource occurrences."""

import argparse
from collections import Counter
from io import BytesIO
import json
from pathlib import Path
import re
import sys
from zipfile import ZipFile

from native_fields import native_fields, native_locator


PROJECT = Path(__file__).resolve().parents[1]
GAME_NAME = 'quadrilateral-cowboy'
sys.path.insert(0, str(PROJECT.parents[1] / 'Tools' / 'localization'))
from workflow_resource_occurrences import export_occurrences


QUOTED = rb'"((?:\\[^\r\n]|[^"\\\r\n])*)"'
LANGUAGE = re.compile(rb'(?m)^[ \t]*"(#str_\d+)"[ \t]+' + QUOTED)
GUI = re.compile(rb'(?mi)(?:^|[;{])[ \t]*(text|set[ \t]+"[^"\r\n]+::text")[ \t]+' + QUOTED)
MAP = re.compile(rb'(?mi)^[ \t]*"(missionname|objective|gui_parm0|message)"[ \t]+' + QUOTED)
ASCII_WORD = re.compile(rb'[A-Za-z]{2}')
STRING = re.compile(QUOTED)
COMMENT_OR_STRING = re.compile(QUOTED + rb'|//[^\r\n]*|/\*.*?\*/', re.S)
SCRIPT_DISPLAY = re.compile(
    rb'\b(hudMessage|deck_printline|deck_print|SetObjectiveText|SelectMissionRaw|setGuiParm)\s*\('
    rb'((?:"(?:\\[^\r\n]|[^"\\\r\n])*"|[^;"\r\n])*?)(?=;[ \t]*(?://|\r?$))', re.M
)


def read_index(paks):
    index = {}
    for pak in paks:
        for entry in pak.infolist():
            if not entry.is_dir():
                index[entry.filename.lower()] = (pak, entry)
    return index


def display_value(value):
    return ASCII_WORD.search(value) and not value.lower().startswith((b'#str_', b'gui::', b'$'))


def mask_comments(data):
    def replace(match):
        return match[0] if match[1] is not None else re.sub(rb'[^\r\n]', b' ', match[0])

    return COMMENT_OR_STRING.sub(replace, data)


def resource_fields(name, data, index):
    if name == 'strings/english.lang':
        for match in LANGUAGE.finditer(data):
            key, value = match.groups()
            if value.strip():
                yield key.decode('ascii'), match.span(2), value
    elif name.startswith('guis/') and name.endswith('.gui'):
        for match in GUI.finditer(mask_comments(data)):
            key, value = match.groups()
            if display_value(value):
                yield key.decode('ascii'), match.span(2), value
    elif name.startswith('maps/') and name.endswith(('.map', '.ent')):
        for match in MAP.finditer(data):
            key, value = match.groups()
            key = key.lower()
            if not display_value(value):
                continue
            if key == b'message' and f'text/{value.decode("ascii", errors="replace").lower()}.txt' in index:
                continue
            if key == b'gui_parm0' and b'::' in value:
                continue
            yield key.decode('ascii'), match.span(2), value
    elif name.startswith('text/') and name.endswith('.txt') and data.strip():
        yield 'commentary', (0, len(data)), data
    elif name.endswith('.script'):
        for match in SCRIPT_DISPLAY.finditer(mask_comments(data)):
            field, expression = match.groups()
            if field == b'setGuiParm':
                parameter = STRING.match(expression.lstrip())
                if not parameter or not re.fullmatch(rb'gui_(?:parm|title)[0-9]+', parameter[1]):
                    continue
            for i, literal in enumerate(STRING.finditer(expression)):
                value = literal[1]
                if (field == b'setGuiParm' and i == 0) or not display_value(value):
                    continue
                if field == b'setGuiParm' and value in {b'ui_ready', b'ui_name'}:
                    continue
                start, end = literal.span(1)
                offset = match.start(2)
                yield field.decode('ascii'), (offset + start, offset + end), value


def decode_source(data):
    # Preserve parser escape sequences and original byte locations for repacking.
    try:
        return data.decode('utf-8')
    except UnicodeDecodeError:
        return data.decode('cp1252')


def context_for(name, field, locator):
    group = name.split('/')[0]
    context = {'resource': locator, 'group': group, 'text_type': field}
    if field.startswith('deck_print'):
        context['note'] = 'Terminal output. Preserve executable names, command syntax and input examples verbatim.'
    if name.endswith('.script'):
        context['note'] = (context.get('note', '') + ' Keep identical script literals translated identically throughout the game, '
                           'preserve distinct literals and keep the original fragment boundaries.').strip()
    return context


def extract_text(index, destination):
    rows = []
    contexts = {}
    counts = Counter()
    for name, (pak, entry) in sorted(index.items()):
        if not name.startswith(('guis/', 'maps/', 'script/', 'strings/', 'text/')):
            continue
        if not name.endswith(('.gui', '.map', '.ent', '.lang', '.txt', '.script')):
            continue
        for field, (start, end), data in resource_fields(name, pak.read(entry), index):
            source = decode_source(data).replace('\r\n', '\n').replace('\r', '\n')
            archive = Path(pak.filename).name
            locator = f'{archive}/{name}#{start}:{end}:{field}'
            rows.append({'source': source, 'resource': locator})
            contexts[str(len(rows))] = context_for(name, field, locator)
            counts[f'{archive}/{name.split("/")[0]}'] += 1

    for path, _, source, key in native_fields():
        locator = native_locator(path, key)
        rows.append({'source': source, 'resource': locator})
        contexts[str(len(rows))] = {'resource': locator, 'group': 'native', 'text_type': 'runtime GUI'}
        counts['official engine source'] += 1

    csv_path = destination / f'{GAME_NAME}_text.csv'
    context_path = csv_path.with_suffix('.context.json')
    if context_path.exists():
        raise FileExistsError(context_path)
    export_occurrences(rows, csv_path, csv_path.with_suffix('.mapping.json'))
    context_path.write_text(json.dumps(contexts, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(counts), indent=2), flush=True)


def extract_images(index, destination):
    from PIL import Image

    destination.mkdir(parents=True, exist_ok=False)
    provenance = {}
    failures = []
    for name, (pak, entry) in sorted(index.items()):
        path = Path(name)
        if path.suffix not in {'.tga', '.png', '.jpg', '.jpeg'} or name.startswith(('fonts/', 'env/')):
            continue
        if path.stem.endswith(('_local', '_normal', '_norm', '_bump', '_spec', '_height')):
            continue
        relative = name + '.png'
        target = destination / 'images' / relative
        try:
            with Image.open(BytesIO(pak.read(entry))) as image:
                target.parent.mkdir(parents=True, exist_ok=True)
                image.convert('RGBA').save(target, compress_level=1)
        except (OSError, ValueError) as error:
            failures.append({'resource': name, 'reason': str(error)})
            continue
        provenance[relative] = {'archive': Path(pak.filename).name, 'resource': entry.filename}

    (destination / 'provenance.json').write_text(json.dumps(provenance, indent=2) + '\n', encoding='utf-8')
    (destination / 'failures.json').write_text(json.dumps(failures, indent=2) + '\n', encoding='utf-8')
    print(f'{len(provenance)} images, {len(failures)} decode failures', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--images', type=Path, help='Export textures into this new directory instead of exporting text')
    parser.add_argument('--text-out', type=Path, default=PROJECT, help='Write the text corpus to this directory')
    args = parser.parse_args()
    base = PROJECT / 'Game' / 'base'
    with ZipFile(base / 'pak000.pk4') as core, ZipFile(base / 'pak001.pk4') as update:
        index = read_index([core, update])
        if args.images:
            extract_images(index, args.images)
        else:
            extract_text(index, args.text_out)


if __name__ == '__main__':
    main()
