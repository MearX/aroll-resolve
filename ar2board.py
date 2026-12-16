"""Partition a prior edit into timed words and pauses, without moving its boundaries."""
import hashlib
import json
import math
from pathlib import Path
import unicodedata


def norm(s):
    return ''.join(c for c in unicodedata.normalize('NFKC',s).lower() if c.isalnum())


def cache_key(s):
    st=Path(s['path']).stat()
    key=[s['path'],st.st_size,st.st_mtime_ns,s['first'],s['stop'],round(s['fps'],5),'asr1']
    return hashlib.sha256(json.dumps(key).encode()).hexdigest()


def tokens(data,source):
    # Times are relative to the trimmed source, not to the timeline.
    base,rate=source['first'],source['fps']
    return [(base+round(a*rate),base+round(b*rate),norm(txt))
            for block in data['blocks'] for a,b,txt in block['words'] if norm(txt)]


def split_row(row,words,fps):
    lo,hi=row['first'],row['stop']
    text=row['text']
    if not words or norm(text)!=''.join(z[2] for z in words):
        return [(lo,hi,text)]
    pieces=[]
    # Keep punctuation with its spoken word. Zero-duration ASR tokens share
    # a selection with their neighbour rather than inventing sub-frame cuts.
    idx=0
    for a,b,w in words:
        start=idx
        while idx<len(text) and len(norm(text[start:idx]))<len(w):idx+=1
        while idx<len(text) and not norm(text[idx]):idx+=1
        if norm(text[start:idx])!=w:return [(lo,hi,text)]
        pieces.append((max(lo,a),min(hi,b),text[start:idx]))
    out=[];cursor=lo;pad=max(1,round(.04*fps));minimum=max(1,math.ceil(.055*fps))
    def put(stop,txt):
        nonlocal cursor
        stop=max(cursor,min(hi,stop))
        if stop-cursor<minimum and out and out[-1][2] and txt:
            out[-1]=(out[-1][0],stop,out[-1][2]+txt)
        elif stop==cursor and out:
            out[-1]=(out[-1][0],stop,out[-1][2]+txt)
        else:out.append((cursor,stop,txt))
        cursor=stop
    for i,(a,b,w) in enumerate(pieces):
        if i==0 and a-lo>=.25*fps:put(a-pad,'')
        next_a=pieces[i+1][0] if i+1<len(pieces) else hi
        if next_a-b>=.25*fps:
            put(b+pad,w)
            put(next_a-pad if i+1<len(pieces) else hi,'')
        else:
            put(round((b+next_a)/2) if i+1<len(pieces) else hi,w)
    compact=[]
    for a,b,txt in out:
        if compact and compact[-1][1]-compact[-1][0]<minimum:
            prev=compact.pop();a=prev[0];txt=prev[2]+txt
        compact.append((a,b,txt))
    if any(b<=a for a,b,_ in compact) or ''.join(z[2] for z in compact)!=text:
        return [(lo,hi,text)]
    return compact


def partition(sources,decisions,transcripts=None):
    result=[];fallback=[]
    for k,s in enumerate(sources):
        selected=[(i,r) for i,r in enumerate(decisions) if r['source']==k]
        try:
            if transcripts is not None:raw=transcripts[k]
            else:
                p=Path.home()/'Library/Caches/ARollV2'/cache_key(s)/'sound.asr.json'
                raw=json.loads(p.read_bytes())
            words=tokens(raw,s)
        except (OSError,KeyError,ValueError):
            words=[]
        if not words:fallback.append(s['name'])
        offset=0;cursor=s['first']
        for i,r in selected:
            if cursor!=r['first'] or r['stop']<=cursor:raise ValueError('原片剪辑单区间不连续')
            cursor=r['stop']
            goal=norm(r['text']);j=offset;acc=''
            while j<len(words) and len(acc)<len(goal):
                acc+=words[j][2];j+=1
            if acc!=goal:
                # Re-synchronise by source time if a previous transcript was edited.
                j=offset
                while j<len(words) and sum(words[j][:2])/2<cursor:j+=1
            parts=split_row(r,words[offset:j],s['fps'])
            offset=j
            for a,b,txt in parts:
                result.append(dict(source=k,first=a,stop=b,text=txt,parent=i,suggest=r['suggest'],
                                   keep=r.get('keep',not r['suggest'])))
        if cursor!=s['stop']:raise ValueError('原素材与剪辑单长度不一致')
    return result,fallback


def edited(rows,atoms,ids):
    keep=set(ids)
    if not keep or any(type(i)!=int or not 0<=i<len(atoms) for i in keep):
        raise ValueError('请至少保留一段有效内容。')
    output=[]
    for i,atom in enumerate(atoms):
        if output and output[-1]['parent']==atom['parent'] and output[-1]['keep']==(i in keep):
            output[-1]['text']+=atom['text'];output[-1]['stop']=atom['stop']
        else:
            row=dict(rows[atom['parent']])
            row.update(atom);row['keep']=i in keep
            output.append(row)
    return output
