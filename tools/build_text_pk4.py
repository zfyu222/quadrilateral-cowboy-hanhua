"""Build a separate PK4 containing validated replacement text resources."""

import argparse
from math import ceil
from pathlib import Path
import re
from zipfile import ZIP_DEFLATED, ZipFile

from extract_pk4 import GAME_NAME, PROJECT, STRING, decode_source, mask_comments, read_index, resource_fields
from gui_layout import choice_keys, fit_windows
from native_fields import native_fields, native_locator
from video_subtitles import subtitle_windows
from workflow_resource_occurrences import project_resolutions


UNESCAPED_QUOTE = re.compile(r'(?:^|[^\\])(?:\\\\)*"')
SCRIPT_ESCAPE = re.compile(rb'\\(.)')
SCRIPT_ESCAPES = dict(zip(b'\\nrtvbfa\'"?', b'\\\n\r\t\v\b\f\a\'"?'))

HUD_MOUSE_BADGE = re.compile(
    rb'(windowDef[ \t]+(?:getGui(?:Right|Left(?:Drop)?|Mwheel2?|_(?:pickable|gettable|useable)\w*)'
    rb'|placerUI_[ab]|stickyUI_a)\s*\{\s*rect[ \t]+)'
    rb'(\d+),(0|450),(\d+),20(\s+text[ \t]+")([^"\r\n]+)("\s+textalign[ \t]+0\s+)'
    rb'textalignx[ \t]+\d+(\s+backcolor[ \t]+1,1,1,1\s+forecolor[ \t]+0,0,0,1\s+)'
    rb'textscale[ \t]+0\.6(?=\s+matcolor[^{}]+windowDef[ \t]+mouseicon)'
)
HUD_BADGE_SCALE = 0.32
HUD_MOUSE_ICON_WIDTH = 20
HUD_HAN_ADVANCE = 43  # ui/QcChineseFont.h
HUD_PLACE = 'pak000.pk4/guis/hud.gui#45681:45686:text'
HUD_PLACE_OTHER_MODE = 'pak000.pk4/guis/hud.gui#46889:46894:text'
DECK_MAIL_END = 'pak000.pk4/script/deck_world_mail.script#1597:1613:deck_print'
BLINK_DISPLAY_SCRIPTS = {'script/ai_player.script', 'script/deck_world.script'}
BLINK_DISPLAY_SUFFIXES = (': ', ': <unassigned>', ' = ', ' = <unassigned>')


def fit_hud_mouse_badges(data):
    # The CJK atlas uses larger advances than the Latin font. A badge must fit
    # its text in one line after the mouse icon, including the entire hold action.
    def fit(match):
        prefix, x, y, width, text_setup, label, alignment, colors = match.groups()
        label = label.strip()
        count = len(label.decode('utf-8'))
        needed = HUD_MOUSE_ICON_WIDTH + count * HUD_HAN_ADVANCE * HUD_BADGE_SCALE + 2
        width = max(int(width), ceil(needed))
        if int(x) + width > 640:
            raise ValueError(f'Mouse badge crosses the HUD boundary: {label!r}')
        return (
            prefix + b','.join((x, y, str(width).encode('ascii'), b'20'))
            + text_setup + label + alignment
            + b'textalignx\t20' + newline + b'\t\t\ttextaligny\t3' + colors
            + b'textscale\t' + str(HUD_BADGE_SCALE).encode('ascii')
        )

    newline = b'\r\n' if b'\r\n' in data else b'\n'
    matches = list(HUD_MOUSE_BADGE.finditer(mask_comments(data)))
    if len(matches) != 18:
        raise ValueError(f'Expected all 18 live HUD mouse badges, got {len(matches)}')
    parts = []
    start = 0
    for match in matches:
        parts.extend((data[start:match.start()], fit(match)))
        start = match.end()
    parts.append(data[start:])
    return b''.join(parts)


def replacement_bytes(path, original, source, target):
    if target == source:
        return original
    if '\0' in target:
        raise ValueError(f'NUL in translation for {path}')
    if path.startswith('text/'):
        if b'\r\n' in original:
            target = target.replace('\n', '\r\n')
    elif '\n' in target or '\r' in target or UNESCAPED_QUOTE.search(target):
        raise ValueError(f'Invalid quoted translation for {path}: {target!r}')
    return target.encode('utf-8')


def script_string(token):
    try:
        return SCRIPT_ESCAPE.sub(lambda match: bytes([SCRIPT_ESCAPES[match[1][0]]]), token)
    except KeyError as error:
        raise ValueError(f'Unsupported script escape in {token!r}') from error


def validate_script_literals(index, changed):
    if not any(name.endswith('.script') for name in changed):
        return
    original_to_target = {}
    target_to_original = {}
    for name, (pak, entry) in index.items():
        if not name.endswith('.script'):
            continue
        original = pak.read(entry)
        updated = changed.get(entry.filename, original)
        old_tokens = list(STRING.finditer(mask_comments(original)))
        new_tokens = STRING.finditer(mask_comments(updated))
        for old_token, new_token in zip(old_tokens, new_tokens, strict=True):
            source = script_string(old_token[1])
            target = script_string(new_token[1])
            if source != target and len(target) >= 128:
                raise ValueError(f'Script literal exceeds 127 bytes in {name}: {source!r}')
            if original_to_target.setdefault(source, target) != target:
                raise ValueError(f'Script literal would split a saved-game constant in {name}: {source!r}')
            if target_to_original.setdefault(target, source) != source:
                raise ValueError(f'Script literal would merge saved-game constants in {name}: {source!r}')


def build_resources(index, resolver):
    changed = {}
    names = {resource.split('#', 1)[0].split('/', 1)[1] for resource in resolver.mapping
             if not resource.startswith('upstream/')}
    for name in sorted(names):
        pak, entry = index[name]
        data = pak.read(entry)
        previous = 0
        parts = []
        for field, (start, end), original in resource_fields(name, data, index):
            if start < previous or data[start:end] != original:
                raise ValueError(f'Invalid source span in {name}')
            locator = f'{Path(pak.filename).name}/{name}#{start}:{end}:{field}'
            source = decode_source(original).replace('\r\n', '\n').replace('\r', '\n')
            target = resolver.resolve(locator, source)
            if locator == HUD_PLACE and source == 'place' and target == '名次':
                # Reuse the approved button label for this same action in placerUI3.
                other = resolver.mapping[HUD_PLACE_OTHER_MODE]
                if resolver.sources[other] != source or resolver.targets[other] != '放置':
                    raise ValueError('The placement label evidence changed')
                target = resolver.targets[other]
            if locator == DECK_MAIL_END and source == target == '<end of message>':
                target = '<邮件结束>'
            if name in BLINK_DISPLAY_SCRIPTS and source.startswith(' blink(s)'):
                # These literals follow a numeric expression in HUD and Deck output.
                suffix = source[len(' blink(s)'):]
                if suffix not in BLINK_DISPLAY_SUFFIXES or target != ' 眨眼(s)' + suffix:
                    raise ValueError(f'Unexpected blink count label at {locator}: {target!r}')
                target = ' 次眨眼' + suffix.replace('<unassigned>', '<未绑定>')
            parts.extend((data[previous:start], replacement_bytes(name, original, source, target)))
            previous = end
        parts.append(data[previous:])
        updated = b''.join(parts)
        if name == 'guis/hud.gui':
            updated = fit_hud_mouse_badges(updated)
        updated = fit_windows(name, updated)
        if name == 'guis/mainmenu.gui':
            updated = subtitle_windows(updated, index)
        if updated != data:
            changed[entry.filename] = updated
    language = 'strings/english.lang'
    pak, entry = index[language]
    table = changed.get(entry.filename, pak.read(entry))
    additions = list(choice_keys(table))
    for path, _, source, key in native_fields():
        locator = native_locator(path, key)
        target = resolver.resolve(locator, source)
        if key.encode('ascii') in table:
            raise ValueError(f'Native key already exists: {key}')
        value = replacement_bytes(language, source.encode('ascii'), source, target)
        additions.append(b'\t"' + key.encode('ascii') + b'"\t"' + value + b'"\n')
    closing = table.rfind(b'}')
    if closing == -1:
        raise ValueError('Missing language-table terminator')
    changed[entry.filename] = table[:closing] + b''.join(additions) + table[closing:]
    resolver.finish()
    validate_script_literals(index, changed)
    return changed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--translated', type=Path, default=PROJECT / f'{GAME_NAME}_text_translated.csv')
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    base = PROJECT / 'Game' / 'base'
    if args.out.resolve().is_relative_to(base.resolve().parent):
        parser.error('Build outside the installed game directory')
    source = PROJECT / f'{GAME_NAME}_text.csv'
    resolver = project_resolutions(PROJECT, source, args.translated)
    with ZipFile(base / 'pak000.pk4') as core, ZipFile(base / 'pak001.pk4') as update:
        changed = build_resources(read_index([core, update]), resolver)
    with ZipFile(args.out, 'x', compression=ZIP_DEFLATED) as output:
        for name, contents in changed.items():
            output.writestr(name, contents)
    with ZipFile(args.out) as output:
        if output.testzip() is not None or set(output.namelist()) != changed.keys():
            raise ValueError(f'Invalid output archive: {args.out}')
    print(f'{len(changed)} updated resources in {args.out}')


if __name__ == '__main__':
    main()
