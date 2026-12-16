import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock,patch
import bridge
from ar2board import partition,edited
from ar2types import ranges


class TranscriptTest(unittest.TestCase):
    def setUp(self):
        self.sources=[dict(first=100,stop=220,path='fake.mov',fps=30,name='fake.mov')]
        self.rows=[dict(source=0,first=a,stop=b,text=text,suggest=drop,reason='重说' if drop else '')
                   for a,b,text,drop in [(100,160,'我们，',True),(160,220,'我们说。',False)]]
        self.asr=dict(blocks=[dict(words=[[0,.3,'我'],[.9,1.5,'们'],[2,2.3,'我'],[2.3,2.6,'们'],[2.6,4,'说']])])

    def test_merge_and_restore(self):
        atoms,missing=partition(self.sources,self.rows,[self.asr])
        self.assertFalse(missing)
        self.assertTrue(any(not x['text'] for x in atoms))
        self.assertEqual(ranges(atoms,range(len(atoms))),[(0,100,220)])
        ids={i for i,x in enumerate(atoms) if x['keep']}
        self.assertEqual(ranges(atoms,ids),[(0,160,220)])
        ids.add(0);ids.remove(len(atoms)-2)
        result=edited(self.rows,atoms,ids)
        self.assertEqual(ranges(result,[i for i,x in enumerate(result) if x['keep']]),ranges(atoms,ids))
        self.assertEqual(len(ranges(atoms,ids)),3)
        self.assertEqual(''.join(x['text'] for x in result),'我们，我们说。')
        self.assertTrue(result[0]['suggest'] and result[0]['keep'])

    def test_multiple_sources(self):
        s=self.sources*2
        r=self.rows+[dict(x,source=1) for x in self.rows]
        a,_=partition(s,r,[self.asr,self.asr])
        self.assertEqual(ranges(a,range(len(a))),[(0,100,220),(1,100,220)])
        with self.assertRaises(ValueError):edited(r,a,[-1])

    def test_resume_and_save(self):
        with tempfile.TemporaryDirectory() as td:
            folder=Path(td)
            src=folder/'fake.mov';src.touch()
            self.sources[0]['path']=str(src)
            host=MagicMock()
            project=host.GetProjectManager.return_value.GetCurrentProject.return_value
            project.GetUniqueId.return_value='project'
            tl=project.GetCurrentTimeline.return_value
            tl.GetUniqueId.return_value='first'
            tl.GetName.return_value='A-Roll V3 original'
            tl.GetSettings.return_value={'timelineFrameRate':30}
            tl.GetStartFrame.return_value=0;tl.GetTrackCount.side_effect=lambda k:1 if k=='video' else 0;tl.GetTrackName.return_value='V1'
            c=MagicMock()
            c.GetMediaPoolItem.return_value.GetClipProperty.return_value=str(src)
            c.GetStart.return_value=0;c.GetDuration.return_value=60
            c.GetSourceStartFrame.return_value=160;c.GetSourceEndFrame.return_value=219
            c.GetName.return_value='fake.mov'
            tl.GetItemListInTrack.return_value=[c]
            atoms,_=partition(self.sources,self.rows,[self.asr])
            old=dict(original='original',sources=self.sources,decisions=self.rows,
                     atoms=atoms,check=dict(name=tl.GetName(),video=[[0,60,160,219,'fake.mov']]))
            path=folder/(tl.GetName()+'.json');path.write_text(json.dumps(old))
            keep=[0,len(atoms)-1]
            def commit(project,sources,spans,reference,audit):
                self.assertEqual(spans,ranges(atoms,keep))
                out=MagicMock();out.GetName.return_value='A-Roll V3 modified'
                out.GetUniqueId.return_value='second'
                audit.update(name=out.GetName(),video=[[0,8],[8,42]])
                return out
            with patch.object(bridge,'record_folder',return_value=folder),patch.object(bridge,'panel',side_effect=[dict(track=1,mode='edit',resume=True),dict(keep=keep,labels={},cues=[],action='write')]),patch.object(bridge,'commit',side_effect=commit),patch.object(bridge,'dialog'):
                bridge.run(host)
                out=json.loads((folder/'A-Roll V3 modified.json').read_bytes())
                self.assertEqual([i for i,x in enumerate(out['atoms']) if x['keep']],keep)
                self.assertEqual(out['original'],'original')
                self.assertEqual(json.loads(path.read_bytes()),old)
