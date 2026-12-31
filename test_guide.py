import re
import unittest

import guide
from i18n import EN


class GuideTests(unittest.TestCase):
    def test_both_languages_have_the_same_guides_and_working_links(self):
        turkish, english = guide.load('tr'), guide.load('en')
        self.assertEqual([g['id'] for g in turkish], [g['id'] for g in english])
        for guides in (turkish, english):
            ids = {g['id'] for g in guides}
            self.assertEqual(len(ids), len(guides))
            for g in guides:
                self.assertTrue(g['text'].strip() and g['section'], g['id'])
                self.assertLessEqual(set(re.findall(r'\[\[(\w+)\]\]', g['text'])), ids)
                self.assertNotIn('[[', guide.to_html(g, guides, '#000'))
                self.assertNotIn('**', guide.to_html(g, guides, '#000'))

    def test_english_guide_shows_translated_button_names(self):
        text = ' '.join(g['text'] for g in guide.load('en'))
        self.assertEqual(re.findall(r'[çğışÇĞİŞ]\w*', text), [])
        self.assertIn(f"**{EN['Playlist oluştur']}**", text)

    def test_search_ignores_accents_and_ranks_titles_first(self):
        guides = guide.load('tr')
        self.assertEqual(guide.search(guides, 'GUNCELLEME')[0]['id'], 'guncelle')
        self.assertEqual(guide.search(guides, 'kısayol')[0]['id'], 'kisayol')
        self.assertEqual(guide.search(guides, 'shift')[0]['id'], 'coklu')
        self.assertEqual(guide.search(guides, 'olmayanbirsozcuk'), [])
        self.assertEqual(len(guide.search(guides, '')), len(guides))


if __name__ == '__main__':
    unittest.main()
