#!/usr/bin/env python3
"""Starter Simplified Chinese character set (~1,200 high-frequency + NFS racing UI chars)
and helper to derive exact minimal charsets from any translated *_text.json file."""
from __future__ import annotations

import json
from pathlib import Path

CN_PUNCT = "，。、：；！？（）【】《》“”‘’—…·％℃×＋－／"

# Core NFS / racing / PSP system / UI vocabulary + high-frequency modern Chinese (~1,150 chars)
# Keep core UI / smoke-test / prompt chars at the very front so even compact 300-char bootup fonts have 0 misses.
RACING_AND_UI_WORDS = (
    "极品飞车地下狂飙最高通缉生死卡本谷街头无间风云变速汉化测试字库全量文本验证"
    "请按开始键继续游戏快速比赛生涯模式选项设置存档读取记忆棒数据档案加载中请稍候"
    "正在先以直接检测世界巡回赛勿即立或不拔出法语单人提升底对齐的新的能标点中文未到"
    "确定取消返回退出主菜单暂停重新开始比赛结果排名第一二三四五六七八九十零百千万亿"
    "车辆选择改装商店性能外观喷漆轮毂贴花贴纸氮气加速漂移竞速直线加速赛赛道地图"
    "车手名称个人资料新建覆盖删除保存成功失败错误警告提示确认是否开启关闭音效音乐"
    "音量控制视角操作按键方向盘油门刹车手刹换挡自动手动灵敏度震动亮度语言中文简体"
    "警车追缉通缉热度逃脱被捕赏金现金点数积分奖励解锁新赛事挑战对决车队僚机技能"
    "时间圈数速度公里英里每小时最高平均总计最佳纪录胜利失败完成进度统计帮助说明"
    "网络联机大厅房间主机加入创建好友排行榜下载上传协议条款版权所有关于制作名单"
    "发动机涡轮增压变速箱悬挂轮胎制动车身套件尾翼引擎盖保险杠侧裙排气管车窗着色"
    "操控稳定极速起步马力扭矩重量等级街头赛环道赛竞速赛淘汰赛计时赛漂移赛追逐赛"
    "白天黑夜黄昏清晨雨天晴天城市高速山路港口工业区市中心郊区赛道长度难易简单普通"
    "困难专家传奇大师新手入门教程提示按任意键进入选择语言简体中文繁体中文英语日语"
)

# High-frequency GB2312 Level-1 characters (first ~1000 common characters)
def get_starter_charset(max_chars: int = 1200) -> list[str]:
    chars = []
    seen = set()

    def add_str(s: str):
        for c in s:
            if c not in seen and ord(c) >= 0x80:
                seen.add(c)
                chars.append(c)

    add_str(CN_PUNCT)
    add_str(RACING_AND_UI_WORDS)

    # Pull standard GB2312 Level-1 Hanzi sequentially (rows 16..55, cols 1..94) up to max_chars
    for row in range(16, 56):
        for col in range(1, 95):
            if len(chars) >= max_chars:
                break
            b = bytes([0xA0 + row, 0xA0 + col])
            try:
                ch = b.decode("gb2312")
            except UnicodeDecodeError:
                continue
            if ch not in seen:
                seen.add(ch)
                chars.append(ch)
        if len(chars) >= max_chars:
            break
    return chars[:max_chars]


def get_charset_from_json(json_path: Path) -> list[str]:
    doc = json.loads(json_path.read_text(encoding="utf-8"))
    chars = set()
    for t in doc["tables"]:
        for r in t["strings"]:
            s = r.get("zh") or ""
            for c in s:
                if c.isprintable() and ord(c) >= 0x80:
                    chars.add(c)
    return sorted(chars)


if __name__ == "__main__":
    cs = get_starter_charset(1200)
    print(f"Starter charset size: {len(cs)}, sample: {''.join(cs[:40])}")
