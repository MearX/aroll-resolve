#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
app="work/Test.app/Contents"
mkdir -p "$app/MacOS" "$app/Resources"
sed "s/local.aroll.resolve.panel3/local.aroll.v3test/g" Info.plist > "$app/Info.plist"
cp board.html "$app/Resources/"
swiftc -D BOARD_TEST -target arm64-apple-macos14.0 Panel.swift Board.swift tests/BoardTests.swift -o "$app/MacOS/ARollPanel"
codesign --force --sign - work/Test.app
python3 - <<'PY'
import subprocess,json,pathlib
from timeline3 import *
from ar2types import ranges
for f in ['multi','long','subs']:
 path=pathlib.Path('work/'+f+'.json')
 if not path.exists():continue
 b=path.read_bytes()
 test=subprocess.run(['work/Test.app/Contents/MacOS/ARollPanel','test'],input=b,timeout=10,stdout=subprocess.PIPE,check=True)
 d=json.loads(b);res=json.loads(test.stdout);s=d['sources']
 a=[dict(source=k,first=s[k]['first']+round(x*s[k]['fps']/d['fps']),stop=s[k]['first']+round(y*s[k]['fps']/d['fps'])) for k,x,y,*_ in d['words']]
 ids=set(res['keep']); spans=ranges(a,ids)
 items=[];t=0
 for k,x,y in spans:
    n=round((y-x)*d['fps']/s[k]['fps'])
    items.append([t,n,x]);t+=n
 cues=map_cues(res['cues'],a,ids,spans,items,d['fps'],s)
 assert cues and all(x<y<=t for x,y,_ in cues)
 print(f,len(spans),len(cues),t,cues[:2])
 pathlib.Path('work/'+f+'.result').write_bytes(test.stdout)
PY
