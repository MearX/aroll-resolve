"""Conversions between source frames, word selections and actual Resolve record positions."""
import math,re,wave,array
from pathlib import Path
from ar2board import cache_key


def rate(value):
    f=float(str(value).split()[0])
    for n in (24,30,48,60,120):
        if abs(f-n*1000/1001)<.001:return n*1000/1001
    return f


def expand(atoms,sources,fps):
    out=[]
    for x in atoms:
        parts=re.findall('[一-龥][、。，！？；]?',x['text'])
        count=len(parts);length=x['stop']-x['first']
        minframes=max(1,math.ceil(sources[x['source']]['fps']/fps-.0001))
        if count>1 and ''.join(parts)==x['text'] and length>=count*minframes:
            for k,text in enumerate(parts):
                out.append(dict(x,text=text,first=x['first']+round(k*length/count),
                                stop=x['first']+round((k+1)*length/count),approx=True))
        else:out.append(x)
    return out


def waveform(s):
    file=Path.home()/'Library/Caches/ARollV2'/cache_key(s)/'sound.wav'
    bars=[]
    try:
        with wave.open(str(file)) as w:
            while True:
                buf=array.array('h',w.readframes(800))
                if not buf:break
                # A 50 ms envelope is sufficient at overview scale.
                bars.append(min(100,round((max(map(abs,buf[::8]))/8000)**.64*100)))
    except (OSError,wave.Error):return [0]*max(1,round(20*(s['stop']-s['first'])/s['fps']))
    return bars


def payload(sources,rows,atoms,fps,mode,track,labels=None,warning='',positions=None):
    offsets=[0.];waves=[];words=[]
    for s in sources:
        offsets.append(offsets[-1]+(s['stop']-s['first'])*fps/s['fps'])
        waves.extend(waveform(s))
    for a in atoms:
        k=a['source'];s=sources[k]
        def local(frame):return (frame-s['first'])*fps/s['fps']
        words.append([k,local(a['first']),local(a['stop']),a['text'],a['parent'],int(a['suggest']),a['keep'],a.get('approx',False)])
    return dict(names=[s['name'] for s in sources],sources=sources,words=words,offsets=offsets,
                mode=mode,track=track,fps=fps,reasons=[r['reason'] for r in rows],
                wave=waves,labels=labels or {},warning=warning,positions=positions or [])


def map_cues(cues,atoms,keep,spans,items,fps,info):
    """Map each cue inside its own retained range using host-read video offsets."""
    if len(spans)!=len(items):raise ValueError('无法对齐实际片段。')
    result=[];j=0;prev=-1
    for first,last,text in cues:
        text=' '.join(text.split())
        if not text:continue
        if not (prev<first<=last<len(atoms)) or any(i not in keep for i in range(first,last+1)):
            raise ValueError('字幕选择与剪辑不一致。')
        prev=last
        a,b=atoms[first],atoms[last];k=a['source']
        while j<len(spans) and (spans[j][0]!=k or spans[j][2]<=a['first']):j+=1
        if j==len(spans) or b['source']!=k or a['first']<spans[j][1] or b['stop']>spans[j][2]:
            raise ValueError('字幕跨越不连续的原片。')
        pos,duration,base=items[j][:3];pos=int(pos);end=pos+int(duration)
        def location(frame):return pos+round((frame-base)*fps/info[k]['fps'])
        left=max(pos,min(end-1,location(a['first'])))
        right=min(end,max(left+1,location(b['stop'])))
        if result and result[-1][1]>left:
            if left>result[-1][0]:result[-1][1]=left
            else:
                result[-1][1]=max(right,result[-1][1]);result[-1][2]+=text;continue
        result.append([left,right,text])
    return result


def srt(cues,fps):
    def stamp(f):
        sec,ms=divmod(round(f*1000/fps),1000);minute,second=divmod(sec,60);hour,minute=divmod(minute,60)
        return f'{hour:02}:{minute:02}:{second:02},{ms:03}'
    return ''.join(f'{i}\n{stamp(a)} --> {stamp(b)}\n{text}\n\n' for i,(a,b,text) in enumerate(cues,1))


def apply_srt(project,timeline,path,cues):
    if project.GetCurrentTimeline().GetUniqueId()!=timeline.GetUniqueId():
        raise ValueError('当前时间线已切换。')
    if timeline.GetTrackCount('subtitle')<1:timeline.AddTrack('subtitle')
    if timeline.GetTrackCount('subtitle')<1:raise ValueError('无法创建字幕轨。')
    if any(timeline.GetItemListInTrack('subtitle',i) for i in range(1,timeline.GetTrackCount('subtitle')+1)):
        raise ValueError('已有字幕，已保留原字幕。')
    pool=project.GetMediaPool()
    items=pool.ImportMedia([str(path)])
    if not items:raise ValueError('SRT 未导入媒体池。')
    if project.GetCurrentTimeline().GetUniqueId()!=timeline.GetUniqueId():
        raise ValueError('时间线已切换，SRT 已导入媒体池。')
    pool.AppendToTimeline([items[0]])
    start=timeline.GetStartFrame()
    actual=sorted([[c.GetStart()-start,c.GetEnd()-start] for n in range(1,timeline.GetTrackCount('subtitle')+1)
                   for c in timeline.GetItemListInTrack('subtitle',n) or []])
    if len(actual)!=len(cues):raise ValueError(f'时间线上发现 {len(actual)} 条字幕，预期 {len(cues)} 条。请核对字幕轨。')
    drift=max(abs(x[i]-y[i]) for x,y in zip(cues,actual) for i in (0,1))
    if drift>1:raise ValueError(f'字幕位置偏差最大 {drift} 帧，请核对字幕轨。')
    return actual
