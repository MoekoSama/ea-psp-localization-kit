"""Export geometry evidence alongside the read-only R3 audit."""
import csv
import json
from collections import Counter, defaultdict
from offline_build import STAGE, OUT, POOLS, WORK
from screen_fixes import R3


def read_table(name):
    with (WORK/'r3_audit'/name).open(encoding='utf-8-sig') as src:
        return list(csv.DictReader(src))


def export():
    lines = read_table('lines.csv')
    assert len({r['key'] for r in lines})==11348
    assert not any('short-last' in r['flags'] or '12W-stress' in r['flags'] for r in lines)
    assert not any('body-over' in r['flags'] and 'no-Han' not in r['flags'] for r in lines)
    assert not any(r['type']=='printf-order' for r in read_table('issues.csv'))
    assert len(read_table('files.csv'))==3995
    assert set(R3)<={r['key'] for r in lines}
    report=json.loads((OUT/'report.json').read_text('utf8'))
    for r in read_table('sha256.csv'):
        assert report[r['game']]['sha256']==r['R2_sha256']
    counts=Counter()
    with (OUT/'box-measurements.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f)
        w.writerow(['stable_id','basis','asset','field_offset','font','pixel_budget','local_height','widest_literal_line','added_breaks'])
        for g in (*POOLS,'shift'):
            p=STAGE/g
            box=json.loads((p/'boxes.json').read_text('utf8'))
            sel=box['selected']
            met=json.loads((p/'layout.json').read_text('utf8'))
            groups=defaultdict(list)
            for a in met:
                groups[a[0]].append(a)
            for key,rows in groups.items():
                rec=sel.get(key,{})
                reason=rec.get('via','fallback')
                if key.startswith('shift/main/1777_') or 'screenshot' in rec.get('asset',''):
                    reason='screenshot'
                if key.startswith('video_'):
                    reason='STF'
                counts[reason]+=1
                assert all(a[2]<=a[3] for a in rows),key
                w.writerow([key,reason,rec.get('asset',''),rec.get('offset',''),rec.get('face',''),rows[0][3],rec.get('height',''),max(a[2] for a in rows),sum(a[4] for a in rows)])
            for row in lines:
                if row['key'] not in sel or row['line']!='1' or int(row['lines'])<2:
                    continue
                rec=sel[row['key']]
                estimate=int(row['lines'])*(18 if g=='shift' else 14)
                if estimate>rec['height']+3:
                    print('Check height',row['key'],estimate,rec['height'])
    print(counts,len(lines))


if __name__=='__main__':
    export()
