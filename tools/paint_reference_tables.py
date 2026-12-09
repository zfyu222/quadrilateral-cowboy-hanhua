"""Typeset the two small Apollo reference tables against their source pixel grids."""
from pathlib import Path
import argparse
import csv
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from fontTools.ttLib import TTFont

PROJECT = Path(__file__).resolve().parents[1]
ROOT = PROJECT.parents[1]
TOOLS = ROOT / 'Tools/image_text'
sys.path.insert(0, str(TOOLS))
from core import digest, load_image, pixel_hash, read_json, write_json
from patch_qa import prepare
from staged_patch import check_cleanup
from translation_bridge import validate

MATRIX = '853f582a79cfb69afc17d0e67b80aa26914029e56fca0979e4d5d9c446bf0e2e'
LOOKUP = '24720492fafaae60297e3c23e175f947a4446cd09c774be6621f21117a971b32'
FONT = ROOT / 'Tools/Fonts/NotoSC/NotoSansSC-variable.ttf'
SCALE = 5
PAPER = {MATRIX: (157,153,129), LOOKUP: (96,127,134)}
INK = {MATRIX: (34,31,23), LOOKUP: (1,10,12)}
MAIN_FIELDS = {
    MATRIX: {1186: [(112,39,237,44), (269,39,395,44)]},
    LOOKUP: {1203: [(51,40,110,51)], 1204: [(51,134,110,145)]},
}
MATRIX_HEADERS = {
    32: (98,39,109,44), 33: (256,39,267,44),
    34: (239,39,254,44), 35: (397,39,413,44),
    36: (166,46,213,53), 37: (154,171,210,179),
    38: (165,358,209,365), 39: (151,452,226,459),
    40: (323,148,381,155), 41: (319,248,367,256),
}
# The row identifiers are printed separately from these six group captions.
ROMAN = (
    (159,47,165,52), (153,112,160,116), (149,172,155,179),
    (154,359,164,365), (141,453,151,459), (313,148,323,154),
    (312,250,319,255),
)
LOOKUP_CELLS = (
    (41,50,127,121), (134,50,223,121),
    (39,144,126,209), (132,136,223,209),
)


def rows(path):
    with path.open(encoding='utf-8-sig',newline='') as f:
        return [row[0] for row in csv.reader(f)]


def annotated_fields():
    by_image = {MATRIX: [], LOOKUP: []}
    root_text = PROJECT / 'quadrilateral-cowboy_images_text_translated.csv'
    translated = rows(root_text)
    for key, group in MAIN_FIELDS.items():
        for ordinal, boxes in group.items():
            by_image[key].extend(dict(image_id=key,csv_row=ordinal,box=list(box),
                                      text=translated[ordinal-1],align='center')
                                 for box in boxes)
    for dataset, subdir, stem in (
        ('remaining','image-text-remaining','quadrilateral-cowboy_additional_print_text'),
        ('table_reference','image-text-reference-tables','quadrilateral-cowboy_reference_tables_text'),
        ('matrix_title','image-text-reference-title','quadrilateral-cowboy_matrix_title_text'),
    ):
        subdir = PROJECT / 'TranslateFiles' / subdir
        source = subdir / f'{stem}.csv'
        translation = subdir / f'{stem}_translated.csv'
        validate(source,translation,subdir/'formal-validation.json')
        orig,target = rows(source),rows(translation)
        mapping = read_json(subdir/f'{stem}.mapping.json')
        if mapping['csv_sha256'] != digest(source.read_bytes()) or len(orig) != len(target):
            raise ValueError('Mismatched text and mapping')
        for e in mapping['regions']:
            key = e['image_id']
            if key not in by_image:
                continue
            r = e['csv_row']
            box = tuple(e['box'])
            item = dict(e,translation_dataset=dataset,text=target[r-1],align='left')
            if dataset == 'matrix_title':
                item['align'] = 'center'
            if dataset == 'remaining':
                box = MATRIX_HEADERS[r]
                item['align'] = 'center'
            if key == LOOKUP:
                box = LOOKUP_CELLS[r-115]
                item['code_lines'] = [line.split()[0] for line in orig[r-1].splitlines()]
                if [line.split()[0] for line in item['text'].splitlines()] != item['code_lines']:
                    raise ValueError(f'Lookup codes changed in row {r}')
            if key == MATRIX and r == 12 and dataset == 'table_reference':
                box = (187,110,236,117)
                item['align'] = 'center'
            item['box'] = list(box)
            by_image[key].append(item)
    return by_image


def rect(mask, box, value=True):
    x,y,X,Y = box
    mask[y:Y,x:X] = value


def preserve_matrix_rules(mask):
    for x in (96,97,109,110,237,238,255,256,267,268,395,396,413,414):
        mask[39:490,x]=False
    for y in (23,24,37,38,44,45,488,489,490):
        mask[y,96:415]=False


def clean(work, out, budget):
    fields = annotated_fields()
    out.mkdir(parents=True)
    manifest = dict(schema=1,stage='cleanup',status='awaiting_cleanup_qa',entries=[],files=[])
    for key, entries in fields.items():
        source = work/'images'/f'{key}.png'
        image = load_image(source)
        if pixel_hash(image) != key:
            raise ValueError('Reference texture source changed')
        pixels = np.array(image)
        cropped = np.zeros(pixels.shape[:2],bool)
        if key == MATRIX:
            for box in ((112,47,237,485), (270,48,396,313), (240,408,254,416)):
                rect(cropped,box)
            for box in ROMAN:
                rect(cropped,box,False)
            for e in entries:
                if e.get('translation_dataset') != 'table_reference':
                    rect(cropped,e['box'])
            preserve_matrix_rules(cropped)
        else:
            for e in entries:
                rect(cropped,e['box'])
        paper = np.array(PAPER[key])
        changed = cropped & (np.max(np.abs(pixels[:,:,:3].astype('int16')-paper),axis=2)>1)
        pixels[changed,:3] = paper
        paths = {}
        for name, data in [('images',pixels),('erase_masks',changed.astype('uint8')*255)]:
            path = out/name/f'{key}.png'
            path.parent.mkdir(exist_ok=True)
            Image.fromarray(data).save(path)
            paths[name] = str(path.relative_to(out)),digest(path.read_bytes())
        manifest['files'].append(dict(image_id=key,path=paths['images'][0],sha256=paths['images'][1],
                                      source=str(source),source_sha256=digest(source.read_bytes()),
                                      mask=paths['erase_masks'][0],mask_sha256=paths['erase_masks'][1]))
        manifest['entries'].extend(dict(e,rendering={'background_mode':'stroke_erase'}) for e in entries)
    write_json(out/'IMAGE_PATCH_MANIFEST.json',manifest)
    return prepare(work,out,out.parent/'clean-qa',phase='cleanup',budget_from=budget)


def glyphs(line,width,height,weight):
    font = ImageFont.truetype(str(FONT),size=round((height+0.7)*SCALE))
    font.set_variation_by_axes([weight])
    bbox = font.getbbox(line)
    w,h = bbox[2]-bbox[0],bbox[3]-bbox[1]
    mask=Image.new('L',(max(1,w),max(1,h)))
    ImageDraw.Draw(mask).text((-bbox[0],-bbox[1]),line,font=font,fill=255)
    factor=min(1,width*SCALE/max(w,1),height*SCALE/max(h,1))
    return mask.resize((max(1,round(w*factor)),max(1,round(h*factor))),Image.Resampling.LANCZOS)


def paint(entry, layer, key):
    x,y,X,Y=entry['box']
    lines=entry['text'].splitlines()
    step = (Y-y)/len(lines)
    if key==MATRIX:
        heights = min(4.5,step-0.5)
        weight=680
    else:
        heights = min(4.6,step-0.3)
        weight=740
    masks=[]
    for line_no,line in enumerate(lines):
        mask=glyphs(line,X-x,heights,weight)
        horizontal=0 if entry['align']=='left' else ((X-x)*SCALE-mask.width)//2
        left=x*SCALE+horizontal
        top=round((y+(line_no+0.5)*step)*SCALE-mask.height/2)
        layer.paste(mask,(left,top))
        masks.append(dict(text=line,x=left/SCALE,y=top/SCALE,width=mask.width/SCALE,height=mask.height/SCALE))
    return dict(font_size=heights,warnings=[],background_mode='registered_table',lines=masks)


def draw(work, clean_dir, out):
    manifest,snapshot=check_cleanup(clean_dir,clean_dir.parent/'clean-qa')
    chars={ord(c) for e in manifest['entries'] for c in e['text'] if not c.isspace()}
    with TTFont(FONT,fontNumber=0) as font:
        if chars-set(font.getBestCmap()):
            raise ValueError('Missing reference table glyph')
    out.mkdir(parents=True)
    files=[];entries=[]
    for f in manifest['files']:
        key=f['image_id']
        original=load_image(clean_dir/f['path'])
        layer=Image.new('L',(original.width*SCALE,original.height*SCALE))
        entries.extend(dict(e,rendering=paint(e,layer,key)) for e in manifest['entries'] if e['image_id']==key)
        layer=layer.resize(original.size,Image.Resampling.LANCZOS)
        allowed=np.zeros((original.height,original.width),bool)
        for e in entries:
            if e['image_id']==key:
                rect(allowed,e['box'])
        if key==MATRIX:
            preserve_matrix_rules(allowed)
        layer=Image.fromarray(np.where(allowed,np.array(layer),0).astype('uint8'))
        im=Image.composite(Image.new('RGBA',original.size,(*INK[key],255)),original,layer)
        path=out/f['path']
        path.parent.mkdir(exist_ok=True)
        im.save(path)
        files.append(dict(image_id=key,path=f['path'],sha256=digest(path.read_bytes())))
    write_json(out/'IMAGE_PATCH_MANIFEST.json',dict(schema=1,stage='final',look='matched',mode='texture',
        status='awaiting_final_qa',installed=False,files=files,entries=entries,
        cleanup_manifest_sha256=digest((clean_dir/'IMAGE_PATCH_MANIFEST.json').read_bytes()),
        cleanup_qa_snapshot=snapshot['snapshot_hash'],selected_image_ids=[f['image_id'] for f in files],
        font_sha256=digest(FONT.read_bytes())))
    return prepare(work,out,out.parent/'final-qa',phase='final',budget_from=clean_dir.parent/'clean-qa')


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('phase',choices=('clean','draw'))
    cli.add_argument('--work',type=Path,required=True)
    cli.add_argument('--batch',type=Path,required=True)
    cli.add_argument('--budget',type=Path)
    args=cli.parse_args()
    if args.phase=='clean':
        print(clean(args.work.resolve(),args.batch.resolve()/'clean',args.budget))
    else:
        print(draw(args.work.resolve(),args.batch.resolve()/'clean',args.batch.resolve()/'draw'))
