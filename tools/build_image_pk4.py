"""Pack visually approved textures at their original id Tech 4 resource paths."""

import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys
from zipfile import ZIP_DEFLATED, ZipFile

from PIL import Image

from extract_pk4 import PROJECT, read_index

sys.path.insert(0, str(PROJECT.parents[1] / 'Tools' / 'image_text'))
from core import pixel_hash


FORMATS = {'.jpg': 'JPEG', '.jpeg': 'JPEG', '.png': 'PNG', '.tga': 'TGA'}


def encode_texture(localized, original, resource):
    if localized.size != original.size:
        raise ValueError(f'Texture size changed: {resource}')
    mode = original.mode if original.mode in ('RGB', 'RGBA', 'L', 'LA') else 'RGBA'
    fmt = FORMATS[Path(resource).suffix.lower()]
    output = BytesIO()
    if fmt == 'JPEG':
        localized.convert('RGB').save(output, format=fmt, quality=95, subsampling=0)
    else:
        localized.convert(mode).save(output, format=fmt)
    return output.getvalue()


def build_images(index, inventory_root, approved_root):
    inventory = json.loads((inventory_root / 'manifest.json').read_text('utf-8'))
    approved = json.loads((approved_root / 'IMAGE_PATCH_MANIFEST.json').read_text('utf-8'))
    if (approved['status'], approved['mode'], approved['visual_review']['status']) != (
            'ready_for_engine_adapter', 'texture', 'static_pass'):
        raise ValueError('Use the visually approved output from collect_verified_patch.py')
    known = {row['image_id']: row for row in inventory['images']}
    changed = {}
    for row in approved['files']:
        localized_file = (approved_root / row['path']).resolve()
        if not localized_file.is_relative_to(approved_root):
            raise ValueError('Approved texture path escapes the input folder')
        contents = localized_file.read_bytes()
        if sha256(contents).hexdigest() != row['sha256']:
            raise ValueError('Approved texture bytes changed')
        source = known[row['image_id']]
        with Image.open(BytesIO(contents)) as localized:
            for asset in source['sources']:
                archive = asset['provenance']['archive']
                resource = asset['provenance']['resource']
                pak, entry = index[resource.lower()]
                if entry.filename != resource or Path(pak.filename).name != archive or resource in changed:
                    raise ValueError(f'Texture provenance mismatch: {resource}')
                with Image.open(BytesIO(pak.read(entry))) as original:
                    if pixel_hash(original.convert('RGBA')) != row['image_id']:
                        raise ValueError(f'Original texture changed: {resource}')
                    changed[resource] = encode_texture(localized, original, resource)
    if not changed:
        raise ValueError('No approved textures')
    return changed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--inventory', type=Path, required=True, help='ImageText inventory work directory')
    parser.add_argument('--approved', type=Path, required=True, help='Final visually approved texture collection')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    base = PROJECT / 'Game' / 'base'
    if args.out.resolve().is_relative_to(base.resolve().parent):
        parser.error('Build outside the installed game directory')
    with ZipFile(base / 'pak000.pk4') as core, ZipFile(base / 'pak001.pk4') as update:
        textures = build_images(read_index([core, update]), args.inventory.resolve(), args.approved.resolve())
    with ZipFile(args.out, 'x', compression=ZIP_DEFLATED) as patch:
        for name, contents in sorted(textures.items()):
            patch.writestr(name, contents)
    with ZipFile(args.out) as patch:
        if patch.testzip() is not None or set(patch.namelist()) != textures.keys():
            raise ValueError(f'Invalid output archive: {args.out}')
    print(f'{len(textures)} updated textures in {args.out}')


if __name__ == '__main__':
    main()
