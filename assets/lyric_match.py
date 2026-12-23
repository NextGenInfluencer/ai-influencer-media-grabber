"""Give supplied lyrics the times of the words speech recognition heard.

The two texts are compared letter by letter, so misheard words, different spacing (common in Korean) and
different line breaks still line up. Words that were not heard are placed beside the ones that were.
"""
import math
import statistics
import unicodedata

import numpy as np

MATCH, MISMATCH, SKIP = 1.0, -.7, -.3
MAX_CELLS = 60_000_000
LONG_WORD = 4.0
LINE_BREATH = .25
MIN_WORD = .06


def letters(text):
    """Lowercase letters and digits without accents; Korean syllables are split into their parts."""
    return [c for c in unicodedata.normalize('NFD', str(text).lower()) if unicodedata.category(c)[0] in 'LN']


def _align(first, second):
    """Pairs of positions with the same letter in the best ordered alignment of two letter lists."""
    codes = {c: n for n, c in enumerate(dict.fromkeys(first + second))}
    a = np.array([codes[c] for c in first])
    b = np.array([codes[c] for c in second])
    steps = np.arange(len(b) + 1) * -SKIP
    previous = -steps
    moves = np.zeros((len(a) + 1, len(b) + 1), np.int8)
    moves[0] = 2
    for i, code in enumerate(a, 1):
        pair = np.full(len(b) + 1, -np.inf)
        pair[1:] = previous[:-1] + np.where(b == code, MATCH, MISMATCH)
        up = previous + SKIP
        best = np.maximum(pair, up)
        # Skipping letters of the second text costs the same per letter, so a running maximum covers it.
        current = np.maximum.accumulate(best + steps) - steps
        moves[i] = np.where(current > best + 1e-9, 2, np.where(pair >= up, 0, 1))
        previous = current
    pairs = []
    i, j = len(a), len(b)
    while i and j:
        move = moves[i, j]
        if move == 0:
            i, j = i - 1, j - 1
            if a[i] == b[j]:
                pairs.append((i, j))
        elif move == 1:
            i -= 1
        else:
            j -= 1
    return pairs[::-1]


class _Word:
    __slots__ = ('text', 'line', 'size', 'hits', 'start', 'end', 'heard', 'placed')

    def __init__(self, text, line):
        self.text, self.line, self.size = text, line, max(1, len(letters(text)))
        self.hits, self.start, self.end, self.heard = [], None, None, False
        self.placed = False  # not recognised, but something was heard in its place


def _find_heard(words, heard):
    """Set the times of supplied words that were heard; return the heard words nobody used."""
    supplied = [(n, c) for n, word in enumerate(words) for c in letters(word.text)]
    spoken = [(n, k, c) for n, item in enumerate(heard) for k, c in enumerate(letters(item['text']))]
    if not supplied or not spoken or len(supplied) * len(spoken) > MAX_CELLS:
        return None
    sizes = [max(1, len(letters(item['text']))) for item in heard]
    for i, j in _align([c for _, c in supplied], [c for *_, c in spoken]):
        words[supplied[i][0]].hits.append(spoken[j][:2])
    for word in words:
        if len(word.hits) < word.size * .5:
            word.hits = []
    strays = _drop_strays(words, heard)
    users = {}
    for word in words:
        for n in dict.fromkeys(n for n, _ in word.hits):
            users.setdefault(n, []).append(word)

    def moment(n, k):
        item = heard[n]
        return item['start'] + (item['end'] - item['start']) * k / sizes[n]
    for word in words:
        if word.hits:
            (n, k), (m, q) = word.hits[0], word.hits[-1]
            # Alone on a heard word means all of its time; otherwise only the matching letters' share.
            word.start = heard[n]['start'] if users[n][0] is word else moment(n, k)
            word.end = heard[m]['end'] if users[m][-1] is word else moment(m, q + 1)
            word.heard = True
    return [item for n, item in enumerate(heard) if n not in users and n not in strays]


def _drop_strays(words, heard):
    """Forget words that matched far away from the rest of their line; return the heard words they used."""
    lines, strays = {}, set()
    for word in words:
        if word.hits:
            lines.setdefault(word.line, []).append(word)
    for members in lines.values():
        groups = [[members[0]]]
        for left, right in zip(members, members[1:]):
            if heard[right.hits[0][0]]['start'] - heard[left.hits[-1][0]]['end'] > 3:
                groups.append([])
            groups[-1].append(right)
        if len(groups) < 2:
            continue
        weight = [sum(len(w.hits) for w in group) for group in groups]
        main = groups[weight.index(max(weight))]
        for group, hits in zip(groups, weight):
            pause = (heard[main[0].hits[0][0]]['start'] - heard[group[-1].hits[-1][0]]['end'] if group[0].hits[0] < main[0].hits[0]
                     else heard[group[0].hits[0][0]]['start'] - heard[main[-1].hits[-1][0]]['end']) if group is not main else 0
            if group is not main and (pause > 6 or hits <= 4 or hits < sum(w.size for w in group) * .75):
                for word in group:
                    strays.update(n for n, _ in word.hits)
                    word.hits = []
    return strays


def _spread(words, spans):
    """Lay words over the given time spans in proportion to their length."""
    total, size = sum(e - s for s, e in spans), sum(w.size for w in words)

    def moment(position, ending):
        for start, end in spans:
            if position < end - start - 1e-9 or (ending and position <= end - start + 1e-9):
                return start + position
            position -= end - start
        return spans[-1][1]
    done = 0
    for word in words:
        word.start = moment(total * done / size, False)
        done += word.size
        word.end = max(word.start, moment(total * done / size, True))


def _near(spans, moment):
    """The spans that follow ``moment`` without a pause of more than three seconds."""
    close = []
    for start, end in spans:
        if start - moment > 3:
            break
        close.append((start, end))
        moment = end
    return close


def _place_unheard(words, unused, pace, duration):
    """Place each run of unheard words between its neighbours; return the lines whose place is a guess."""
    guessed = set()
    k = 0
    while k < len(words):
        if words[k].heard:
            k += 1
            continue
        first = k
        while k < len(words) and not words[k].heard:
            k += 1
        run = words[first:k]
        before, after = words[first-1] if first else None, words[k] if k < len(words) else None
        left, right = before.end if before else 0.0, after.start if after else duration
        # Something was heard here, but as other words: most likely this very text, misheard.
        spans = [(max(left, u['start']), min(right, u['end'])) for u in unused if u['end'] > left and u['start'] < right]
        spans = [s for s in spans if s[1] - s[0] > .01]
        # The rest of a line that was partly heard has to be close to that part.
        if before and run[-1].line == before.line:
            spans = _near(spans, left)
        elif after and run[0].line == after.line:
            spans = [(-s, -e) for e, s in _near([(-e, -s) for s, e in reversed(spans)], -right)][::-1]
        need = sum(w.size for w in run) * pace
        voiced = sum(e - s for s, e in spans)
        if spans and need * .4 <= voiced <= need * 2.5:
            _spread(run, spans)
            for word in run:
                word.placed = True
            whole = {w.line for w in run} - {w.line for w in (before, after) if w}
            if len(whole) > 1:
                guessed |= whole
            continue
        head = [w for w in run if before and w.line == before.line]
        tail = [w for w in run if after and w.line == after.line and w not in head]
        middle = run[len(head):len(run) - len(tail)]
        guessed |= {w.line for w in middle}
        room = right - left
        if room < MIN_WORD * len(run):  # no pause to put them in: share the time of the words around them
            shared = [w for w in (before, *run, after) if w]
            _spread(shared, [(before.start if before else left, after.end if after else right)])
            continue
        gaps = len({w.line for w in middle}) * LINE_BREATH
        scale = min(1.0, room / (need + gaps))

        def lay(items, moment, line=None):
            for word in items:
                if line is not None and word.line != line:
                    moment += LINE_BREATH * scale
                line = word.line
                word.start, word.end = moment, moment + word.size * pace * scale
                moment = word.end
            return moment
        tail_start = right - sum(w.size for w in tail) * pace * scale
        lay(tail, tail_start)
        moment = lay(head, left)
        if middle:
            if before:
                lay(middle, moment, before.line)
            else:  # the song starts with them, so they belong just before the first heard line
                lay(middle, tail_start - (sum(w.size for w in middle) * pace + gaps) * scale)
    return guessed


def match(cues, lyrics, duration):
    """Timed lines for ``lyrics``: ``[{start, end, text, words, reason}]``, or None when too little matches.

    ``reason`` is '' for a trusted line, otherwise why its timing should be checked.
    """
    heard = [dict(text=w['text'], start=float(w['start']), end=float(w['end'])) for c in cues for w in c.get('words') or []]
    if not heard or sum(bool(c.get('words')) for c in cues) < len(cues) * .8:
        return None
    words = [_Word(text, n) for n, line in enumerate(lyrics) for text in line.split()]
    if not words or len({w.line for w in words}) != len(lyrics):
        return None
    unused = _find_heard(words, heard)
    if unused is None or sum(w.size for w in words if w.heard) < sum(w.size for w in words) * .25:
        return None
    lines = [[] for _ in lyrics]
    for word in words:
        lines[word.line].append(word)
    # Recognition can stretch the last word of a line over the pause after it. That is cut before the
    # pace is measured, or it would make the whole song look slower.
    stretched = set()
    for own in lines:
        last = own[-1]
        if last.heard and last.end - last.start > LONG_WORD:
            stretched.add(last.line)
            last.end = last.start + LONG_WORD
    paces = [(own[-1].end - own[0].start) / sum(w.size for w in own) for own in lines if all(w.heard for w in own)]
    pace = min(.4, max(.03, statistics.median(paces))) if paces else .1
    guessed = _place_unheard(words, unused, pace, duration)

    # Times are rounded to milliseconds, run forwards and never overlap.
    moment = 0.0
    for word in words:
        word.start = round(max(moment, word.start), 3)
        word.end = moment = round(max(word.start + .01, word.end), 3)
    if moment > duration:
        limit = math.floor(duration * 1000) / 1000
        for word in reversed(words):
            word.end = round(min(limit, word.end), 3)
            word.start = limit = round(min(word.start, word.end - .01), 3)
        if words[0].start < 0:
            return None

    result = []
    for number, own in enumerate(lines):
        size, start, end = sum(w.size for w in own), own[0].start, own[-1].end
        lead = next((w.start for w in own if w.heard), start) - start
        reason = ''
        if number in guessed:
            reason = 'The app did not hear this line, so its place is a guess. Listen and check the timing.'
        elif number in stretched or any(w.end - w.start > LONG_WORD for w in own) or any(b.start - a.end > LONG_WORD for a, b in zip(own, own[1:])):
            reason = 'There is a very long word or pause in this line. Listen and check the timing.'
        elif lead > 1.5:
            reason = 'The app did not hear how this line starts. Listen and check the timing.'
        elif sum(w.size for w in own if w.heard) < size * .4 and not any(w.placed for w in own):
            reason = 'The app heard only a small part of this line. Listen and check the timing.'
        elif end - start < size * pace * .45:
            reason = 'This line is very short for its words. Listen and check the timing.'
        result.append(dict(start=start, end=end, text=lyrics[number], reason=reason,
                           words=[dict(text=w.text, start=w.start, end=w.end) for w in own]))
    return result
