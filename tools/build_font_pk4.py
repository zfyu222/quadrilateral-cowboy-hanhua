"""Rasterize only the translated glyphs into the game's Chinese font atlas."""

import argparse
import csv
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from PIL import Image, ImageDraw, ImageFont

from extract_pk4 import GAME_NAME
from gui_layout import CHOICE_TEXT
from video_subtitles import CAPTION_DIR


ROOT = 'fonts/qc_chinese'
CELL = 40
ATLAS_SIZE = 1024
SIDE = 25
SLOTS = SIDE * SIDE
WEIGHT = 500


def translated_glyphs(path):
    with path.open(encoding='utf-8-sig', newline='') as file:
        for row in csv.reader(file):
            text, = row
            yield from (char for char in text if ord(char) >= 0x80 and (char.isprintable() or char in '\u00a0\u3000'))


def atlas_pages(characters, font):
    for start in range(0, len(characters), SLOTS):
        page = Image.new('RGBA', (ATLAS_SIZE, ATLAS_SIZE), (255, 255, 255, 0))
        draw = ImageDraw.Draw(page)
        for slot, char in enumerate(characters[start:start + SLOTS]):
            x, y = slot % SIDE * CELL, slot // SIDE * CELL
            draw.text((x + CELL // 2, y + CELL // 2), char, fill='white', font=font, anchor='mm')
        stream = BytesIO()
        page.save(stream, format='TGA')
        yield stream.getvalue()


def material_declaration(page):
    path = f'{ROOT}/atlas{page}'
    return (
        f'{path}\n{{\n {{\n  blend blend\n  clamp\n  linear\n  uncompressed\n'
        f'  nopicmip\n  map {path}.tga\n  colored\n }}\n}}\n'
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--translated', required=True, type=Path)
    parser.add_argument('--font', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    supplemental = {char for label in CHOICE_TEXT.values() for char in label}
    caption_translation = CAPTION_DIR / f'{GAME_NAME}_video_text_translated.csv'
    characters = sorted(set(translated_glyphs(args.translated))
                        | set(translated_glyphs(caption_translation)) | supplemental)
    if not characters:
        parser.error('No Chinese or full-width glyphs in the translated CSV')

    from fontTools.ttLib import TTFont

    with TTFont(args.font, fontNumber=0) as table:
        missing = set(map(ord, characters)) - table.getBestCmap().keys()
        axes = table['fvar'].axes if 'fvar' in table else []
        variations = [max(axis.minValue, min(WEIGHT, axis.maxValue)) if axis.axisTag == 'wght'
                      else axis.defaultValue for axis in axes]
    if missing:
        parser.error('Font lacks ' + ', '.join(f'U+{char:04X}' for char in sorted(missing)))
    font = ImageFont.truetype(str(args.font), 34)
    if variations:
        font.set_variation_by_axes(variations)
    index = ''.join(f'{ord(char)}\n' for char in characters)
    with ZipFile(args.out, 'x', compression=ZIP_DEFLATED) as output:
        output.writestr(f'{ROOT}/index.txt', index)
        declarations = []
        for page, contents in enumerate(atlas_pages(characters, font)):
            output.writestr(f'{ROOT}/atlas{page}.tga', contents)
            declarations.append(material_declaration(page))
        output.writestr('materials/qc_chinese_font.mtr', '\n'.join(declarations))
    with ZipFile(args.out) as output:
        damaged = output.testzip()
    if damaged:
        raise ValueError(f'Corrupt font resource: {damaged}')
    print(f'{len(characters)} glyphs in {len(declarations)} atlas pages')


if __name__ == '__main__':
    main()
