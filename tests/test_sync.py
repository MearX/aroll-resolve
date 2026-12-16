import unittest
from unittest.mock import MagicMock
from timeline3 import map_cues,rate,srt,apply_srt,expand

class Timing(unittest.TestCase):
    def test_mixed_and_rounding(self):
        atoms=[dict(source=i,first=a,stop=b) for i,a,b in [(0,100,200),(0,200,300),(1,25,75)]]
        c=map_cues([[0,1,'第一句'],[2,2,'第二句']],atoms,{0,1,2},[(0,100,300),(1,25,75)],[[0,79,99],[79,48,25]],24,[{'fps':60000/1001},{'fps':25}])
        self.assertEqual(c,[[0,79,'第一句'],[79,127,'第二句']])
    def test_srt_gaps(self):
        atoms=[dict(source=k,first=0,stop=60) for k in range(2)]
        c=map_cues([[0,0,'第一段'],[1,1,'第二段']],atoms,{0,1},[(0,0,60),(1,0,60)],[[60,60,0],[300,60,0]],30,[{'fps':30}]*2)
        self.assertIn('00:00:10,000 --> 00:00:12,000',srt(c,30))
        self.assertIn('00:16:41,000',srt([[30000,30060,'test']],rate('29.97 DF')))
    def test_keep_existing(self):
        p=MagicMock();tl=p.GetCurrentTimeline.return_value
        tl.GetTrackCount.return_value=1;tl.GetItemListInTrack.return_value=[1]
        with self.assertRaisesRegex(ValueError,'已有字幕'):apply_srt(p,tl,'demo',[])
        p.GetMediaPool.assert_not_called()
    def test_approximation(self):
        arr=expand([dict(source=0,first=10,stop=18,text='炉油')],[{'fps':59.94}],24)
        self.assertEqual([a['text'] for a in arr],['炉','油'])
        self.assertTrue(all(x['approx'] for x in arr))
