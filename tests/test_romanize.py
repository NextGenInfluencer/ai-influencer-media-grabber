"""Romanized sing-along spelling for Korean and Greek."""
import tests._isolation  # noqa: F401  (must precede application imports)
import unittest

from assets.lyric_tracks import make_translation
from assets.romanize import line_for, romanize
from captions import DEFAULT_STYLE, ass_text, layout_rows, validate_edit

KOREAN = {
    '사랑해': 'saranghae', '안녕하세요': 'annyeonghaseyo', '너를 사랑해 이 밤에': 'neoreul saranghae i bame',
    '보고 싶어': 'bogo sipeo', '같이': 'gachi', '굳이': 'guji', '붙여': 'bucheo', '좋아해': 'joahae', '좋은': 'joeun',
    '좋다': 'jota', '많아': 'mana', '많고': 'manko', '싫어': 'sireo', '괜찮아': 'gwaenchana', '않는': 'anneun',
    '있어': 'isseo', '있는': 'inneun', '없어': 'eopseo', '없는': 'eomneun', '못해': 'motae', '축하': 'chuka', '닫혀': 'dacheo',
    '입맞춤': 'immatchum', '했는데': 'haenneunde', '설날': 'seollal', '신라': 'silla', '독립': 'dongnip', '종로': 'jongno',
    '읽고': 'ilgo', '읽어': 'ilgeo', '앉아': 'anja', '밟다': 'bapda', '넓은': 'neolbeun', '꽃': 'kkot', '꽃이': 'kkochi',
    '꽃잎': 'kkonnip', '빛나는': 'binnaneun', '끝나지': 'kkeunnaji', '밖에': 'bakke', '부엌': 'bueok', '희망': 'himang',
    '가져가': 'gajeoga', '물론': 'mullon', '사람': 'saram', '별': 'byeol', '강아지': 'gangaji', '심장이': 'simjangi',
    '좋네': 'jonne', '몇 년': 'myeot nyeon', '옷을': 'oseul', '앞으로': 'apeuro', '왜': 'wae', '뭐야': 'mwoya', 'ㅋㅋ': 'kk',
    '밤의': 'bamui', '밤이': 'bami', '판의': 'panui', '너의': 'neoui', '의미': 'uimi', '무늬': 'muni',
    '못 와': 'mod wa', '못 오는': 'mod oneun', '못 가': 'mot ga', '연못 와': 'yeonmot wa',
}
GREEK = {
    'αγάπη': 'agapi', 'Σε αγαπώ': 'Se agapo', 'για σένα': 'ya sena', 'Γεια σου': 'Ya sou', 'γιατί': 'yati', 'και': 'ke',
    'είναι': 'ine', 'μου': 'mou', 'αυτό': 'afto', 'αύριο': 'avrio', 'εύκολα': 'efkola', 'ευχαριστώ': 'efharisto',
    'άγγελος': 'angelos', 'αγκαλιά': 'angalia', 'πάντα': 'panda', 'ντύσου': 'disou', 'μπορώ': 'boro', 'λάμπει': 'lambi',
    'θάλασσα': 'thalassa', 'ψυχή': 'psihi', 'ξέρω': 'xero', 'έχω': 'eho', 'γη': 'yi', 'γέλιο': 'yelio', 'εγώ': 'ego',
    'μαγεία': 'mayia', 'αγία': 'ayia', 'μάγια': 'maya', 'τσάι': 'tsai', 'ρολόι': 'roloi', 'γαϊτάνι': 'gaitani', 'φεύγω': 'fevgo',
    'εύφορα': 'efora', 'ΣΕ ΘΕΛΩ': 'SE THELO', 'νύχτα': 'nihta', 'όλοι': 'oli', 'Έλα πίσω': 'Ela piso', 'σ’ αγαπώ': 's’ agapo',
}


class RomanizeTests(unittest.TestCase):
    def test_korean_follows_the_sound(self):
        for text, expected in KOREAN.items():
            with self.subTest(text=text):
                self.assertEqual(romanize(text), expected)

    def test_greek_follows_the_sound(self):
        for text, expected in GREEK.items():
            with self.subTest(text=text):
                self.assertEqual(romanize(text), expected)

    def test_other_text_stays_and_words_stay_apart(self):
        self.assertEqual(romanize('사랑해 baby, 가지 마!'), 'saranghae baby, gaji ma!')
        self.assertEqual(romanize('Μείνε 사랑해 forever'), 'Mine saranghae forever')
        for text in ('Baby tonight', '', '123 …', 'café'):
            self.assertEqual(romanize(text), '')
        for text in ('너를  사랑해 - 이 밤에', 'Σ’ αγαπώ, (έλα) πίσω'):
            self.assertEqual(len(romanize(text).split()), len(text.split()))

    def test_every_korean_syllable_pair_ending_works(self):
        for coda in range(28):
            for onset in range(19):
                for vowel in (0, 6, 20):
                    word = chr(0xAC00 + coda) + chr(0xAC00 + onset * 588 + vowel * 28)
                    self.assertRegex(romanize(word), '^[a-z]+$')

    def test_a_correction_holds_until_the_line_changes(self):
        cue = dict(text='사랑해', romanized=dict(text='sarang-hae', source='사랑해'))
        self.assertEqual(line_for(cue), 'sarang-hae')
        self.assertEqual(line_for({**cue, 'text': '사랑해요'}), 'saranghaeyo')
        self.assertEqual(line_for({**cue, 'text': 'love'}), '')


class RomanizedCaptionTests(unittest.TestCase):
    CUE = dict(start=0, end=2, text='사랑해 baby', words=[dict(text='사랑해', start=0, end=1), dict(text='baby', start=1, end=2)],
               translations={'en': make_translation('I love you baby', '사랑해 baby')})

    def rows(self, cue=None, **style):
        return layout_rows(cue or self.CUE, {**DEFAULT_STYLE, 'romanize': True, **style}, 1080, 1920)

    def test_line_sits_between_the_original_and_the_translation(self):
        self.assertEqual([(r['track'], r['text']) for r in self.rows(track_mode='both')],
                         [('original', '사랑해 baby'), ('romanized', 'saranghae baby'), ('translation', 'I love you baby')])
        self.assertEqual([r['track'] for r in self.rows()], ['original', 'romanized'])
        self.assertEqual([r['track'] for r in self.rows(track_mode='translation')], ['translation'])
        self.assertEqual([r['track'] for r in self.rows(romanize=False)], ['original'])
        self.assertEqual([r['track'] for r in self.rows(dict(start=0, end=1, text='Baby tonight', words=[]))], ['original'])

    def test_captions_at_the_top_stay_inside_the_picture(self):
        for style in (dict(track_mode='both'), dict(track_mode='both', romanize=False), dict(track_mode='both', size=12)):
            rows = self.rows(position=10, **style)
            self.assertGreaterEqual(rows[0]['y'] - rows[0]['height'], 0)
            self.assertLess(rows[-1]['y'], 1920)
        self.assertEqual(self.rows(position=85)[-1]['y'], 1920 * .85)

    def test_words_light_up_with_the_original(self):
        romanized = self.rows()[1]
        self.assertEqual([(w['text'], w['start']) for w in romanized['words']], [('saranghae', 0), ('baby', 1)])
        corrected = {**self.CUE, 'romanized': dict(text='sa rang hae baby', source='사랑해 baby')}
        self.assertEqual((self.rows(corrected)[1]['text'], self.rows(corrected)[1]['words']), ('sa rang hae baby', []))

    def test_export_has_the_line_and_saving_keeps_only_a_current_correction(self):
        script = ass_text(dict(cues=[self.CUE], style={**DEFAULT_STYLE, 'romanize': True}, width=1080, height=1920))
        self.assertIn('saranghae', script)
        self.assertNotIn('saranghae', ass_text(dict(cues=[self.CUE], style=DEFAULT_STYLE, width=1080, height=1920)))
        cue = {**self.CUE, 'romanized': dict(text=' sarang  hae baby', source='사랑해 baby')}
        self.assertEqual(validate_edit(dict(cues=[cue]), 3)['cues'][0]['romanized']['text'], 'sarang hae baby')
        self.assertNotIn('romanized', validate_edit(dict(cues=[{**cue, 'text': '사랑 baby', 'words': []}]), 3)['cues'][0])


if __name__ == '__main__':
    unittest.main()
