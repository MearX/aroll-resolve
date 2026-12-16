"""Resolve Studio 21.1+ internal menu script. Never edit the source timeline."""
import json
import hashlib
import math
from pathlib import Path
import subprocess
import tempfile
import time
from datetime import datetime
from ar2board import cache_key, partition, edited
from ar2types import Source, ranges, timecode
import os,signal
from timeline3 import rate,payload,map_cues,apply_srt,expand,srt

ROOT = Path(__file__).resolve().parent
PANEL = ROOT / 'ARollPanel.app/Contents/MacOS/ARollPanel'

def trace(message):
    try:
        folder=Path.home()/'Library/Caches/ARollV3'
        folder.mkdir(mode=0o700,parents=True,exist_ok=True)
        with os.fdopen(os.open(folder/'panel.log',os.O_CREAT|os.O_WRONLY|os.O_APPEND,0o600),'a',encoding='utf-8') as log:
            log.write(datetime.now().isoformat(timespec='seconds')+' '+str(message)[:250]+'\n')
    except OSError:pass


def dialog(text):
    trace(text)
    print(text)
    subprocess.run([str(PANEL),'message'],input=str(text)[:1000].encode())

def panel(mode,data):
    trace(mode+' open')
    res = subprocess.run([str(PANEL),mode],input=json.dumps(data).encode(),
                         stdout=subprocess.PIPE,check=True)
    trace(mode+(' accepted' if res.stdout.strip() else ' cancelled'))
    return json.loads(res.stdout) if res.stdout.strip() else None

def tracks(timeline):
    result = {}
    for index in range(1,timeline.GetTrackCount('video')+1):
        clips = sorted((c for c in timeline.GetItemListInTrack('video',index) or []
                        if c.GetClipEnabled()), key=lambda c:c.GetStart())
        if clips:
            result[index] = clips
    if not result:
        raise ValueError('请先把口播原片放到同一条视频轨道上，再运行脚本。')
    return result

def source_for(clip, timeline_fps):
    item = clip.GetMediaPoolItem()
    if not item:
        raise ValueError('轨道中包含非媒体片段，请选择只放口播原片的轨道。')
    name = item.GetName()
    props = item.GetClipProperty()
    path = props.get('File Path','')
    if not path or not Path(path).is_file() or not props.get('Video Codec'):
        raise ValueError(f'「{name}」不是可读取的原始视频，请检查是否离线、嵌套或为多机位片段。')
    if props.get('Synced Audio') or str(props.get('Audio Offset') or '0') not in ('0','0.0','00:00:00:00'):
        raise ValueError(f'「{name}」带有同步录音或音频偏移，本版只处理机内同期声。')
    if abs((clip.GetSpeed() or {}).get('Percentage',100)-100)>.001:
        raise ValueError(f'「{name}」已经变速，请用正常速度的原片。')
    fps,frames = float(props['FPS']),int(props['Frames'])
    if not math.isfinite(fps) or fps<=0 or frames<=0:
        raise ValueError(f'「{name}」的帧率或时长不可用。')
    start = int(clip.GetSourceStartFrame())
    length = round(clip.GetDuration()*fps/timeline_fps)
    offset = float(clip.GetLeftOffset())
    base = timecode(props.get('Start TC') or '00:00:00:00',fps,str(props.get('Drop frame'))=='1')
    candidates = {start, start-base, start-int(props.get('Start') or 0)}
    viable = [x for x in candidates if x>=0 and x+length<=frames+2]
    def distance(x):
        return min(abs(x-offset),abs(x-offset*fps/timeline_fps))
    if not viable or min(map(distance,viable))>2:
        raise ValueError(f'「{name}」的素材入点无法核对，请检查是否有变速或复合片段。')
    first = min(viable,key=distance)
    if length<=0 or first>=frames:
        raise ValueError(f'「{name}」的有效时长不足一帧。')
    for standard in (24000/1001,30000/1001,60000/1001):
        if abs(fps-standard)<.001:fps=standard
    return Source(name,path,fps,first,min(frames,first+length),item=item)

def commit(project, sources, spans, reference=None, audit=None):
    pool = project.GetMediaPool()
    reference = reference or project.GetCurrentTimeline()
    ref = reference.GetSettings()
    infos = []
    for i,a,b in spans:
        src = sources[i]
        if not src.first <= a < b <= src.stop:
            raise ValueError('剪辑区间越界，已停止。')
        infos.append({'mediaPoolItem':src.item,'startFrame':a,'endFrame':b})
    if not infos:
        raise ValueError('请至少保留一段。')
    name = 'A-Roll V3 ' + datetime.now().strftime('%Y%m%d-%H%M%S')
    timeline = pool.CreateEmptyTimeline(name)
    if not timeline:
        raise ValueError('达芬奇未能创建新时间线，请检查媒体池权限和时间线名称。')
    project.SetCurrentTimeline(timeline)
    ident = timeline.GetUniqueId()
    keys = ['timelineFrameRate','timelineResolutionWidth','timelineResolutionHeight']
    def settings(d):
        return {k:str(d[k]) for k in keys if k in d}
    if settings(ref)!=settings(timeline.GetSettings()):
        timeline.SetSettings({'useCustomSettings':'1'})
        options=settings(ref)
        options['timelineFrameRate']=str(ref['timelineFrameRate']).removesuffix('.0')
        if str(ref.get('timelineDropFrameTimecode'))=='1' and 'DF' not in options['timelineFrameRate']:
            options['timelineFrameRate']+=' DF'
        timeline.SetSettings(options)
        if settings(ref)!=settings(timeline.GetSettings()):
            for k,v in options.items():
                timeline.SetSettings({k:v})
    output = timeline.GetSettings()
    if audit is not None:
        audit.update(name=name,source=settings(ref),output=settings(output))
    if settings(ref)!=settings(output):
        raise ValueError(f'新时间线「{name}」无法匹配原帧率和分辨率，已停止写入。')
    fps = float(str(output['timelineFrameRate']).split()[0])
    # Resolve can collapse multiple ranges of the same source in CreateTimelineFromClips.
    for number,info in enumerate(infos,1):
        if project.GetCurrentTimeline().GetUniqueId()!=ident:
            raise ValueError('当前时间线已切换，已停止写入。')
        if not pool.AppendToTimeline([info]):
            raise ValueError(f'无法向「{name}」写入第 {number} 段。')
    video = timeline.GetItemListInTrack('video',1) or []
    audio = [c for j in range(1,timeline.GetTrackCount('audio')+1)
             for c in timeline.GetItemListInTrack('audio',j) or []]
    if audit is not None:
        audit.update(length=timeline.GetEndFrame()-timeline.GetStartFrame(),
                     video=[[c.GetStart()-timeline.GetStartFrame(),c.GetDuration(),c.GetSourceStartFrame(),
                             c.GetSourceEndFrame(),c.GetName()] for c in video],
                     audio=[[c.GetStart()-timeline.GetStartFrame(),c.GetDuration(),c.GetSourceStartFrame(),
                             c.GetSourceEndFrame()] for c in audio])
    bad = []
    audio_at = {round(c.GetStart()) for c in audio}
    for n,(c,(i,a,b)) in enumerate(zip(video,spans),1):
        if (abs(c.GetSourceStartFrame()-a)>2 or abs(c.GetDuration()-(b-a)*fps/sources[i].fps)>1.01 or
            round(c.GetStart()) not in audio_at or
            (n>1 and video[n-2].GetEnd()!=c.GetStart())):
            bad.append(n)
    if len(video)!=len(spans) or len(audio)<len(spans) or bad:
        raise ValueError(f'新时间线「{name}」需要检查。预期 {len(spans)} 段，视频 {len(video)} 段，音频 {len(audio)} 段，异常段号 {bad}。')
    return timeline

def as_dict(s):
    return dict(name=s.name,path=s.path,fps=s.fps,first=s.first,stop=s.stop)
def analyze_local(request,temp,ui=None):
    runtime=json.loads((ROOT/'runtime.json').read_bytes())
    env=dict(os.environ)
    for k in list(env):
        if k.startswith(("PYTHON","DYLD_","MLX_")):env.pop(k)
    env.update(HF_HOME=runtime['cache'],HF_HUB_DISABLE_TELEMETRY='1',HF_HUB_OFFLINE='1',PYTHONNOUSERSITE='1',PYTHONUTF8='1')
    (temp/'request.json').write_bytes(json.dumps(request).encode())
    logfile=temp/'worker.log'
    with logfile.open('wb') as log:
        child=subprocess.Popen([runtime['python'],'-u',str(ROOT/'analyze.py'),str(temp)],env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
        try:
            last=''
            while child.poll() is None:
                if ui is not None and ui.poll() is not None:raise InterruptedError()
                line=logfile.read_bytes().decode('utf-8','ignore').strip().splitlines()
                if line and line[-1]!=last:
                    last=line[-1]
                    (temp/'progress').write_bytes(last[:80].encode())
                time.sleep(.25)
        finally:
            if child.poll() is None:
                try:os.killpg(child.pid,signal.SIGTERM)
                except ProcessLookupError:pass
                child.wait()
    if child.returncode or not (temp/'review.json').exists():
        if (temp/'error').exists():raise ValueError((temp/'error').read_bytes().decode('utf8','replace'))
        raise ValueError(logfile.read_bytes()[-650:].decode('utf8','replace'))
    return json.loads((temp/'review.json').read_bytes())

def record_folder():
    return Path.home()/'Movies'/'口播工作台 V3'


def previous(project,tl):
    name=tl.GetName()
    if Path(name).name!=name:return
    if name.startswith('A-Roll V3 '):path=record_folder()/(name+'.json')
    elif name.startswith('A-Roll V2 自然 '):path=Path.home()/'Movies'/'口播初剪 V2'/(name+'.json')
    else:return
    if not path.is_file():return
    record=json.loads(path.read_bytes())
    if record['check']['name']!=name or record.get('timelineId',tl.GetUniqueId())!=tl.GetUniqueId():
        raise ValueError('找到了同名的其他时间线，请从原片时间线重新分析。')
    if record.get('projectId',project.GetUniqueId())!=project.GetUniqueId():
        raise ValueError('这份剪辑清单属于其他工程。')
    return record


def reopen_sources(project,tl,record,notes=None):
    # Match the actual clips before allowing an old decision list to supply edit points.
    clips=sorted(tl.GetItemListInTrack('video',1) or [],key=lambda c:c.GetStart())
    audit=record['check']['video']
    if not clips:raise ValueError('当前时间线没有可用的原片。')
    paths={s['path'] for s in record['sources']}
    found={};actual=[]
    for c in clips:
        item=c.GetMediaPoolItem()
        path=item.GetClipProperty('File Path') if item else None
        if path in paths:found[path]=item
        actual.append([c.GetStart()-tl.GetStartFrame(),c.GetDuration(),c.GetSourceStartFrame(),
                       c.GetSourceEndFrame(),c.GetName(),bool(c.GetClipEnabled()),path in paths])
    if not found:
        raise ValueError('当前时间线没有匹配的媒体文件，未加载同名记录。')
    if notes is not None and actual!=[list(v)+[True,True] for v in audit]:
        notes.append('当前 V1 与初剪记录有差异。看板载入的是当时保存的剪辑，未合并后续修改。')
    if notes is not None:
        notes.append('另建时间线仅使用原片和同期声，不复制调色、特效或其他轨道。')
    if any(s['path'] not in found for s in record['sources']):
        for n in range(1,project.GetTimelineCount()+1):
            original=project.GetTimelineByIndex(n)
            if original.GetName()!=record['original']:continue
            for g in tracks(original).values():
                for clip in g:
                    item=clip.GetMediaPoolItem()
                    if item:found.setdefault(item.GetClipProperty('File Path'),item)
    sources=[]
    for s in record['sources']:
        if s['path'] not in found or not Path(s['path']).is_file():
            raise ValueError('请重新连接原素材 '+s['name'])
        sources.append(Source(**s,item=found[s['path']]))
    if 'keys' in record and [cache_key(s) for s in record['sources']]!=record['keys']:
        raise ValueError('原片文件已发生变化，请从原片时间线重新分析。')
    return sources


def busy(tl):
    return any(tl.GetItemListInTrack('subtitle',k) for k in range(1,tl.GetTrackCount('subtitle')+1))


def write_private(path,content):
    with os.fdopen(os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600),'wb') as f:
        f.write(content.encode('utf8'))


def positions_for(tl,clips):
    return [[int(c.GetStart()-tl.GetStartFrame()),int(c.GetDuration())] for c in clips]


def run(host):
    project=host.GetProjectManager().GetCurrentProject()
    tl=project and project.GetCurrentTimeline()
    if not tl:raise ValueError('请打开有口播原片的时间线。')
    pid=project.GetUniqueId();tid=tl.GetUniqueId()
    fps=rate(tl.GetSettings()['timelineFrameRate'])
    try:record=previous(project,tl)
    except ValueError:record=None
    groups=tracks(tl)
    config=panel('setup',dict(name=tl.GetName(),resume=bool(record),subtitleBusy=bool(busy(tl)),
        tracks=[dict(index=k,name=tl.GetTrackName('video',k) or '',count=len(v)) for k,v in groups.items()]))
    if not config:return
    task=config['mode'];old=record if config['resume'] else None
    track=1 if old else config['track'];clips=groups[track]
    pos=positions_for(tl,clips)
    if task=='subs' and any(a[0]+a[1]>b[0] for a,b in zip(pos,pos[1:])):
        raise ValueError('字幕模式需要无重叠的视频轨。')
    if old:
        notes=[];sources=reopen_sources(project,tl,old,notes)
        info=old['sources'];base=old.get('base',old['decisions'])
        original=old['original'];warning=''.join(notes[:1]) if len(notes)>1 else ''
        atoms=old.get('atoms')
    else:
        sources=[source_for(c,fps) for c in clips]
        info=[as_dict(x) for x in sources]
        with tempfile.TemporaryDirectory() as td:
            temp=Path(td);ui=subprocess.Popen([str(PANEL),'progress',str(temp/'progress')])
            try:data=analyze_local(dict(sources=info,script=config['script'],mode=task),temp,ui)
            finally:
                if ui.poll() is None:ui.terminate()
                ui.wait()
        if data['sources']!=info:raise ValueError('原片校验失败。')
        original=tl.GetName();base=data['presets'][0]['rows'];warning=data['warning'];atoms=None
    keys=[cache_key(s) for s in info]
    if not atoms:
        atoms,missing=partition(info,base)
        if missing:warning+=' 以下原片缺少逐词缓存，只能按段编辑。'+'、'.join(missing)
    atoms=expand(atoms,info,fps)
    if any(a['parent']>=len(base) for a in atoms):raise ValueError('剪辑记录不完整。')
    if task=='subs' and busy(tl):warning='已有字幕轨内容。保留现有字幕，本次仅导出 SRT。'
    board=payload(info,base,atoms,fps,task,track,(old or {}).get('labels'),warning,pos if task=='subs' else [])
    board['busy']=bool(busy(tl));board['title']=tl.GetName()
    if old and not warning:
        board['prior']=old['check']['video']
    result=panel('review',board)
    if not result:return
    current=host.GetProjectManager().GetCurrentProject()
    if not current or current.GetUniqueId()!=pid or not current.GetCurrentTimeline() or current.GetCurrentTimeline().GetUniqueId()!=tid:
        raise ValueError('工程或时间线已改变，未写入。')
    fresh=tracks(tl).get(track,[])
    check=reopen_sources(project,tl,old) if old else [source_for(c,fps) for c in fresh]
    if ([as_dict(x) for x in check]!=info or keys!=[cache_key(s) for s in info] or
            rate(tl.GetSettings()['timelineFrameRate'])!=fps or positions_for(tl,fresh)!=pos):
        raise ValueError('原片段发生改变，请重新分析。')
    rows=edited(base,atoms,result['keep'])
    ids=set(result['keep'])
    for i,x in enumerate(atoms):x['keep']=i in ids
    spans=ranges(atoms,ids)
    if task=='subs' and len(ids)!=len(atoms):raise ValueError('仅字幕模式不能改变剪点。')
    if any((b-a)*fps/sources[i].fps<.9999 for i,a,b in spans):
        raise ValueError('单独保留的片段不足一帧，请多保留相邻的字。')
    cues=result['cues'];export=result['action']=='srt'
    captions=export or task in ('both','subs')
    if captions and not cues:raise ValueError('没有可写入的字幕。')
    folder=record_folder();folder.mkdir(mode=0o700,parents=True,exist_ok=True)
    stamp=datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    audit={};markers=0;log=None
    # Check the cue mapping before making any changes. After writing Resolve
    # supplies the authoritative frame positions, including fractional-rate rounding.
    items=[];offset=0
    for i,a,b in spans:
        n=max(1,round((b-a)*fps/info[i]['fps']))
        t,n=pos[i] if task=='subs' else (offset,n)
        items.append([t,n,a]);offset=t+n
    if export and board.get('prior') and all((i in ids)==w[6] for i,w in enumerate(board['words'])):
        items=board['prior']
    if captions:mapped=map_cues(cues,atoms,ids,spans,items,fps,info)
    if not export and task!='subs':
        out=commit(project,sources,spans,reference=tl,audit=audit)
        items=audit['video']
        log=folder/(out.GetName()+'.json')
        state=dict(original=original,projectId=pid,timelineId=out.GetUniqueId(),keys=keys,sources=info,
                   base=base,atoms=atoms,decisions=rows,check=audit,labels=result['labels'])
        write_private(log,json.dumps(state,ensure_ascii=False))
        for (i,a,b),v in zip(spans,items):
            for z in rows:
                if not(z['keep'] and z['source']==i and a<=z['first']<b and z.get('reason') and not z['suggest']):continue
                offset=min(v[1]-1,round((z['first']-a)*fps/sources[i].fps))
                label=z['reason'];color='Blue' if '位置' in label else 'Red' if '转录' in label else 'Yellow'
                if out.AddMarker(int(v[0]+offset),color,label,z['text'][:90],1):markers+=1
        note=f'已另建「{out.GetName()}」 · {len(spans)} 段 · {markers} 个复核标记。原时间线保留。'
        if captions:mapped=map_cues(cues,atoms,ids,spans,items,fps,info)
    else:
        out=tl;note='已导出 SRT，未修改时间线。' if export else '时间线「'+tl.GetName()+'」'
    if captions:
        path=folder/('口播字幕 '+stamp+'.srt')
        write_private(path,srt(mapped,fps))
        actual=[]
        if not export:
            try:
                actual=apply_srt(project,out,path,mapped)
                note+='\n已写入并核对 '+str(len(actual))+' 条字幕。'
            except Exception as ex:
                note+='\n字幕写入或校验未完成。'+str(ex)
        note+='\n'+str(path)
        write_private(path.with_suffix('.json'),json.dumps(dict(fps=fps,cues=mapped,actual=actual,
            timeline=out.GetName(),spans=spans,video=items),ensure_ascii=False))
    if log:
        if project.GetCurrentTimeline().GetUniqueId()==out.GetUniqueId():
            out.SetCurrentTimecode(out.GetStartTimecode())
        note+='\n可在新时间线上再次运行 V3 继续编辑。'
    dialog(note)


def main(resolve):
    try:run(resolve)
    except InterruptedError:return
    except Exception as ex:
        import traceback
        trace(traceback.format_exc()[-240:])
        dialog('口播工作台未完成操作。\n'+str(ex))
