"""Add timed Chinese captions to the existing Extras video window."""

from collections import defaultdict
import csv
import hashlib
import io
import json
from pathlib import Path
import re

from extract_pk4 import GAME_NAME, PROJECT
from gui_layout import measured_width


VIDEO_IDS = {
    'trailer_release': 'VID_RELEASETRAILER',
    'trailer_teaser': 'VID_ANNOUNCETRAILER',
    'video_helloworld': 'VID_HELLOWORLD',
    'video_texttospeech': 'VID_TEXTTOSPEECH',
    'video_proofofconcept': 'VID_PROOFOFCONCEPT',
    'video_ghostprototype': 'VID_GHOSTPROTOTYPE',
}
TRACKS = {'onscreen': ('qcVideoCaption', 14), 'speech': ('qcVideoSpeech', 414)}
START_VIDEO = 10
SCALE = 0.43
TEXT_WIDTH = 580
CAPTION_DIR = PROJECT / 'TranslateFiles' / 'video-text'


def read_column(data):
    rows = list(csv.reader(io.StringIO(data.decode('utf-8-sig'))))
    if any(len(row) != 1 or not row[0].strip() for row in rows):
        raise ValueError('Expected a non-empty subtitle in every CSV row')
    return [row[0] for row in rows]


def wrapped(text, index):
    if any(char in text for char in '\r"\\\0'):
        raise ValueError(f'Invalid character in subtitle {text!r}')
    def width(line):
        # Keep extra horizontal room for mixed Latin/CJK lines in the game
        # and when rendering them with the localization font for comparison.
        conservative = sum(24 if char.isascii() else 43 for char in line) * SCALE
        return max(measured_width(line, index, '', SCALE), conservative)

    lines = []
    for line in text.split('\n'):
        if width(line) <= TEXT_WIDTH:
            lines.append(line)
            continue
        # Prefer a break beside punctuation, including multiple game titles.
        gaps = [m.end() for m in re.finditer(r'[，。；｜、》]| (?=[^ ]+$)', line)]
        positions = gaps + list(range(1, len(line)))
        fitting = [
            i for i in positions
            if width(line[:i].strip()) <= TEXT_WIDTH and width(line[i:].strip()) <= TEXT_WIDTH
        ]
        if not fitting:
            raise ValueError(f'Chinese video subtitle exceeds two lines: {text}')
        split_at = min(fitting, key=lambda i: (i not in gaps, abs(i - len(line) / 2)))
        lines.extend((line[:split_at].strip(), line[split_at:].strip()))
    if len(lines) > 2:
        raise ValueError(f'Chinese video subtitle exceeds two lines: {text}')
    return r'\n'.join(lines)


def subtitle_windows(data, index):
    source_data = (CAPTION_DIR / f'{GAME_NAME}_video_text.csv').read_bytes()
    target_data = (CAPTION_DIR / f'{GAME_NAME}_video_text_translated.csv').read_bytes()
    report = json.loads((CAPTION_DIR / 'TranslateFiles/reports/final_validation.json').read_text('utf-8'))
    spec = json.loads((CAPTION_DIR / 'caption_timeline.json').read_text('utf-8'))
    sources, targets = read_column(source_data), read_column(target_data)
    if (report.get('status') != 'passed' or report.get('semantic_review') != 'full'
            or len(sources) != len(targets) or len(targets) != spec['rows']
            or report.get('records') != len(targets)
            or report.get('source_sha256') != hashlib.sha256(source_data).hexdigest()
            or report.get('translation_sha256') != hashlib.sha256(target_data).hexdigest()):
        raise ValueError('Caption timeline must use the reviewed translations')
    if set(range(1, len(targets) + 1)) != {row['row'] for row in spec['tracks']}:
        raise ValueError('Every reviewed video caption must have a time range')

    ordered = sorted(spec['tracks'], key=lambda x: x['start_ms'])
    events = defaultdict(dict)
    previous_end = {}
    for row in ordered:
        clip, track = row['clip'], row['track']
        start, end = row['start_ms'], row['end_ms']
        if (clip not in VIDEO_IDS or track not in TRACKS
                or type(start) is not int or type(end) is not int
                or not previous_end.get((clip, track), 0) <= start < end):
            raise ValueError(f'Invalid or overlapping caption timing: {row!r}')
        previous_end[clip, track] = end
        source, target = sources[row['row'] - 1], targets[row['row'] - 1]
        if source == target:  # Publisher name is already printed in the frame.
            continue
        key = VIDEO_IDS[clip], TRACKS[track][0]
        events[START_VIDEO + start][key] = wrapped(target, index)
        events[START_VIDEO + end][key] = ''

    lines = []
    for name, y in TRACKS.values():
        lines.extend((
            f'        windowDef {name}', '        {',
            f'            rect 24,{y},592,48',
            '            visible 0', '            noevents 1',
            '            forecolor 1,1,1,1', '            backcolor 0,0,0,0.70',
            f'            textscale {SCALE}', '            textalign 1',
            '            textaligny 4', '        }', '',
        ))
    for instant, changes in sorted(events.items()):
        lines.extend((f'        onTime {instant}', '        {'))
        for (clip, name), text in sorted(changes.items()):
            lines.append(f'            if ( "queuedvideo" == {clip} )')
            lines.append('            {')
            lines.append(f'                set "{name}::text" "{text}" ;')
            lines.append(f'                set "{name}::visible" "{int(bool(text))}" ;')
            lines.append('            }')
        lines.extend(('        }', ''))
    for video in VIDEO_IDS.values():
        if not re.search(rb'(?m)^\s*#define\s+' + video.encode('ascii') + rb'\s+\d+', data):
            raise ValueError(f'Missing original video selector: {video}')
    text = '\n'.join(lines).encode('utf-8')
    start = b'            resetCinematics ;'
    ending = br'(    windowDef roqvideo\b[\s\S]*?)(\r?\n    }\s*\r?\n}\s*\Z)'
    match = re.search(ending, data)
    if not match or match[1].count(start) != 1:
        raise ValueError('Original Extras video window changed')
    clear = b'\n'.join(f'            set "{name}::visible" "0" ;'.encode() for name, _ in TRACKS.values())
    video = match[1].replace(start, clear + b'\n' + start)
    return data[:match.start()] + video + b'\n\n' + text + match[2]
