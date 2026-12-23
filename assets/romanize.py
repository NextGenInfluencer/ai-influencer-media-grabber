"""Romanized sing-along spelling for Korean and Greek, by fixed rules and without an AI model.

Korean follows the Revised Romanization letters, applied to how a word sounds: endings move to the next
syllable, meeting consonants change each other, and so on. Greek is written the way it is pronounced.
Everything else in the text, such as English words and punctuation, stays as it is.
"""
import re
import unicodedata

HANGUL = re.compile('[\uac00-\ud7a3\u3131-\u3163]+')
GREEK = re.compile('[\u0370-\u03ff\u1f00-\u1fff]+(?:[\u2019\'][\u0370-\u03ff\u1f00-\u1fff]+)*')

# ---------------------------------------------------------------- Korean

_ONSETS = 'ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ'
_VOWELS = 'ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ'
_CODAS = ' ㄱㄲㄳㄴㄵㄶㄷㄹㄺㄻㄼㄽㄾㄿㅀㅁㅂㅄㅅㅆㅇㅈㅊㅋㅌㅍㅎ'
_ONSET_SOUND = dict(zip(_ONSETS, 'g kk n d tt r m b pp s ss - j jj ch k t p h'.split(), strict=True), **{'ㅇ': ''})
_VOWEL_SOUND = dict(zip(_VOWELS, 'a ae ya yae eo e yeo ye o wa wae oe yo u wo we wi yu eu ui i'.split(), strict=True))
# Two consonants under one syllable: the first stays, the second moves to a following vowel.
_DOUBLE = {'ㄳ': 'ㄱㅅ', 'ㄵ': 'ㄴㅈ', 'ㄶ': 'ㄴㅎ', 'ㄺ': 'ㄹㄱ', 'ㄻ': 'ㄹㅁ', 'ㄼ': 'ㄹㅂ', 'ㄽ': 'ㄹㅅ', 'ㄾ': 'ㄹㅌ',
           'ㄿ': 'ㄹㅍ', 'ㅀ': 'ㄹㅎ', 'ㅄ': 'ㅂㅅ'}
# The one sound that is left when no vowel follows.
_CLOSED = {**dict.fromkeys('ㄱㄲㅋㄳㄺ', 'ㄱ'), **dict.fromkeys('ㄴㄵㄶ', 'ㄴ'), **dict.fromkeys('ㄷㅅㅆㅈㅊㅌㅎ', 'ㄷ'),
           **dict.fromkeys('ㄹㄼㄽㄾㅀ', 'ㄹ'), **dict.fromkeys('ㅁㄻ', 'ㅁ'), **dict.fromkeys('ㅂㅍㅄㄿ', 'ㅂ'), 'ㅇ': 'ㅇ'}
_CODA_SOUND = {'ㄱ': 'k', 'ㄴ': 'n', 'ㄷ': 't', 'ㄹ': 'l', 'ㅁ': 'm', 'ㅂ': 'p', 'ㅇ': 'ng', ' ': ''}
_NASAL = {'ㄱ': 'ㅇ', 'ㄷ': 'ㄴ', 'ㅂ': 'ㅁ'}
_ASPIRATED = {'ㄱ': 'ㅋ', 'ㄷ': 'ㅌ', 'ㅂ': 'ㅍ', 'ㅈ': 'ㅊ'}
# Joined words with an extra n sound, which the spelling does not show.
_RESPELLED = {'꽃잎': '꼰닢', '나뭇잎': '나문닢', '깻잎': '깬닢', '밤일': '밤닐', '서울역': '서울력', '한여름': '한녀름',
              '무슨일': '무슨닐', '못잊': '몬닏', '첫여름': '천녀름', '별일': '별릴', '할일': '할릴', '첫인상': '처딘상'}

# 못 is sung together with a next word that starts with one of these vowels.
_MOT_JOINS = re.compile(' +[아-앟어-엏오-옿와-왛우-웋워-웧위-윟]')


def _syllables(text):
    result = []
    for char in text:
        code = ord(char) - 0xAC00
        result.append([_ONSETS[code // 588], _VOWELS[code % 588 // 28], _CODAS[code % 28]])
    return result


def _join(left, right):
    """Change the end of one syllable and the start of the next the way they sound together."""
    coda, onset, vowel = left[2], right[0], right[1]
    if coda == ' ':
        return
    first, second = _DOUBLE.get(coda, ' ' + coda)
    if second == 'ㅎ':  # 좋다, 많고, 좋아, 싫어, 좋네
        if onset in 'ㄱㄷㅈ':
            left[2], right[0] = first, _ASPIRATED[onset]
        elif onset == 'ㅅ':
            left[2], right[0] = first, 'ㅆ'
        elif onset == 'ㅇ':
            left[2] = first
            if first != ' ':
                _join(left, right)
        elif onset == 'ㄴ' and first == ' ':
            left[2] = 'ㄴ'
        else:
            left[2] = first if first != ' ' else 'ㄷ'
            _join(left, right)
        return
    if onset == 'ㅎ':  # 축하, 못해, 닫혀, 앉혀
        closed = second if second == 'ㅈ' else _CLOSED[second]
        if closed in _ASPIRATED:
            palatal = second in 'ㄷㅌ' and vowel in 'ㅣㅕ'
            left[2], right[0] = first, 'ㅊ' if palatal else _ASPIRATED[closed]
            return
    if onset == 'ㅇ':  # the ending moves over: 있어, 없어, 같이
        if coda == 'ㅇ':
            return
        if second in 'ㄷㅌ' and vowel in 'ㅣㅕ':
            second = {'ㄷ': 'ㅈ', 'ㅌ': 'ㅊ'}[second]
        left[2], right[0] = first, second
        return
    if coda == 'ㄺ' and onset == 'ㄱ':  # 읽고
        left[2] = 'ㄹ'
        return
    closed = _CLOSED[coda]
    if onset in 'ㄴㅁ' and closed in _NASAL:  # 있는, 십만
        closed = _NASAL[closed]
    elif onset == 'ㄹ' and closed in 'ㄱㄷㅂㅁㅇ':  # 독립, 종로
        closed, right[0] = _NASAL.get(closed, closed), 'ㄴ'
    if (closed, right[0]) in (('ㄴ', 'ㄹ'), ('ㄹ', 'ㄴ')):  # 신라, 설날
        closed, right[0] = 'ㄹ', 'ㄹ'
    left[2] = closed


def _korean_word(text):
    for spelled, sounded in _RESPELLED.items():
        text = text.replace(spelled, sounded)
    syllables = _syllables(text)
    written = [onset for onset, *_ in syllables]
    # 밟 is the one ㄼ that keeps its ㅂ before a consonant.
    for index, (left, right) in enumerate(zip(text, syllables[1:])):
        if left == '밟' and right[0] != 'ㅇ':
            syllables[index][2] = 'ㅂ'
    for left, right in zip(syllables, syllables[1:]):
        _join(left, right)
    sound = ''
    for index, (onset, vowel, coda) in enumerate(syllables):
        after_l = onset == 'ㄹ' and index and syllables[index-1][2] == 'ㄹ'
        voiced = _VOWEL_SOUND[vowel]
        if onset in 'ㅈㅉㅊ' and voiced[0] == 'y':  # 가져 sounds like 가저
            voiced = voiced[1:]
        elif vowel == 'ㅢ' and written[index] != 'ㅇ':  # 희망, but 밤의 keeps its ui
            voiced = 'i'
        sound += ('l' if after_l else _ONSET_SOUND[onset]) + voiced + _CODA_SOUND[_CLOSED.get(coda, ' ')]
    return sound


def _korean(match):
    if match.group(0) == '못' and _MOT_JOINS.match(match.string, match.end()):  # 못 와 sounds like 모돠
        return 'mod'
    result = ''
    for part in re.findall('[\uac00-\ud7a3]+|[\u3131-\u3163]+', match.group(0)):
        if part[0] >= '\uac00':
            result += _korean_word(part)
        else:  # single letters, as in ㅋㅋ or ㅠㅠ
            result += ''.join(_VOWEL_SOUND.get(c) or _ONSET_SOUND.get(c) or c for c in part)
    return result


# ---------------------------------------------------------------- Greek

_GREEK_LETTERS = dict(zip('αβγδεζηθικλμνξοπρσςτυφχψω',
                          'a v g d e z i th i k l m n x o p r s s t i f h ps o'.split(), strict=True))
_VOWEL_PAIRS = {'αι': 'e', 'ει': 'i', 'οι': 'i', 'υι': 'i', 'ου': 'ou'}
_CONSONANT_PAIRS = {'γγ': ('g', 'ng'), 'γκ': ('g', 'ng'), 'γχ': ('gh', 'nh'), 'γξ': ('x', 'nx'), 'μπ': ('b', 'mb'), 'ντ': ('d', 'nd'),
                    'τζ': ('tz', 'tz')}
_VOICELESS = 'θκξπσςτφχψ'


def _greek_letters(word):
    """``(letter, stressed, separate)`` per letter; ``separate`` marks a vowel that joins no pair (ϊ, ϋ)."""
    letters = []
    for char in unicodedata.normalize('NFD', word.lower()):
        if unicodedata.category(char) != 'Mn':
            letters.append([char, False, False])
        elif letters:
            letters[-1][1] |= char in '\u0301\u0300\u0342'
            letters[-1][2] |= char == '\u0308'
    return letters


def _greek_word(word):
    letters = _greek_letters(word)
    plain = ''.join(c for c, *_ in letters)
    sound, i = '', 0
    while i < len(letters):
        char, stressed, _ = letters[i]
        pair = plain[i:i+2]
        joined = len(pair) == 2 and not stressed and not letters[i+1][2]
        following = plain[i+2:i+3]
        if joined and pair in _VOWEL_PAIRS:
            sound += _VOWEL_PAIRS[pair]
            i += 2
        elif joined and pair in ('αυ', 'ευ', 'ηυ'):  # αυτό, εύκολα
            sound += _GREEK_LETTERS[char]
            if following not in ('β', 'φ'):  # ευφορία has one f
                sound += 'f' if not following or following in _VOICELESS else 'v'
            i += 2
        elif pair in _CONSONANT_PAIRS:
            sound += _CONSONANT_PAIRS[pair][bool(i)]
            i += 2
        elif char == 'γ':
            # γ before an e or i sound is y; an unstressed i after it melts into the next vowel: για, γεια.
            size = 0
            if pair[1:] in ('ι', 'υ', 'η') and pair[1:]:
                size = 1
            if plain[i+1:i+3] in ('ει', 'οι', 'υι') and not letters[i+1][1] and not letters[i+2][2]:
                size = 2
            melts = size and not any(l[1] for l in letters[i+1:i+1+size]) and plain[i+1+size:i+2+size] in tuple('αεοω')
            if melts:
                sound += 'y'
                i += 1 + size
            else:
                e_sound = plain[i+1:i+3] == 'αι' and not letters[i+1][1] and not letters[i+2][2]
                sound += 'y' if size or pair[1:] == 'ε' or e_sound else 'g'
                i += 1
        else:
            sound += _GREEK_LETTERS.get(char, char)
            i += 1
    return sound


def _greek(match):
    word = match.group(0)
    sound = _greek_word(word)
    letters = [c for c in word if c.isalpha()]
    if len(letters) > 1 and all(c.isupper() for c in letters):
        return sound.upper()
    return sound[:1].upper() + sound[1:] if word[0].isupper() else sound


# ---------------------------------------------------------------- public

def romanize(text):
    """``text`` with its Korean and Greek words romanized, or '' when it has none."""
    text = unicodedata.normalize('NFC', str(text))
    result = GREEK.sub(_greek, HANGUL.sub(_korean, text))
    return result if result != text else ''


def line_for(cue):
    """The romanized line of a caption: the person's own correction while the line is unchanged, else the rules."""
    automatic = romanize(cue['text'])
    own = cue.get('romanized')
    if automatic and isinstance(own, dict) and own.get('source') == cue['text'] and own.get('text'):
        return own['text']
    return automatic
