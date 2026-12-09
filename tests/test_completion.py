import unittest
from envelope_studio.completion import tag_prefix, complete_tag, unique_names, canonical_name

class CompletionTests(unittest.TestCase):
    def test_last_tag_completion(self):
        self.assertEqual(tag_prefix('cute, out'), 'out')
        self.assertEqual(complete_tag('cute, out','outline'),'cute, outline')
        self.assertEqual(complete_tag('cute, outline, ','dog'),'cute, outline, dog')
        self.assertEqual(complete_tag('do','dog'),'dog')
    def test_canonical_names(self):
        self.assertEqual(unique_names(['Dogs','dogs','', '  Animals ','DOGS']), ['Animals','Dogs'])
        self.assertEqual(canonical_name(' dogs ',['Dogs']),'Dogs')
        self.assertEqual(canonical_name('bunny',['Dogs']),'bunny')
