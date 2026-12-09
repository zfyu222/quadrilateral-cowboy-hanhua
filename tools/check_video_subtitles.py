"""Verify the Extras subtitle timeline and replay boundaries without the game."""

import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
from zipfile import ZipFile

from extract_pk4 import GAME_NAME, PROJECT, read_index
from video_subtitles import CAPTION_DIR, START_VIDEO, TRACKS, VIDEO_IDS, read_column, wrapped


def check(patch, previous=None):
    base = PROJECT / 'Game/base'
    with ZipFile(patch) as updated, ZipFile(base / 'pak000.pk4') as core, ZipFile(base / 'pak001.pk4') as extras:
        gui = updated.read('guis/mainmenu.gui')
        assert updated.testzip() is None
        assert not any(name.endswith(('.wav', '.roq')) for name in updated.namelist())
        if previous is not None:
            with ZipFile(previous) as baseline:
                assert set(baseline.namelist()) == set(updated.namelist())
                assert [n for n in baseline.namelist() if baseline.read(n) != updated.read(n)] == ['guis/mainmenu.gui']
        index = read_index((core, extras))
        sources, targets = (
            read_column((CAPTION_DIR / f'{GAME_NAME}_video_text{suffix}.csv').read_bytes())
            for suffix in ('', '_translated')
        )
        timeline = json.loads((CAPTION_DIR / 'caption_timeline.json').read_text('utf-8'))['tracks']
        captions = defaultdict(dict)
        for row in sorted(timeline, key=lambda r: r['start_ms']):
            n = row['row'] - 1
            if sources[n] != targets[n]:
                bucket = captions[VIDEO_IDS[row['clip']], TRACKS[row['track']][0]]
                bucket[START_VIDEO + row['start_ms']] = wrapped(targets[n], index)
                bucket[START_VIDEO + row['end_ms']] = ''

    video = gui[gui.index(b'    windowDef roqvideo'):].decode('utf-8')
    assert 'notime      1' in video
    assert 'set "roqvideo::visible" "0" ;' in video
    reset = video.split('onTime 10', 1)[1].split('resetCinematics', 1)[0]
    assert all(f'set "{name}::visible" "0" ;' in reset for name, _ in TRACKS.values())
    cue_pattern = re.compile(
        r'if \( "queuedvideo" == (VID_\w+) \)\s*{\s*'
        r'set "(qcVideoCaption|qcVideoSpeech)::text" "([^"]*)" ;\s*'
        r'set "\2::visible" "([01])" ;'
    )
    parsed = defaultdict(dict)
    for event, body in re.findall(r'(?ms)^        onTime (\d+)\n(.*?)(?=^        onTime |\Z)', video):
        for clip, name, text, visible in cue_pattern.findall(body):
            assert (visible == '1') == bool(text)
            assert int(event) not in parsed[clip, name]
            parsed[clip, name][int(event)] = text
    assert dict(parsed) == dict(captions)
    assert all(bucket[max(bucket)] == '' for bucket in parsed.values())
    print(f'{sum(bool(cue) for b in parsed.values() for cue in b.values())} visible cues verified across '
          f'{len({clip for clip, _ in parsed})} Extras videos.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pk4', type=Path)
    parser.add_argument('--previous', type=Path)
    args = parser.parse_args()
    check(args.pk4, args.previous)
