"""An excerpt of KanjiVG's strokes, for T6.1's tests (tests/test_layout.py) and the format fixture.

KanjiVG release r20260714 (the file sources.lock.json pins), cut to five kanji the fixture's
subjects hold, with each stroke's number, form (`kvg:type`) and drawing (`d`) as KanjiVG gives
them, and the element tree left out (tests/fixture_kanjivg.py has it).

KanjiVG is copyright (C) 2009-2013 Ulrich Apel, under the Creative Commons Attribution-Share
Alike 3.0 licence (http://kanjivg.tagaini.net).
"""

from terrain import layout

KANJI = "二三上人大"

XML = """<kanjivg xmlns:kvg="http://kanjivg.tagaini.net">
<kanji id="kvg:kanji_04e8c">
<g id="kvg:04e8c" kvg:element="二">
<path id="kvg:04e8c-s1" kvg:type="㇐" d="M25.25,32.4c1.77,0.37,4.78,0.56,6.55,0.37c10.82-1.15,28.82-3.4,41.24-3.76c2.95-0.09,4.73,0.18,6.21,0.36"/>
<path id="kvg:04e8c-s2" kvg:type="㇐" d="M12,80.75c2.37,0.5,6.73,0.67,9.09,0.5c23.79-1.75,45.04-4.12,67.49-4.74c3.95-0.11,6.32,0.24,8.3,0.49"/>
</g>
</kanji>
<kanji id="kvg:kanji_04e09">
<g id="kvg:04e09" kvg:element="三">
<path id="kvg:04e09-s1" kvg:type="㇐" d="M27.5,23.65c3.09,0.73,6.29,0.36,9.4,0.06c10.2-1,27-2.94,38.97-3.57c3.06-0.16,6.09-0.2,9.14,0.23"/>
<path id="kvg:04e09-s2" kvg:type="㇐" d="M28.75,55.14c3.13,0.76,6.46,0.43,9.64,0.2c10.03-0.72,23.97-2.63,34.73-3.12c2.7-0.12,5.45-0.16,8.13,0.3"/>
<path id="kvg:04e09-s3" kvg:type="㇐" d="M13,87.83c3.94,1.01,7.72,0.96,11.75,0.72c18.41-1.07,41.27-3.39,61.12-4.07c3.63-0.13,7.2-0.1,10.75,0.78"/>
</g>
</kanji>
<kanji id="kvg:kanji_04e0a">
<g id="kvg:04e0a" kvg:element="上">
<path id="kvg:04e0a-s1" kvg:type="㇑a" d="M52.31,15.88c1.15,1.15,2.01,3.12,2.01,5.12c0,0.82-0.22,63.62-0.25,64.63"/>
<path id="kvg:04e0a-s2" kvg:type="㇐b/㇔" d="M58,44.75c7-0.62,14.25-2.5,17.75-3c1.38-0.2,3.5-0.38,4.75,0"/>
<path id="kvg:04e0a-s3" kvg:type="㇐" d="M13.38,88.28c3.6,1.15,7.45,0.62,11.13,0.34c16.23-1.23,41.16-2.66,60.24-2.92c3.65-0.05,7.47-0.32,11,0.82"/>
</g>
</kanji>
<kanji id="kvg:kanji_04eba">
<g id="kvg:04eba" kvg:element="人">
<path id="kvg:04eba-s1" kvg:type="㇒" d="M54.5,20c0.37,2.12,0.23,4.03-0.22,6.27C51.68,39.48,38.25,72.25,16.5,87.25"/>
<path id="kvg:04eba-s2" kvg:type="㇏" d="M46,54.25c6.12,6,25.51,22.24,35.52,29.72c3.66,2.73,6.94,4.64,11.48,5.53"/>
</g>
</kanji>
<kanji id="kvg:kanji_05927">
<g id="kvg:05927" kvg:element="大">
<path id="kvg:05927-s1" kvg:type="㇐" d="M19.38,48.25c1.49,0.51,5.03,0.89,7.6,0.49C41.12,46.5,63,43,77.19,42.44c2.7-0.11,4.87-0.06,7.31,0.33"/>
<path id="kvg:05927-s2" kvg:type="㇒" d="M49.5,18c0.88,2.12,1.03,4.16,0.99,6.32C50,57,37.75,81.12,18,91.75"/>
<path id="kvg:05927-s3" kvg:type="㇏" d="M49.5,46c9,10.5,28.5,36.25,37.49,43.28c3.06,2.39,5.62,3.75,7.01,3.97"/>
</g>
</kanji>
</kanjivg>"""


def strokes():
    return layout.parse_strokes(XML.encode())
