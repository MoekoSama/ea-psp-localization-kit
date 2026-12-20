"""Use the listening transcript, independent of the earlier bilingual subtitles."""
import json
from pathlib import Path
from offline_captions import build_prostreet

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT/'work/listening'
durations = {(r['game'], Path(r['file']).stem): r['pmf_pts_seconds']
             for r in json.loads((ROOT/'work/video_review/media_audit.json').read_text('utf8'))}


def stamp(t):
    sec, ms = divmod(round(t * 1000), 1000)
    return f'00:{sec//60:02}:{sec%60:02},{ms:03}'


for game in ('prostreet', 'undercover'):
    movies = {}
    for line in (BASE/(game+'.txt')).read_text('utf8').splitlines():
        if line.startswith('@'):
            key = 'video_'+line[1:]
            movies[key] = []
        elif line.startswith('='):
            movies[key] = movies['video_'+line[1:]].copy()
        else:
            start, end, pair = line.split(' ', 2)
            heard, zh = pair.split('|')
            assert heard and zh and '|' not in zh
            movies[key].append((float(start), float(end), zh))
    dest = BASE/game
    dest.mkdir(exist_ok=True)
    assert len(movies) == (13 if game == 'prostreet' else 18)
    for stem, cues in movies.items():
        last = 0
        parts = []
        for i, (a,b,zh) in enumerate(cues, 1):
            assert last <= a < b <= durations[game,stem], (game, stem, i, b, durations[game,stem])
            last = b
            parts.append(f'{i}\n{stamp(a)} --> {stamp(b)}\n{zh}\n')
        (dest/(stem+'.srt')).write_text('\n'.join(parts), encoding='utf8')
    print(game, len(movies), sum(map(len,movies.values())))
build_prostreet(next(ROOT.glob('*ProStreet*.iso')), BASE, BASE/'native')
