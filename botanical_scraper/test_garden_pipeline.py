"""联动调度回归测试：只用临时数据与替身，不访问网站。"""
import csv
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from models import Comment, read_csv, write_csv
from garden_pipeline import Garden, select_candidates, verified_name, run_pipeline, load_inventory, StopPipeline


class PipelineTests(unittest.TestCase):
    def test_exact_alias_accepts_main_garden_not_subspot_or_other_city(self):
        garden = Garden('北京', '北京', '国家植物园', ('国家植物园(原北京植物园)',))
        items = [
            {'title': '北京国家植物园(原北京植物园)游玩攻略', 'href': 'https://you.ctrip.com/sight/beijing1/5217.html'},
            {'title': '广州中国科学院华南国家植物园游玩攻略', 'href': 'https://you.ctrip.com/sight/guangzhou152/6794.html'},
            {'title': '北京国家植物园北园-卧佛寺游玩攻略', 'href': 'https://you.ctrip.com/sight/beijing1/5164.html'},
        ]
        rows = select_candidates(garden, items)
        self.assertEqual([r['spot_id'] for r in rows], ['5217'])
        self.assertEqual(verified_name(garden, ['国家植物园(原北京植物园)'], '北京国家植物园攻略'), '国家植物园(原北京植物园)')
        self.assertEqual(verified_name(garden, ['国家植物园'], '广州旅游攻略'), '')

    def test_arboretum_does_not_require_word_botanical_garden(self):
        garden = Garden('辽宁', '营口', '熊岳树木园', ('熊岳植物园',))
        self.assertEqual(len(select_candidates(garden, [
            {'title': '营口熊岳树木园游玩攻略', 'href': 'https://you.ctrip.com/sight/yingkou692/123.html'}])), 1)
        self.assertEqual(verified_name(garden, ['熊岳树木园'], '营口熊岳树木园游玩攻略'), '熊岳树木园')

    def test_keyword_in_snippet_does_not_turn_hotel_into_garden(self):
        garden = Garden('上海', '上海', '上海植物园', ())
        rows = select_candidates(garden, [{'title': '上海好酒店', 'snippet': '上海植物园附近',
                                            'href': 'https://you.ctrip.com/sight/shanghai2/222.html'}])
        self.assertEqual(rows, [])

    def test_inventory_requires_city_and_preserves_aliases(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'gardens.tsv'
            path.write_text('province\tcity\tname\taliases\n上海\t上海\t上海植物园\t别名一|别名二\n', encoding='utf-8-sig')
            self.assertEqual(load_inventory(path)[0].aliases, ('别名一', '别名二'))

    def test_discovery_immediately_followed_by_collection_then_next_garden(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); events = []
            gardens = [Garden('甲省', '甲城', '甲植物园', ()), Garden('乙省', '乙城', '乙植物园', ())]
            def search(g, state):
                events.append('search:' + g.name)
                return {'url': 'https://you.ctrip.com/sight/test1/' + ('1' if g.city=='甲城' else '2') + '.html',
                        'spot_id': '1' if g.city=='甲城' else '2', 'name': g.name}
            def collect(g, target, output, checkpoint):
                events.append('collect:' + g.name)
                rows=read_csv(output); rows.append(Comment('带父母出行', '', 'ctrip', g.name, target['url']))
                write_csv(rows, output)
                return {'status': 'no_more_visible', 'count': 1}
            result = run_pipeline(gardens, root, [], search, collect)
            self.assertEqual(events, ['search:甲植物园','collect:甲植物园','search:乙植物园','collect:乙植物园'])
            self.assertEqual(result['raw_count'], 2)
            self.assertEqual(result['keyword_count'], 2)
            events.clear()
            run_pipeline(gardens, root, [], search, collect)
            self.assertEqual(events, [])

    def test_existing_alias_is_skipped_without_search(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); baseline=root/'old.csv'; work=root/'new'
            write_csv([Comment('评论', '', 'ctrip', '厦门园林植物园', 'https://you.ctrip.com/sight/xiamen21/8625.html')],baseline)
            g=Garden('福建','厦门','厦门植物园',('厦门园林植物园',))
            def forbidden(*args):raise AssertionError('should not search or collect')
            result=run_pipeline([g],work,[baseline],forbidden,forbidden)
            self.assertEqual(result['raw_count'],1)
            self.assertEqual(baseline.read_bytes()[:3],b'\xef\xbb\xbf')

    def test_same_sight_id_not_collected_twice_across_alias_gardens(self):
        with tempfile.TemporaryDirectory() as directory:
            gardens=[Garden('省','城市','植物园甲',()),Garden('省','城市','植物园乙',())];calls=[]
            def search(g,s):return {'url':'https://you.ctrip.com/sight/test1/10.html','spot_id':'10','name':g.name}
            def collect(g,t,o,c):calls.append(g.name);return {'status':'no_content','count':0}
            run_pipeline(gardens,Path(directory),[],search,collect)
            self.assertEqual(calls,['植物园甲'])

    def test_access_restriction_stops_entire_pipeline_and_resume(self):
        with tempfile.TemporaryDirectory() as directory:
            gardens=[Garden('省','甲城','甲植物园',()),Garden('省','乙城','乙植物园',())];calls=[]
            def search(g,s):calls.append(g.name);raise StopPipeline('blocked','出现安全验证')
            result=run_pipeline(gardens,Path(directory),[],search,lambda *a:None)
            self.assertEqual(result['status'],'blocked')
            self.assertEqual(calls,['甲植物园'])
            run_pipeline(gardens,Path(directory),[],search,lambda *a:None)
            self.assertEqual(calls,['甲植物园'])

    def test_limited_collector_stops_before_second_search(self):
        with tempfile.TemporaryDirectory() as directory:
            gardens=[Garden('省','甲城','甲植物园',()),Garden('省','乙城','乙植物园',())];calls=[]
            def search(g,s):calls.append(g.name);return {'url':'https://you.ctrip.com/sight/test1/10.html','spot_id':'10','name':g.name}
            result=run_pipeline(gardens,Path(directory),[],search,lambda *a:{'status':'limited','count':0,'reason':'HTTP 429'})
            self.assertEqual(result['status'],'blocked')
            self.assertEqual(calls,['甲植物园'])

    def test_interrupted_garden_with_partial_rows_resumes_collection_without_search(self):
        import json
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);g=Garden('省','甲城','甲植物园',())
            target={'url':'https://you.ctrip.com/sight/test1/10.html','spot_id':'10','name':g.name}
            write_csv([Comment('部分正文', '', 'ctrip', g.name, target['url'])],root/'comments.csv')
            (root/'pipeline.json').write_text(json.dumps({'status':'interrupted','gardens':{g.key:{'status':'interrupted','target':target}},'spots':{'10':{'garden':g.key,'status':'running'}}}),encoding='utf-8')
            calls=[]
            def collect(g,t,o,c):calls.append(t['spot_id']);return {'status':'no_more_visible','count':0}
            result=run_pipeline([g],root,[],lambda *a: (_ for _ in ()).throw(AssertionError('no new search')),collect)
            self.assertEqual(calls,['10'])
            self.assertEqual(result['raw_count'],1)

    def test_own_checkpoint_limit_stops_before_search(self):
        from checkpoint import save_checkpoint
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);save_checkpoint({'ctrip':{'status':'limited'}},root/'comments.checkpoint.json')
            def forbidden(*a):raise AssertionError('blocked must not run')
            result=run_pipeline([Garden('省','市','园',())],root,[],forbidden,forbidden)
            self.assertEqual(result['status'],'blocked')

    def test_known_spot_id_in_baseline_cannot_be_collected_again(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);baseline=root/'old.csv'
            write_csv([Comment('评论', '', 'ctrip', '另外一个园区名称', 'https://you.ctrip.com/sight/test1/10.html')],baseline)
            g=Garden('省','甲城','甲植物园',())
            result=run_pipeline([g],root/'work',[baseline],lambda *a:{'url':'https://you.ctrip.com/sight/test1/10.html','spot_id':'10','name':g.name},
                                lambda *a: (_ for _ in ()).throw(AssertionError('duplicate collect')))
            self.assertEqual(result['raw_count'],1)


if __name__=='__main__':unittest.main()
