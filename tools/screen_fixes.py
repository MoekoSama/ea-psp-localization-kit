"""Version-specific UI copy and executable checks for the screenshot revision."""
import struct
import json
from pathlib import Path
from offline_text import CONTROL

R3 = json.loads(Path(__file__).with_name('r3_copy.json').read_text('utf8'))
R4_PATH = Path(__file__).with_name('r4_copy.json')
R4 = json.loads(R4_PATH.read_text('utf8')) if R4_PATH.exists() else {}

# Preserve the source translations. These fixed boxes have no scrolling.
COPY = {
    'prostreet': {
        1017: '适合新手，建议用自动挡。\n入弯自动刹车，请松开油门。\n车手评级点数减少，现金减半。',
        1018: '适合经验丰富的车手。\n关闭辅助，完成赛事后可获得\n全额车手评级点数和现金奖励。',
        1019: '适合有一定经验的车手。\n入弯时系统会轻踩刹车。\n评级点数减少，现金减少 25%。',
        1657: '抓地赛：车手直觉会提示最佳路线。\n周末战士还能获得额外辅助。',
    },
    'shift': {
        747: '《Need for Speed™ Shift》仅供游戏体验。\r\n请在室内安全游玩，切勿在道路上模仿。',
        1777: '本游戏会自动存档。右侧图标出现或\r\n读卡灯闪烁时，请勿拔卡或关机。',
    },
}


def screen_rows(game, table, revision=4):
    rows = table['strings']
    revised = list(rows)
    for i, text in (COPY.get(game, {}) if table['name']=='main' else {}).items():
        row = rows[i]
        assert row['index'] == i and not row['controls']
        revised[i] = dict(row, zh=text)
    if revision >= 3:
        merged = dict(R3)
        if revision >= 4:
            merged.update(R4)
        for i, row in enumerate(revised):
            if row['stable_id'] in merged:
                revised[i] = dict(row, zh=merged[row['stable_id']])
            source = row['en_uk'] if game=='shift' and i==43 else row.get('en',row.get('en_us'))
            def positional(s):
                return [c for c in CONTROL.findall(s) if c.startswith('%') and c[-1].isalpha()]
            assert positional(source)==positional(revised[i]['zh'] or source),row['stable_id']
    return revised


# The original subtitle loader accepts language IDs 7..10 only. Keep 7 and 8
# checks, combine 9/10 in the penultimate test and also admit English (0).
SUBTITLE = {
    0x1badbc: (0x34040009, 0x2444fff7),  # addiu a0, v0, -9
    0x1badc0: (0x10440006, 0x04810006),  # bgez a0, load
    0x1badd0: (0x3404000a, 0x34040000),  # ori a0, zero, 0
}


def subtitle_gate(data, reverse=False):
    for va, (old, new) in SUBTITLE.items():
        if reverse:
            old, new = new, old
        assert struct.unpack_from('<I', data, va+256)[0] == old
        struct.pack_into('<I', data, va+256, new)
