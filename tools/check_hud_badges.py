"""Verify the localized HUD mouse labels in a built Quadrilateral Cowboy PK4."""

import argparse
import re
from pathlib import Path
from zipfile import ZipFile

from build_text_pk4 import HUD_BADGE_SCALE, HUD_HAN_ADVANCE, mask_comments


BADGES = re.compile(
    rb'rect[ \t]+(\d+),(?:0|450),(\d+),20\s+text[ \t]+"([^"\r\n]+)"'
    rb'\s+textalign[ \t]+0\s+textalignx[ \t]+20\s+textaligny[ \t]+3'
    rb'\s+backcolor[^{}]+?textscale[ \t]+([\d.]+)\s+matcolor[^{}]+?'
    rb'windowDef[ \t]+mouseicon\w*\s*\{\s*rect[^{}]+?'
    rb'background[ \t]+"guis/assets/mouse_(left|middle|right)"'
)
EXPECTED = (
    ('存放', 'right'), ('使用', 'left'), ('（按住）拾取', 'left'), ('存放', 'right'),
    ('拾取', 'left'), ('使用', 'left'), ('（按住）拾取', 'left'), ('放置', 'left'),
    ('旋转', 'right'), ('放置', 'left'), ('放置', 'left'), ('移除', 'right'),
    ('丢下', 'right'), ('缩放', 'middle'), ('丢下', 'left'), ('（按住）投掷', 'left'),
    ('拉/推', 'middle'), ('旋转', 'right'),
)


def check(path):
    with ZipFile(path) as archive:
        hud = mask_comments(archive.read('guis/hud.gui'))
    bounds, actual = [], []
    for left, width, label, scale, button in BADGES.findall(hud):
        left, width, scale = int(left), int(width), float(scale)
        label = label.decode('utf-8')
        if scale != HUD_BADGE_SCALE or 20 + len(label) * HUD_HAN_ADVANCE * scale + 2 > width:
            raise ValueError(f'Text or mouse icon does not fit: {label}')
        bounds.append((left, left + width))
        actual.append((label, button.decode('ascii')))
    if tuple(actual) != EXPECTED:
        raise ValueError(f'Wrong HUD mouse labels: {actual}')
    for first, stop in ((1, 4), (5, 7), (7, 9), (10, 12), (14, 18)):
        for (_, right), (left, _) in zip(bounds[first:stop - 1], bounds[first + 1:stop]):
            if right > left:
                raise ValueError(f'Adjacent mouse badges overlap in group {first}')
    if any(right > 640 for _, right in bounds):
        raise ValueError('A mouse badge extends outside the HUD')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pk4', type=Path)
    check(parser.parse_args().pk4)
    print(f'{len(EXPECTED)} mouse labels fit and match their inputs.')
