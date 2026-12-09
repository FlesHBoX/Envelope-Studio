import unittest
from unittest.mock import patch
from envelope_studio.artwork import SVGRepoProvider, IconifyProvider, SearchPage, SearchSession, paginated_args, page_info


def row(i):
    return {'id':i,'slug':f'dog-{i}','title':f'Dog {i}','license':{'name':'CC0'}}


class PaginationTests(unittest.TestCase):
    def test_server_schema(self):
        base={'query':'dog','limit':24,'style':'outlined'}
        self.assertEqual(paginated_args(base,{'properties':{'page':{'default':1}}},2),{**base,'page':2})
        self.assertEqual(paginated_args(base,{'properties':{'page':{'minimum':0}}},2),{**base,'page':1})
        self.assertEqual(paginated_args(base,{'properties':{'offset':{}}},3),{**base,'offset':48})
        self.assertEqual(paginated_args(base,{'properties':{'cursor':{}}},2,'abc'),{**base,'cursor':'abc'})
        with self.assertRaises(ValueError):paginated_args(base,{'properties':{}},2)
        self.assertNotIn('page',base)

    def test_metadata_and_fallback(self):
        self.assertEqual(page_info({'pagination':{'has_more':False}},24,1),(False,None))
        self.assertEqual(page_info({'pagination':{'next_cursor':'xyz'}},5,1),(True,'xyz'))
        self.assertEqual(page_info({'total_pages':3},24,3),(False,None))
        self.assertEqual(page_info({'total_count':48},24,1),(True,None))
        self.assertEqual(page_info({'total_count':48},24,2),(False,None))
        self.assertEqual(page_info([],24,1),(True,None))
        self.assertEqual(page_info([],12,2),(False,None))
        self.assertEqual(page_info({'has_more':True},0,2),(False,None))

    def test_search_pages_preserve_query_and_style(self):
        p=SVGRepoProvider()
        with patch.object(p,'_call',side_effect=[{'icons':[row(i) for i in range(24)],'pagination':{'has_more':True}}, {'icons':[row(24)],'pagination':{'has_more':False}}]) as call:
            first=p.search_page('dog','outlined')
            second=p.search_page('dog','outlined',2,first.cursor)
        self.assertTrue(first.has_more);self.assertFalse(second.has_more)
        self.assertEqual(len(first.results),24);self.assertEqual(second.results[0]['id'],'24')
        self.assertEqual(call.call_args_list[0].args,('search_icons',{'query':'dog','limit':24,'style':'outlined'}))
        self.assertEqual(call.call_args_list[1].args,('search_icons',{'query':'dog','limit':24,'style':'outlined','_pagination':{'page':2,'cursor':None}}))

    def test_deduplicate_and_stop_repeated_page(self):
        s=SearchSession('SVG Repo','dog','all');p=SVGRepoProvider()
        first=[p._record(row(i)) for i in range(24)]
        self.assertEqual(len(s.append(SearchPage(first,True))),24)
        second=[p._record(row(i)) for i in range(20,44)]
        self.assertEqual(len(s.append(SearchPage(second,True))),20)
        self.assertEqual(s.page,2);self.assertTrue(s.has_more)
        self.assertEqual(s.append(SearchPage(second,True)),[]);self.assertFalse(s.has_more)
        self.assertEqual(len(s.seen),44)
        self.assertEqual(SearchSession('SVG Repo','cat','all').seen,set())

    def test_iconify_is_single_page(self):
        p=IconifyProvider()
        with patch.object(p,'search',return_value=[{'id':'test'}]) as search:
            self.assertFalse(p.search_page('dog').has_more)
            self.assertEqual(p.search_page('dog',page=2).results,[])
            search.assert_called_once()
