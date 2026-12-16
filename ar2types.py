"""A-Roll rough cut. Source frame ranges are always [first, stop)."""
from dataclasses import dataclass, field
import difflib
import json
import math
from pathlib import Path
import re
import subprocess
import unicodedata

PRESETS = [("舒展", .90, .20, .32), ("自然", .60, .14, .22), ("紧凑", .40, .10, .14)]
HZ = 50

@dataclass
class Source:
    name: str
    path: str
    fps: float
    first: int
    stop: int
    words: list = field(default_factory=list)
    item: object = None
    levels: list = field(default_factory=list)
    threshold: float = -45

def timecode(tc, fps, drop=False):
    m = re.fullmatch(r'(\d+):(\d\d):(\d\d)([:;])(\d+)', tc.strip())
    if not m:
        raise ValueError("时间码格式无法识别")
    h, minute, sec, sep, f = m.groups()
    mins = int(h) * 60 + int(minute)
    n = round(fps)
    if int(f) >= n or int(minute) > 59 or int(sec) > 59:
        raise ValueError("时间码超出范围")
    result = (mins * 60 + int(sec)) * n + int(f)
    if (drop or sep == ';') and n in (30, 60, 120):
        result -= n // 15 * (mins - mins // 10)
    return result

def ranges(rows, keep):
    result = []
    for i,row in enumerate(rows):
        if i not in keep:
            continue
        src,a,b = row['source'],row['first'],row['stop']
        if result and result[-1][0]==src and result[-1][2]==a:
            result[-1] = (src,result[-1][1],b)
        else:
            result.append((src,a,b))
    if not result:
        raise ValueError("请至少保留一段。")
    return result
