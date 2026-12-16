import unittest
from unittest.mock import MagicMock
from ar2types import Source, ranges, timecode
from bridge import commit
from cutter import decide,cut
from phrases import units
import wave, tempfile

def clauses(*texts):
    return [dict(src=0,a=i,b=i+.75,t=i,end=i+.75,risk=False,text=t,voice=.9,front=.9,pose=None) for i,t in enumerate(texts)]

class Rules(unittest.TestCase):
    def test_retake(self):
        r=clauses("今天我们来介绍","今天我们来介绍一款新产品","这款产品很轻")
        decide(r,[])
        self.assertEqual([bool(z.get('drop')) for z in r],[True,False,False])
    def test_emphasis_and_improvisation(self):
        r=clauses("很","很","非常重要","我刚想起一件事","去年我也遇到过","我们下期见","OK")
        decide(r,[],"这件事非常重要。我们下期见。")
        self.assertEqual([bool(z.get('drop')) for z in r],[False]*6+[True])
    def test_uncertain(self):
        r=clauses("今天我们来介绍","今天我们来介绍一款新产品","这款产品很轻")
        r[0]['risk']=True
        decide(r,[])
        self.assertFalse(r[0].get('drop'))
    def test_parallel(self):
        for a,b in [('第一点是清洗','第二点是保养'),('风速达到三米每秒','风速达到五米每秒'),('这个可以用','这个不可以用')]:
            r=clauses(a,b)
            decide(r,[])
            self.assertFalse(any(z.get('drop') for z in r))
    def test_time(self):
        self.assertEqual(timecode('01:00:00;00',60000/1001),215784)
        self.assertEqual(timecode('01:00:00:00',30),108000)
    def test_restore(self):
        rows=[dict(source=s,first=a,stop=b) for s,a,b in [(0,1,2),(0,2,3),(0,3,4),(1,4,5)]]
        self.assertEqual(ranges(rows,{0,2,3}),[(0,1,2),(0,3,4),(1,4,5)])
        self.assertEqual(ranges(rows,range(4)),[(0,1,4),(1,4,5)])
        with self.assertRaises(ValueError):ranges(rows,set())
    def test_pause_and_source_offset(self):
        r=clauses("第一句话","第二句话")
        r[0].update(b=.37,end=.37)
        decide(r,[])
        with tempfile.NamedTemporaryFile() as f:
            with wave.open(f.name,'wb') as w:
                w.setparams((1,2,16000,0,'NONE','NONE'))
                w.writeframes(bytes(64000))
            result=cut(r,dict(first=1000,stop=1120,fps=60),dict(blocks=[]),f.name)
        self.assertEqual(ranges(result,range(len(result))),[(0,1000,1120)])
        self.assertTrue(any(x['reason']=='压缩停顿' for x in result))
    def test_source_index(self):
        r=units(dict(blocks=[dict(text='晴天。',words=[[0,.2,'晴'],[.2,.4,'天']],risk=False)]),3)
        self.assertEqual(r[0]['src'],3)
    def test_no_write_on_timeline_switch(self):
        project=MagicMock()
        tl=project.GetCurrentTimeline.return_value
        tl.GetSettings.return_value={'timelineFrameRate':'30'}
        pool=project.GetMediaPool.return_value
        new=pool.CreateEmptyTimeline.return_value
        new.GetSettings.return_value=tl.GetSettings()
        source=Source('test','unused',30,0,100)
        with self.assertRaisesRegex(ValueError,'切换'):
            commit(project,[source],[(0,10,50)])
        pool.AppendToTimeline.assert_not_called()
    def test_bounds(self):
        project=MagicMock()
        with self.assertRaisesRegex(ValueError,'越界'):
            commit(project,[Source('test','unused',30,0,100)],[(0,90,110)])
        project.GetMediaPool.return_value.CreateEmptyTimeline.assert_not_called()
