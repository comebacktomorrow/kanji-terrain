"""Excerpts of the T3 datasets for the fixture's subjects (tests/fixture_subjects.py), so that
tests need no download. Taken on 2026-09-24 from the files sources.lock.json pins, and cut to
what the build reads; tests/fixture_sources.py builds the inputs from them.

- WORDNET_LMF: Japanese WordNet (wnja) 2.0, the entries the fixture's words match and the
  synsets they share or oppose, re-serialised with only the fields the build reads (spellings,
  readings, synsets, ILI ids, antonym links): no definitions or examples. Japanese WordNet is
  copyright NICT (2009-2011) and Francis Bond and Takayuki Kuribayashi (2012-2024), under the
  Japanese WordNet licence: THE SOFTWARE AND DATABASE ARE PROVIDED "AS IS", WITHOUT WARRANTY
  (bond-lab.github.io/wnja/license.txt has the whole notice).
- KANJIDIC2: KANJIDIC2 (copyright the Electronic Dictionary Research and Development Group,
  CC BY-SA 4.0) as jmdict-simplified 3.6.2+20260921173324, cut to each kanji's grade, stroke
  count, frequency, JLPT level and classical radical, and for 上, 下, 外, 交, 早 and 速 their
  English meanings (T4a).
- KANJIUM_*: Kanjium (Uros O., CC BY-SA 4.0), commit 8a0cdaa: the lines for the fixture's kanji.
  KANJIUM_KANJIDICT is cut to its first four columns (kanji, radical, radical variant,
  phonetic): no meanings.
- YENCKEN_*: Lars Yencken's kanji confusion dataset (CC BY 3.0; Yencken 2010, PhD thesis,
  University of Melbourne): the lines for the fixture's kanji. The flashcard pairs are White
  Rabbit Press's.
- KANJIDIST: kanjidist (Lennart Finke and Dominic Schuhmacher; code MIT, the distances computed
  from KanjiVG, CC BY-SA 3.0, Ulrich Apel), commit 3819425: the fixture's kanji's lists.
"""

WORDNET_LMF = """\
<?xml version="1.0" encoding="UTF-8"?>
<LexicalResource>
  <Lexicon id="wnja" label="Japanese Wordnet" language="ja" license="wordnet" version="2.0">
    <LexicalEntry id="wnja-a-1148"><Lemma writtenForm="捷い" partOfSpeech="a"/><Form writtenForm="早い"/><Form writtenForm="疾い"/><Form writtenForm="速い"/><Form writtenForm="はやい" script="hira"/><Sense synset="wnja-00032733-a"/><Sense synset="wnja-00812952-a"/><Sense synset="wnja-00840510-a"/><Sense synset="wnja-00976508-a"/><Sense synset="wnja-00978199-a"/><Sense synset="wnja-00979366-a"/><Sense synset="wnja-00979697-a"/><Sense synset="wnja-00979862-a"/><Sense synset="wnja-00981818-a"/><Sense synset="wnja-01648617-a"/><Sense synset="wnja-02237502-a"/></LexicalEntry>
    <LexicalEntry id="wnja-a-17631"><Lemma writtenForm="意外" partOfSpeech="a"/><Form writtenForm="いがい" script="hira"/><Sense synset="wnja-00930290-a"/><Sense synset="wnja-00930765-a"/><Sense synset="wnja-02359464-a"/></LexicalEntry>
    <LexicalEntry id="wnja-a-4607"><Lemma writtenForm="可愛い" partOfSpeech="a"/><Form writtenForm="かわいい" script="hira"/><Sense synset="wnja-00148642-a"/><Sense synset="wnja-00217728-a"/><Sense synset="wnja-00219809-a"/><Sense synset="wnja-00220082-a"/><Sense synset="wnja-01459755-a"/><Sense synset="wnja-01462324-a"/><Sense synset="wnja-01586342-a"/><Sense synset="wnja-01807799-a"/><Sense synset="wnja-01808671-a"/></LexicalEntry>
    <LexicalEntry id="wnja-n-12241"><Lemma writtenForm="発表" partOfSpeech="n"/><Form writtenForm="はっぴょう" script="hira"/><Sense synset="wnja-00520257-n"/><Sense synset="wnja-01101958-n"/><Sense synset="wnja-01103614-n"/><Sense synset="wnja-06726158-n"/><Sense synset="wnja-06891022-n"/><Sense synset="wnja-07167415-n"/></LexicalEntry>
    <LexicalEntry id="wnja-n-12889"><Lemma writtenForm="除外" partOfSpeech="n"/><Form writtenForm="じょがい" script="hira"/><Sense synset="wnja-05707269-n"/><Sense synset="wnja-07209533-n"/><Sense synset="wnja-13935227-n"/></LexicalEntry>
    <LexicalEntry id="wnja-n-26142"><Lemma writtenForm="疎外" partOfSpeech="n"/><Form writtenForm="そがい" script="hira"/><Sense synset="wnja-07502387-n"/><Sense synset="wnja-14415773-n"/></LexicalEntry>
    <LexicalEntry id="wnja-n-42837"><Lemma writtenForm="愛" partOfSpeech="n"/><Form writtenForm="あい" script="hira"/><Sense synset="wnja-04627000-n"/><Sense synset="wnja-07488340-n"/><Sense synset="wnja-07543288-n"/><Sense synset="wnja-07544647-n"/></LexicalEntry>
    <LexicalEntry id="wnja-n-43133"><Lemma writtenForm="外観" partOfSpeech="n"/><Form writtenForm="がいかん" script="hira"/><Sense synset="wnja-04673965-n"/><Sense synset="wnja-04674861-n"/></LexicalEntry>
    <LexicalEntry id="wnja-n-48773"><Lemma writtenForm="例外" partOfSpeech="n"/><Form writtenForm="れいがい" script="hira"/><Sense synset="wnja-05821246-n"/><Sense synset="wnja-07209533-n"/></LexicalEntry>
    <LexicalEntry id="wnja-n-51248"><Lemma writtenForm="欄外" partOfSpeech="n"/><Form writtenForm="らんがい" script="hira"/><Sense synset="wnja-06389398-n"/></LexicalEntry>
    <LexicalEntry id="wnja-n-52474"><Lemma writtenForm="手紙" partOfSpeech="n"/><Form writtenForm="てがみ" script="hira"/><Sense synset="wnja-06624161-n"/></LexicalEntry>
    <LexicalEntry id="wnja-n-54617"><Lemma writtenForm="外交" partOfSpeech="n"/><Form writtenForm="がいこう" script="hira"/><Sense synset="wnja-07148573-n"/></LexicalEntry>
    <LexicalEntry id="wnja-n-58693"><Lemma writtenForm="上" partOfSpeech="n"/><Form writtenForm="うえ" script="hira"/><Form writtenForm="かみ" script="hira"/><Form writtenForm="じょう" script="hira"/><Sense synset="wnja-04515630-n"/><Sense synset="wnja-08050678-n"/><Sense synset="wnja-08663354-n"/><Sense synset="wnja-10048218-n"/><Sense synset="wnja-80001510-n"/><Sense synset="wnja-80001691-n"/><Sense synset="wnja-80001692-n"/></LexicalEntry>
    <LexicalEntry id="wnja-n-59061"><Lemma writtenForm="外国" partOfSpeech="n"/><Form writtenForm="がいこく" script="hira"/><Sense synset="wnja-08168367-n"/></LexicalEntry>
    <LexicalEntry id="wnja-n-59585"><Lemma writtenForm="学校" partOfSpeech="n"/><Form writtenForm="學校"/><Form writtenForm="がっこう" script="hira"/><Sense synset="wnja-08276720-n"/><Sense synset="wnja-15203229-n"/></LexicalEntry>
    <LexicalEntry id="wnja-n-60542"><Lemma writtenForm="外れ" partOfSpeech="n"/><Form writtenForm="はずれ" script="hira"/><Sense synset="wnja-08539276-n"/><Sense synset="wnja-08566028-n"/><Sense synset="wnja-13903738-n"/></LexicalEntry>
    <LexicalEntry id="wnja-n-60544"><Lemma writtenForm="町外れ" partOfSpeech="n"/><Form writtenForm="町はずれ"/><Form writtenForm="街外れ"/><Form writtenForm="まちはずれ" script="hira"/><Sense synset="wnja-08539276-n"/><Sense synset="wnja-08554440-n"/><Sense synset="wnja-08690792-n"/></LexicalEntry>
    <LexicalEntry id="wnja-n-60602"><Lemma writtenForm="郊外" partOfSpeech="n"/><Form writtenForm="こうがい" script="hira"/><Sense synset="wnja-08554440-n"/></LexicalEntry>
    <LexicalEntry id="wnja-n-60846"><Lemma writtenForm="外" partOfSpeech="n"/><Form writtenForm="そと" script="hira"/><Sense synset="wnja-08613472-n"/><Sense synset="wnja-08613593-n"/></LexicalEntry>
    <LexicalEntry id="wnja-n-60848"><Lemma writtenForm="外側" partOfSpeech="n"/><Form writtenForm="そとがわ" script="hira"/><Sense synset="wnja-08613472-n"/><Sense synset="wnja-08613593-n"/><Sense synset="wnja-08660339-n"/></LexicalEntry>
    <LexicalEntry id="wnja-n-60921"><Lemma writtenForm="下" partOfSpeech="n"/><Form writtenForm="元"/><Form writtenForm="許"/><Form writtenForm="げ" script="hira"/><Form writtenForm="した" script="hira"/><Form writtenForm="しも" script="hira"/><Form writtenForm="もと" script="hira"/><Sense synset="wnja-08625297-n"/><Sense synset="wnja-09215315-n"/><Sense synset="wnja-10205231-n"/><Sense synset="wnja-80001660-n"/><Sense synset="wnja-80001661-n"/></LexicalEntry>
    <LexicalEntry id="wnja-n-64650"><Lemma writtenForm="大人" partOfSpeech="n"/><Form writtenForm="おとな" script="hira"/><Form writtenForm="だいにん" script="hira"/><Sense synset="wnja-09605289-n"/></LexicalEntry>
    <LexicalEntry id="wnja-n-64985"><Lemma writtenForm="アメリカ人" partOfSpeech="n"/><Form writtenForm="あめりかじん" script="hira"/><Sense synset="wnja-09738708-n"/></LexicalEntry>
    <LexicalEntry id="wnja-n-66578"><Lemma writtenForm="外交官" partOfSpeech="n"/><Form writtenForm="がいこうかん" script="hira"/><Sense synset="wnja-10013927-n"/><Sense synset="wnja-10014658-n"/></LexicalEntry>
    <LexicalEntry id="wnja-n-67063"><Lemma writtenForm="外人" partOfSpeech="n"/><Form writtenForm="がいじん" script="hira"/><Sense synset="wnja-10103485-n"/><Sense synset="wnja-10661002-n"/></LexicalEntry>
    <LexicalEntry id="wnja-n-67064"><Lemma writtenForm="外国人" partOfSpeech="n"/><Form writtenForm="がいこくじん" script="hira"/><Sense synset="wnja-10103485-n"/><Sense synset="wnja-10661002-n"/></LexicalEntry>
    <LexicalEntry id="wnja-n-67073"><Lemma writtenForm="外務大臣" partOfSpeech="n"/><Form writtenForm="がいむだいじん" script="hira"/><Sense synset="wnja-10103794-n"/></LexicalEntry>
    <LexicalEntry id="wnja-n-72947"><Lemma writtenForm="紫外線" partOfSpeech="n"/><Form writtenForm="しがいせん" script="hira"/><Sense synset="wnja-11521940-n"/></LexicalEntry>
    <LexicalEntry id="wnja-n-76384"><Lemma writtenForm="三つ" partOfSpeech="n"/><Form writtenForm="３つ"/><Form writtenForm="みっつ" script="hira"/><Sense synset="wnja-13744044-n"/></LexicalEntry>
    <LexicalEntry id="wnja-v-10178"><Lemma writtenForm="交じる" partOfSpeech="v"/><Form writtenForm="交る"/><Form writtenForm="混じる"/><Form writtenForm="雑じる"/><Form writtenForm="まじる" script="hira"/><Sense synset="wnja-00394813-v"/><Sense synset="wnja-01462005-v"/><Sense synset="wnja-01462468-v"/><Sense synset="wnja-02434976-v"/><Sense synset="wnja-02598765-v"/></LexicalEntry>
    <LexicalEntry id="wnja-v-10611"><Lemma writtenForm="出る" partOfSpeech="v"/><Form writtenForm="でる" script="hira"/><Sense synset="wnja-00422090-v"/><Sense synset="wnja-00425967-v"/><Sense synset="wnja-00528990-v"/><Sense synset="wnja-02009433-v"/><Sense synset="wnja-02696961-v"/><Sense synset="wnja-02743921-v"/></LexicalEntry>
    <LexicalEntry id="wnja-v-17763"><Lemma writtenForm="上げる" partOfSpeech="v"/><Form writtenForm="あげる" script="hira"/><Sense synset="wnja-00941166-v"/><Sense synset="wnja-00950782-v"/><Sense synset="wnja-02199590-v"/><Sense synset="wnja-80001746-v"/></LexicalEntry>
    <LexicalEntry id="wnja-v-17806"><Lemma writtenForm="挙げる" partOfSpeech="v"/><Form writtenForm="上げる"/><Form writtenForm="あげる" script="hira"/><Sense synset="wnja-00945853-v"/><Sense synset="wnja-00946105-v"/><Sense synset="wnja-00986074-v"/><Sense synset="wnja-01215137-v"/></LexicalEntry>
    <LexicalEntry id="wnja-v-18134"><Lemma writtenForm="放送" partOfSpeech="v"/><Form writtenForm="ほうそう" script="hira"/><Sense synset="wnja-00968211-v"/><Sense synset="wnja-00973056-v"/></LexicalEntry>
    <LexicalEntry id="wnja-v-19881"><Lemma writtenForm="下る" partOfSpeech="v"/><Form writtenForm="降る"/><Form writtenForm="くだる" script="hira"/><Sense synset="wnja-01099866-v"/><Sense synset="wnja-01115585-v"/><Sense synset="wnja-01615457-v"/><Sense synset="wnja-01970826-v"/><Sense synset="wnja-01972298-v"/><Sense synset="wnja-02038145-v"/><Sense synset="wnja-02039876-v"/><Sense synset="wnja-02611976-v"/></LexicalEntry>
    <LexicalEntry id="wnja-v-21539"><Lemma writtenForm="交わる" partOfSpeech="v"/><Form writtenForm="まじわる" script="hira"/><Sense synset="wnja-01228753-v"/><Sense synset="wnja-01291069-v"/><Sense synset="wnja-01426397-v"/><Sense synset="wnja-02023396-v"/></LexicalEntry>
    <LexicalEntry id="wnja-v-22732"><Lemma writtenForm="降りる" partOfSpeech="v"/><Form writtenForm="下りる"/><Form writtenForm="おりる" script="hira"/><Sense synset="wnja-01344537-v"/><Sense synset="wnja-01766952-v"/><Sense synset="wnja-01958452-v"/><Sense synset="wnja-01978576-v"/><Sense synset="wnja-02016062-v"/><Sense synset="wnja-02039679-v"/><Sense synset="wnja-02367032-v"/><Sense synset="wnja-02380009-v"/><Sense synset="wnja-02382367-v"/><Sense synset="wnja-02517827-v"/></LexicalEntry>
    <LexicalEntry id="wnja-v-25724"><Lemma writtenForm="愛する" partOfSpeech="v"/><Form writtenForm="あいする" script="hira"/><Sense synset="wnja-01775535-v"/><Sense synset="wnja-01776952-v"/><Sense synset="wnja-01824736-v"/><Sense synset="wnja-01828736-v"/></LexicalEntry>
    <LexicalEntry id="wnja-v-26300"><Lemma writtenForm="出掛ける" partOfSpeech="v"/><Form writtenForm="出かける"/><Form writtenForm="でかける" script="hira"/><Sense synset="wnja-01842204-v"/><Sense synset="wnja-02016401-v"/></LexicalEntry>
    <LexicalEntry id="wnja-v-2683"><Lemma writtenForm="嘔げる" partOfSpeech="v"/><Form writtenForm="上げる"/><Form writtenForm="あげる" script="hira"/><Sense synset="wnja-00076400-v"/></LexicalEntry>
    <LexicalEntry id="wnja-v-26932"><Lemma writtenForm="越える" partOfSpeech="v"/><Form writtenForm="超える"/><Form writtenForm="こえる" script="hira"/><Sense synset="wnja-01915365-v"/><Sense synset="wnja-02050132-v"/><Sense synset="wnja-02669081-v"/><Sense synset="wnja-02669477-v"/><Sense synset="wnja-02673965-v"/></LexicalEntry>
    <LexicalEntry id="wnja-v-26933"><Lemma writtenForm="越す" partOfSpeech="v"/><Form writtenForm="超す"/><Form writtenForm="こす" script="hira"/><Sense synset="wnja-01915365-v"/><Sense synset="wnja-02050132-v"/><Sense synset="wnja-02072849-v"/><Sense synset="wnja-02669081-v"/><Sense synset="wnja-02669477-v"/></LexicalEntry>
    <LexicalEntry id="wnja-v-4679"><Lemma writtenForm="下がる" partOfSpeech="v"/><Form writtenForm="下る"/><Form writtenForm="さがる" script="hira"/><Sense synset="wnja-00151689-v"/><Sense synset="wnja-00204391-v"/><Sense synset="wnja-00432683-v"/><Sense synset="wnja-01546633-v"/><Sense synset="wnja-01615457-v"/><Sense synset="wnja-01970826-v"/><Sense synset="wnja-01997119-v"/><Sense synset="wnja-01997680-v"/><Sense synset="wnja-02039876-v"/><Sense synset="wnja-02717472-v"/></LexicalEntry>
    <LexicalEntry id="wnja-v-4821"><Lemma writtenForm="上がる" partOfSpeech="v"/><Form writtenForm="上る"/><Form writtenForm="挙がる"/><Form writtenForm="揚がる"/><Form writtenForm="あがる" script="hira"/><Sense synset="wnja-00155143-v"/><Sense synset="wnja-00155547-v"/><Sense synset="wnja-00249017-v"/><Sense synset="wnja-00433232-v"/><Sense synset="wnja-00549982-v"/><Sense synset="wnja-01168468-v"/><Sense synset="wnja-01170052-v"/><Sense synset="wnja-01968569-v"/><Sense synset="wnja-01969216-v"/><Sense synset="wnja-01969779-v"/><Sense synset="wnja-01970348-v"/></LexicalEntry>
    <LexicalEntry id="wnja-v-4881"><Lemma writtenForm="登る" partOfSpeech="v"/><Form writtenForm="上る"/><Form writtenForm="昇る"/><Form writtenForm="のぼる" script="hira"/><Sense synset="wnja-00155406-v"/><Sense synset="wnja-00155547-v"/><Sense synset="wnja-00158222-v"/><Sense synset="wnja-00249017-v"/><Sense synset="wnja-00433232-v"/><Sense synset="wnja-00549982-v"/><Sense synset="wnja-01968569-v"/><Sense synset="wnja-01969216-v"/><Sense synset="wnja-01969779-v"/><Sense synset="wnja-01970348-v"/><Sense synset="wnja-02037472-v"/><Sense synset="wnja-02037989-v"/></LexicalEntry>
    <LexicalEntry id="wnja-v-4974"><Lemma writtenForm="揚げる" partOfSpeech="v"/><Form writtenForm="上げる"/><Form writtenForm="挙げる"/><Form writtenForm="あげる" script="hira"/><Sense synset="wnja-00158503-v"/><Sense synset="wnja-00178652-v"/><Sense synset="wnja-00325777-v"/><Sense synset="wnja-00326310-v"/><Sense synset="wnja-00497061-v"/><Sense synset="wnja-00549982-v"/><Sense synset="wnja-01848058-v"/><Sense synset="wnja-01973759-v"/><Sense synset="wnja-01974062-v"/><Sense synset="wnja-02140965-v"/><Sense synset="wnja-02397637-v"/></LexicalEntry>
    <LexicalEntry id="wnja-v-5372"><Lemma writtenForm="出す" partOfSpeech="v"/><Form writtenForm="だす" script="hira"/><Sense synset="wnja-00173338-v"/><Sense synset="wnja-00615774-v"/><Sense synset="wnja-01031256-v"/><Sense synset="wnja-01062555-v"/><Sense synset="wnja-01064799-v"/><Sense synset="wnja-01180351-v"/><Sense synset="wnja-01181295-v"/><Sense synset="wnja-01182021-v"/><Sense synset="wnja-01436518-v"/><Sense synset="wnja-01955127-v"/><Sense synset="wnja-02141146-v"/><Sense synset="wnja-02157100-v"/><Sense synset="wnja-02298632-v"/><Sense synset="wnja-02767308-v"/></LexicalEntry>
    <LexicalEntry id="wnja-v-5619"><Lemma writtenForm="外す" partOfSpeech="v"/><Form writtenForm="はずす" script="hira"/><Sense synset="wnja-00179060-v"/><Sense synset="wnja-00615774-v"/><Sense synset="wnja-00796588-v"/><Sense synset="wnja-01344293-v"/><Sense synset="wnja-01549187-v"/><Sense synset="wnja-02015598-v"/><Sense synset="wnja-02403920-v"/></LexicalEntry>
    <LexicalEntry id="wnja-v-5754"><Lemma writtenForm="混ぜる" partOfSpeech="v"/><Form writtenForm="交ぜる"/><Form writtenForm="雑ぜる"/><Form writtenForm="まぜる" script="hira"/><Sense synset="wnja-00184117-v"/><Sense synset="wnja-00396035-v"/><Sense synset="wnja-00396703-v"/><Sense synset="wnja-00657016-v"/><Sense synset="wnja-01418179-v"/><Sense synset="wnja-01418667-v"/><Sense synset="wnja-01461328-v"/><Sense synset="wnja-01462005-v"/><Sense synset="wnja-01462468-v"/><Sense synset="wnja-01894320-v"/></LexicalEntry>
    <LexicalEntry id="wnja-v-7748"><Lemma writtenForm="下げる" partOfSpeech="v"/><Form writtenForm="さげる" script="hira"/><Sense synset="wnja-00267855-v"/><Sense synset="wnja-00393534-v"/><Sense synset="wnja-00531489-v"/><Sense synset="wnja-01481819-v"/><Sense synset="wnja-01481957-v"/><Sense synset="wnja-01677716-v"/><Sense synset="wnja-01973125-v"/><Sense synset="wnja-02205719-v"/><Sense synset="wnja-02465939-v"/><Sense synset="wnja-02741003-v"/></LexicalEntry>
    <Synset id="wnja-00155547-v" ili="i22484"/>
    <Synset id="wnja-00249017-v" ili="i22962"/>
    <Synset id="wnja-00433232-v" ili="i23893"/>
    <Synset id="wnja-00549982-v" ili="i24492"/>
    <Synset id="wnja-00615774-v" ili="i24834"/>
    <Synset id="wnja-01462005-v" ili="i29033"/>
    <Synset id="wnja-01462468-v" ili="i29034"/>
    <Synset id="wnja-01615457-v" ili="i29836"/>
    <Synset id="wnja-01915365-v" ili="i31292"/>
    <Synset id="wnja-01968569-v" ili="i31575"><SynsetRelation target="wnja-01970826-v" relType="antonym"/></Synset>
    <Synset id="wnja-01969216-v" ili="i31577"><SynsetRelation target="wnja-01970826-v" relType="antonym"/></Synset>
    <Synset id="wnja-01969779-v" ili="i31579"/>
    <Synset id="wnja-01970348-v" ili="i31583"/>
    <Synset id="wnja-01970826-v" ili="i31585"><SynsetRelation target="wnja-01968569-v" relType="antonym"/><SynsetRelation target="wnja-01969216-v" relType="antonym"/></Synset>
    <Synset id="wnja-01973125-v" ili="i31595"><SynsetRelation target="wnja-01974062-v" relType="antonym"/></Synset>
    <Synset id="wnja-01974062-v" ili="i31600"><SynsetRelation target="wnja-01973125-v" relType="antonym"/></Synset>
    <Synset id="wnja-02039876-v" ili="i31942"/>
    <Synset id="wnja-02050132-v" ili="i31995"/>
    <Synset id="wnja-02669081-v" ili="i35011"/>
    <Synset id="wnja-02669477-v" ili="i35012"/>
    <Synset id="wnja-07209533-n" ili="i74545"/>
    <Synset id="wnja-08539276-n" ili="i81855"/>
    <Synset id="wnja-08554440-n" ili="i81932"/>
    <Synset id="wnja-08613472-n" ili="i82247"/>
    <Synset id="wnja-08613593-n" ili="i82248"/>
    <Synset id="wnja-10103485-n" ili="i90038"/>
    <Synset id="wnja-10661002-n" ili="i93352"/>
  </Lexicon>
</LexicalResource>
"""

KANJIDIC2 = [
    {"literal": "愛", "radicals": [{"type": "classical", "value": 61}], "misc": {"grade": 4, "strokeCounts": [13], "frequency": 640, "jlptLevel": 2}},
    {"literal": "案", "radicals": [{"type": "classical", "value": 75}], "misc": {"grade": 4, "strokeCounts": [10], "frequency": 206, "jlptLevel": 2}},
    {"literal": "以", "radicals": [{"type": "classical", "value": 9}], "misc": {"grade": 4, "strokeCounts": [5], "frequency": 126, "jlptLevel": 3}},
    {"literal": "意", "radicals": [{"type": "classical", "value": 61}], "misc": {"grade": 3, "strokeCounts": [13], "frequency": 99, "jlptLevel": 3}},
    {"literal": "越", "radicals": [{"type": "classical", "value": 156}], "misc": {"grade": 8, "strokeCounts": [12], "frequency": 897, "jlptLevel": 2}},
    {"literal": "下", "radicals": [{"type": "classical", "value": 1}], "misc": {"grade": 1, "strokeCounts": [3], "frequency": 97, "jlptLevel": 4}, "readingMeaning": {"groups": [{"meanings": [{"lang": "en", "value": "below"}, {"lang": "en", "value": "down"}, {"lang": "en", "value": "descend"}, {"lang": "en", "value": "give"}, {"lang": "en", "value": "low"}, {"lang": "en", "value": "inferior"}]}]}},
    {"literal": "可", "radicals": [{"type": "classical", "value": 30}], "misc": {"grade": 5, "strokeCounts": [5], "frequency": 314, "jlptLevel": 2}},
    {"literal": "海", "radicals": [{"type": "classical", "value": 85}], "misc": {"grade": 2, "strokeCounts": [9], "frequency": 200, "jlptLevel": 3}},
    {"literal": "外", "radicals": [{"type": "classical", "value": 36}], "misc": {"grade": 2, "strokeCounts": [5], "frequency": 81, "jlptLevel": 4}, "readingMeaning": {"groups": [{"meanings": [{"lang": "en", "value": "outside"}]}]}},
    {"literal": "学", "radicals": [{"type": "classical", "value": 39}], "misc": {"grade": 1, "strokeCounts": [8], "frequency": 63, "jlptLevel": 4}},
    {"literal": "官", "radicals": [{"type": "classical", "value": 40}], "misc": {"grade": 4, "strokeCounts": [8], "frequency": 230, "jlptLevel": 2}},
    {"literal": "観", "radicals": [{"type": "classical", "value": 147}], "misc": {"grade": 4, "strokeCounts": [18], "frequency": 476, "jlptLevel": 2}},
    {"literal": "挙", "radicals": [{"type": "classical", "value": 64}], "misc": {"grade": 4, "strokeCounts": [10], "frequency": 257, "jlptLevel": 1}},
    {"literal": "圏", "radicals": [{"type": "classical", "value": 31}], "misc": {"grade": 8, "strokeCounts": [12], "frequency": 1216, "jlptLevel": 1}},
    {"literal": "語", "radicals": [{"type": "classical", "value": 149}], "misc": {"grade": 2, "strokeCounts": [14], "frequency": 301, "jlptLevel": 4}},
    {"literal": "交", "radicals": [{"type": "classical", "value": 8}], "misc": {"grade": 2, "strokeCounts": [6], "frequency": 178, "jlptLevel": 2}, "readingMeaning": {"groups": [{"meanings": [{"lang": "en", "value": "mingle"}, {"lang": "en", "value": "mixing"}, {"lang": "en", "value": "association"}, {"lang": "en", "value": "coming & going"}]}]}},
    {"literal": "校", "radicals": [{"type": "classical", "value": 75}], "misc": {"grade": 1, "strokeCounts": [10], "frequency": 294, "jlptLevel": 4}},
    {"literal": "郊", "radicals": [{"type": "classical", "value": 163}], "misc": {"grade": 8, "strokeCounts": [9, 8], "frequency": 1304, "jlptLevel": 2}},
    {"literal": "国", "radicals": [{"type": "classical", "value": 31}], "misc": {"grade": 2, "strokeCounts": [8], "frequency": 3, "jlptLevel": 4}},
    {"literal": "在", "radicals": [{"type": "classical", "value": 32}], "misc": {"grade": 5, "strokeCounts": [6], "frequency": 211, "jlptLevel": 2}},
    {"literal": "三", "radicals": [{"type": "classical", "value": 1}], "misc": {"grade": 1, "strokeCounts": [3], "frequency": 14, "jlptLevel": 4}},
    {"literal": "紙", "radicals": [{"type": "classical", "value": 120}], "misc": {"grade": 2, "strokeCounts": [10], "frequency": 559, "jlptLevel": 3}},
    {"literal": "紫", "radicals": [{"type": "classical", "value": 120}], "misc": {"grade": 8, "strokeCounts": [12], "frequency": 1516, "jlptLevel": 1}},
    {"literal": "手", "radicals": [{"type": "classical", "value": 64}], "misc": {"grade": 1, "strokeCounts": [4], "frequency": 60, "jlptLevel": 4}},
    {"literal": "出", "radicals": [{"type": "classical", "value": 17}], "misc": {"grade": 1, "strokeCounts": [5], "frequency": 13, "jlptLevel": 4}},
    {"literal": "除", "radicals": [{"type": "classical", "value": 170}], "misc": {"grade": 6, "strokeCounts": [10], "frequency": 594, "jlptLevel": 2}},
    {"literal": "上", "radicals": [{"type": "classical", "value": 1}], "misc": {"grade": 1, "strokeCounts": [3], "frequency": 35, "jlptLevel": 4}, "readingMeaning": {"groups": [{"meanings": [{"lang": "en", "value": "above"}, {"lang": "en", "value": "up"}]}]}},
    {"literal": "臣", "radicals": [{"type": "classical", "value": 131}], "misc": {"grade": 4, "strokeCounts": [7], "frequency": 1249, "jlptLevel": 2}},
    {"literal": "人", "radicals": [{"type": "classical", "value": 9}], "misc": {"grade": 1, "strokeCounts": [2], "frequency": 5, "jlptLevel": 4}},
    {"literal": "線", "radicals": [{"type": "classical", "value": 120}], "misc": {"grade": 2, "strokeCounts": [15], "frequency": 382, "jlptLevel": 2}},
    {"literal": "疎", "radicals": [{"type": "classical", "value": 103}], "misc": {"grade": 8, "strokeCounts": [12], "frequency": 1572, "jlptLevel": 1}},
    {"literal": "早", "radicals": [{"type": "classical", "value": 72}], "misc": {"grade": 1, "strokeCounts": [6], "frequency": 402, "jlptLevel": 3}, "readingMeaning": {"groups": [{"meanings": [{"lang": "en", "value": "early"}, {"lang": "en", "value": "fast"}]}]}},
    {"literal": "送", "radicals": [{"type": "classical", "value": 162}], "misc": {"grade": 3, "strokeCounts": [9, 8], "frequency": 311, "jlptLevel": 3}},
    {"literal": "側", "radicals": [{"type": "classical", "value": 9}], "misc": {"grade": 4, "strokeCounts": [11], "frequency": 216, "jlptLevel": 2}},
    {"literal": "速", "radicals": [{"type": "classical", "value": 162}], "misc": {"grade": 3, "strokeCounts": [10, 9], "frequency": 576, "jlptLevel": 2}, "readingMeaning": {"groups": [{"meanings": [{"lang": "en", "value": "quick"}, {"lang": "en", "value": "fast"}]}]}},
    {"literal": "対", "radicals": [{"type": "classical", "value": 41}], "misc": {"grade": 3, "strokeCounts": [7], "frequency": 34, "jlptLevel": 2}},
    {"literal": "台", "radicals": [{"type": "classical", "value": 30}], "misc": {"grade": 2, "strokeCounts": [5], "frequency": 262, "jlptLevel": 3}},
    {"literal": "大", "radicals": [{"type": "classical", "value": 37}], "misc": {"grade": 1, "strokeCounts": [3], "frequency": 7, "jlptLevel": 4}},
    {"literal": "町", "radicals": [{"type": "classical", "value": 102}], "misc": {"grade": 1, "strokeCounts": [7], "frequency": 292, "jlptLevel": 3}},
    {"literal": "二", "radicals": [{"type": "classical", "value": 7}], "misc": {"grade": 1, "strokeCounts": [2], "frequency": 9, "jlptLevel": 4}},
    {"literal": "発", "radicals": [{"type": "classical", "value": 105}], "misc": {"grade": 3, "strokeCounts": [9], "frequency": 32, "jlptLevel": 3}},
    {"literal": "表", "radicals": [{"type": "classical", "value": 145}], "misc": {"grade": 3, "strokeCounts": [8], "frequency": 77, "jlptLevel": 2}},
    {"literal": "夫", "radicals": [{"type": "classical", "value": 37}], "misc": {"grade": 4, "strokeCounts": [4], "frequency": 335, "jlptLevel": 2}},
    {"literal": "放", "radicals": [{"type": "classical", "value": 66}], "misc": {"grade": 3, "strokeCounts": [8], "frequency": 288, "jlptLevel": 2}},
    {"literal": "堀", "radicals": [{"type": "classical", "value": 32}], "misc": {"grade": 8, "strokeCounts": [11], "frequency": 1285, "jlptLevel": 1}},
    {"literal": "末", "radicals": [{"type": "classical", "value": 75}], "misc": {"grade": 4, "strokeCounts": [5], "frequency": 456, "jlptLevel": 2}},
    {"literal": "未", "radicals": [{"type": "classical", "value": 75}], "misc": {"grade": 4, "strokeCounts": [5], "frequency": 650, "jlptLevel": 2}},
    {"literal": "務", "radicals": [{"type": "classical", "value": 19}], "misc": {"grade": 5, "strokeCounts": [11], "frequency": 111, "jlptLevel": 2}},
    {"literal": "面", "radicals": [{"type": "classical", "value": 176}], "misc": {"grade": 3, "strokeCounts": [9], "frequency": 186, "jlptLevel": 2}},
    {"literal": "来", "radicals": [{"type": "classical", "value": 75}], "misc": {"grade": 2, "strokeCounts": [7], "frequency": 102, "jlptLevel": 4}},
    {"literal": "欄", "radicals": [{"type": "classical", "value": 75}], "misc": {"grade": 8, "strokeCounts": [20], "frequency": 1523, "jlptLevel": 1}},
    {"literal": "例", "radicals": [{"type": "classical", "value": 9}], "misc": {"grade": 4, "strokeCounts": [8], "frequency": 399, "jlptLevel": 2}},
]

KANJIUM_LOOKALIKES = """\
人	入,八
末	未,夫
学	宇,字
夫	末,未
未	夫,末
送	迷,遅
愛	受
可	司
大	太,犬
手	毛
表	麦
早	古
発	登
"""

KANJIUM_SYNONYMS = """\
越	超
下	低
校	較
三	参
上	登,乗,行,与,献,参,伺
人	仁,民
早	速,疾,迅
速	疾,迅,早
大	巨,太
台	棚
二	弐,両
発	遣
末	端
"""

KANJIUM_ANTONYMS = """\
愛	憎
下	上,登
可	否
外	内,中
学	教
手	足
出	入,退
上	下
早	晩
送	迎,受
速	遅
大	小
発	収
表	裏
夫	妻
末	本,根,始
未	既
"""

KANJIUM_KANJIDICT = """\
愛	心		愛
案	木		安
以	人		
意	心		
越	走		
下	一		
可	口		可
海	水	氵	毎
外	夕		
学	子		
官	宀		官
観	見		𮥶
挙	手		
圏	囗		龹
語	言	訁	五
交	亠		交
校	木		交
郊	邑	⻏	交
国	囗		
在	土		
三	一		
紙	糸		氏
紫	糸		此
手	手		
出	凵		
除	阜	⻖	余
上	一		
臣	臣		
人	人		
線	糸		泉
疎	疋		
早	日		
送	辵	辶	
側	人	亻	則
速	辵	辶	束
対	寸		
台	口		台
大	大		
町	田		丁
二	二		二
発	癶		
表	衣		表
夫	大		夫
放	攴	攵	方
堀	土		
末	木		末
未	木		未
務	力		矛
面	面		面
来	木		
欄	木		闌
例	人	亻	
"""

KANJIUM_PHONETICS = """\
方	ホウ、ボウ	12	Mixed-reading phonetic
丁	チョウ、テイ	7	Mixed-reading phonetic
五	ゴ	7	Absolute phonetic
可	カ	7	Single-reading phonetic
交	コウ	5	Single-reading phonetic
余	ジョ、ト	5	Mixed-reading phonetic
台	タイ	5	Single-reading phonetic
安	アン	5	Absolute phonetic
官	カン	5	Absolute phonetic
未	ミ、マイ	5	Mixed-reading phonetic
此	シ、サイ	5	Mixed-reading phonetic
毎	カイ	5	Single-reading phonetic
龹	ケン	5	Single-reading phonetic
末	マツ、バツ	4	Mixed-reading phonetic
二	ニ	3	Single-reading phonetic
則	ソク	3	Absolute phonetic
夫	フ	3	Single-reading phonetic
泉	セン	3	Absolute phonetic
矛	ム	3	Single-reading phonetic
闌	ラン	3	Single-reading phonetic
𮥶	カン	3	Single-reading phonetic
愛	アイ	2	Absolute phonetic
束	ソク	2	Single-reading phonetic
氏	シ	2	Single-reading phonetic
表	ヒョウ	2	Absolute phonetic
面	メン	2	Absolute phonetic
"""

YENCKEN_STROKE_EDIT = """\
上 五 0.5 止 0.5 王 0.5 立 0.4 玉 0.4 生 0.4 正 0.4 且 0.4 主 0.4 央 0.4
発 廃 0.75 登 0.583333 尾 0.555556 洗 0.555556 光 0.555556 柔 0.555556 完 0.555556 渓 0.545455 斎 0.545455 案 0.5
学 浮 0.7 字 0.625 労 0.625 栄 0.555556 存 0.5 好 0.5 注 0.5 沈 0.5 受 0.5 蛍 0.454545
越 裁 0.666667 赴 0.666667 茂 0.666667 栽 0.583333 起 0.583333 超 0.583333 茶 0.583333 走 0.583333 載 0.538462 戒 0.5
三 王 0.75 士 0.666667 干 0.666667 二 0.666667 与 0.666667 工 0.666667 土 0.666667 左 0.6 玉 0.6 圧 0.6
大 丈 1 友 0.75 反 0.75 太 0.75 文 0.75 天 0.75 犬 0.75 夫 0.75 木 0.75 人 0.666667
挙 誉 0.615385 産 0.545455 添 0.545455 済 0.545455 涯 0.545455 摩 0.533333 浄 0.5 掌 0.5 巻 0.5 涙 0.5
出 屈 0.625 拙 0.625 市 0.6 山 0.6 岩 0.5 岸 0.5 岬 0.5 掘 0.454545 堀 0.454545 峠 0.444444
末 未 1 朱 0.833333 木 0.8 夫 0.8 天 0.8 床 0.714286 来 0.714286 米 0.666667 休 0.666667 抹 0.625
愛 憂 0.666667 優 0.647059 受 0.615385 栄 0.538462 慶 0.533333 緩 0.466667 淡 0.461538 授 0.461538 労 0.461538 後 0.461538
送 迭 0.888889 迷 0.888889 逆 0.666667 遂 0.666667 料 0.6 途 0.6 逐 0.6 逓 0.6 遅 0.583333 達 0.583333
手 午 0.75 牛 0.75 毛 0.75 生 0.6 矢 0.6 失 0.6 半 0.6 干 0.5 氏 0.5 朱 0.5
表 俵 0.8 衣 0.75 麦 0.75 契 0.666667 装 0.666667 老 0.625 攻 0.625 依 0.625 赤 0.625 走 0.625
可 何 0.714286 吏 0.666667 河 0.625 奇 0.625 京 0.625 事 0.625 右 0.6 古 0.6 世 0.6 石 0.6
速 勅 0.7 遠 0.692308 還 0.625 述 0.6 逐 0.6 束 0.6 追 0.6 迷 0.6 逮 0.545455 違 0.538462
外 多 0.666667 列 0.666667 名 0.666667 斥 0.6 夕 0.6 系 0.571429 例 0.5 各 0.5 烈 0.5 死 0.5
未 末 1 朱 0.833333 夫 0.8 木 0.8 天 0.8 床 0.714286 来 0.714286 米 0.666667 休 0.666667 妹 0.625
放 旅 0.8 倣 0.8 族 0.727273 旋 0.727273 施 0.666667 契 0.666667 赦 0.636364 攻 0.625 交 0.625 衣 0.625
早 車 0.857143 申 0.833333 甲 0.833333 果 0.75 卓 0.75 昇 0.75 町 0.714286 里 0.714286 昨 0.666667 卑 0.666667
紙 級 0.7 紀 0.7 糾 0.7 紛 0.7 純 0.7 紅 0.7 約 0.7 給 0.666667 絵 0.666667 紹 0.636364
交 衣 0.833333 床 0.714286 変 0.666667 文 0.666667 疫 0.666667 立 0.666667 灰 0.666667 父 0.666667 充 0.666667 炭 0.666667
校 板 0.7 核 0.7 林 0.7 株 0.7 枚 0.7 絞 0.666667 粒 0.636364 械 0.636364 較 0.615385 秒 0.6
夫 天 1 末 0.8 失 0.8 矢 0.8 未 0.8 丈 0.75 元 0.75 木 0.75 大 0.75 文 0.75
人 入 1 八 1 丈 0.666667 及 0.666667 久 0.666667 大 0.666667 犬 0.5 文 0.5 反 0.5 父 0.5
台 名 0.666667 始 0.625 治 0.625 占 0.6 石 0.6 古 0.6 句 0.6 右 0.6 口 0.6 加 0.6
二 土 0.666667 工 0.666667 士 0.666667 三 0.666667 与 0.666667 干 0.666667 仁 0.5 互 0.5 午 0.5 十 0.5
下 不 0.75 十 0.666667 寸 0.666667 斥 0.6 犬 0.5 迅 0.5 木 0.5 太 0.5 仏 0.5 朴 0.5
"""

YENCKEN_YEH_LI = """\
上 下 0.577 一 0.500 互 0.354 正 0.289 本 0.289 末 0.289 未 0.289 士 0.289 土 0.289 両 0.289
学 栄 0.833 労 0.833 蛍 0.722 営 0.722 覚 0.680 愛 0.577 受 0.577 巣 0.500 妥 0.500 単 0.500
越 起 0.772 赴 0.772 超 0.714 趣 0.668 載 0.571 裁 0.571 圧 0.567 在 0.507 造 0.463 老 0.463
三 二 0.707 霊 0.500 震 0.500 塗 0.500 零 0.471 戸 0.408 今 0.408 面 0.354 芸 0.354 立 0.354
大 犬 0.577 央 0.577 夫 0.577 天 0.500 失 0.447 齢 0.000 鼻 0.000 鼓 0.000 黙 0.000 黒 0.000
挙 誉 0.707 掌 0.667 単 0.544 真 0.504 基 0.504 具 0.500 堂 0.471 呉 0.447 典 0.447 撃 0.444
出 両 0.408 齢 0.000 鼻 0.000 鼓 0.000 黙 0.000 黒 0.000 黄 0.000 麻 0.000 麦 0.000 麗 0.000
末 本 0.667 未 0.667 来 0.577 木 0.577 一 0.577 朱 0.516 互 0.408 粛 0.365 米 0.333 正 0.333
発 元 0.756 完 0.617 冠 0.617 見 0.378 兄 0.378 余 0.378 二 0.378 突 0.338 空 0.338 究 0.338
愛 受 0.750 妥 0.722 菜 0.625 営 0.625 奨 0.589 栄 0.577 学 0.577 労 0.577 爵 0.533 蛍 0.500
送 関 0.889 遂 0.596 逆 0.504 疾 0.504 医 0.504 痴 0.471 道 0.444 痘 0.408 達 0.378 闘 0.354
早 草 0.866 卓 0.707 章 0.612 替 0.577 晶 0.577 軍 0.471 量 0.436 輩 0.436 暑 0.436 墾 0.436
手 千 0.707 士 0.577 土 0.577 重 0.567 十 0.500 一 0.500 里 0.447 垂 0.378 互 0.354 正 0.289
表 毒 0.408 青 0.333 衷 0.333 衣 0.333 害 0.333 憲 0.289 実 0.289 契 0.289 責 0.258 袋 0.258
可 局 0.894 司 0.894 后 0.500 同 0.500 造 0.408 虞 0.408 痘 0.408 斤 0.408 庁 0.408 周 0.408
下 上 0.577 一 0.577 互 0.408 正 0.333 本 0.333 末 0.333 未 0.333 士 0.333 土 0.333 両 0.333
外 朴 0.500 移 0.354 残 0.354 列 0.354 傑 0.354 腕 0.316 例 0.316 隣 0.289 液 0.289 殉 0.289
未 朱 0.775 本 0.667 末 0.667 来 0.577 木 0.577 一 0.577 互 0.408 粛 0.365 米 0.333 正 0.333
放 倣 0.816 激 0.577 敷 0.577 防 0.500 肪 0.500 枚 0.500 改 0.500 妨 0.500 訪 0.408 牧 0.408
紙 維 0.800 紺 0.800 細 0.800 紡 0.800 純 0.800 紅 0.800 紀 0.800 糾 0.800 縁 0.730 紹 0.730
交 六 0.775 父 0.447 恋 0.447 変 0.447 貴 0.365 蛮 0.365 赤 0.338 貝 0.258 衣 0.258 盲 0.258
校 郊 0.833 効 0.833 較 0.680 絞 0.680 醸 0.408 林 0.408 松 0.408 嬢 0.408 譲 0.387 壌 0.369
夫 失 0.775 大 0.577 十 0.577 千 0.408 犬 0.333 央 0.333 士 0.333 土 0.333 車 0.289 手 0.289
人 天 0.500 内 0.500 幾 0.408 丙 0.408 齢 0.000 鼻 0.000 鼓 0.000 黙 0.000 黒 0.000 黄 0.000
台 怠 0.816 蚕 0.707 蛮 0.577 言 0.500 蛍 0.500 繭 0.500 弁 0.500 品 0.500 呈 0.500 召 0.500
二 三 0.707 芸 0.500 元 0.500 余 0.500 雷 0.447 雪 0.447 会 0.447 需 0.408 雲 0.408 矢 0.408
速 過 0.500 迷 0.500 透 0.447 違 0.408 造 0.408 追 0.408 還 0.378 遺 0.378 遷 0.378 遣 0.378
"""

YENCKEN_FLASHCARDS = """\
4 三 二王
5 上 止土
6 下 丁不
9 二 一三
11 人 入八
21 出 山
38 外 多朴
40 大 犬丈
44 学 字宇
54 手 毛千
64 校 枝株
134 台 召合
185 早 草卓
225 発 登葵
236 紙 級純
260 送 迭迷
"""

KANJIDIST = {"nearest": {"二": {"三": 0.1085, "仁": 0.1409, "五": 0.1433, "示": 0.167, "元": 0.169, "芋": 0.1741, "宇": 0.177, "互": 0.1776, "亜": 0.1779, "半": 0.1825, "井": 0.1828, "丼": 0.1867, "汚": 0.1899, "芸": 0.1903, "謄": 0.1905, "伝": 0.1908, "悪": 0.1933, "会": 0.1989, "完": 0.1995, "悟": 0.2037}, "人": {"今": 0.1352, "介": 0.1396, "以": 0.1456, "決": 0.1546, "券": 0.1548, "令": 0.1591, "巻": 0.1591, "合": 0.1651, "企": 0.166, "快": 0.1694, "全": 0.1696, "実": 0.173, "会": 0.1733, "冷": 0.1783, "泰": 0.1793, "含": 0.1801, "内": 0.1804, "春": 0.1814, "似": 0.1816, "奉": 0.182}, "三": {"一": 0.1645, "上": 0.1521, "下": 0.1735, "浅": 0.0771, "二": 0.1085, "桟": 0.1256, "互": 0.1317, "残": 0.1352, "践": 0.1383, "五": 0.1396, "銭": 0.1459, "仁": 0.1512, "示": 0.1537, "寿": 0.1626, "実": 0.169, "元": 0.1691, "丘": 0.1705, "寒": 0.1749, "与": 0.1779, "芋": 0.1791, "左": 0.1956, "万": 0.1825, "汚": 0.1896}, "上": {"一": 0.1637, "下": 0.0467, "正": 0.135, "土": 0.1366, "止": 0.1412, "三": 0.1521, "外": 0.1535, "主": 0.1589, "訃": 0.1626, "朴": 0.1648, "丘": 0.1754, "吐": 0.1764, "征": 0.1766, "五": 0.1839, "占": 0.1841, "与": 0.1842, "丁": 0.1855, "旦": 0.1869, "圧": 0.1875, "且": 0.1902}, "下": {"一": 0.1489, "上": 0.0467, "正": 0.1187, "止": 0.1423, "丁": 0.1444, "外": 0.1529, "訃": 0.162, "朴": 0.1642, "征": 0.1691, "不": 0.1735, "三": 0.1735, "万": 0.1765, "七": 0.1773, "可": 0.1792, "与": 0.1805, "証": 0.1845, "定": 0.186, "占": 0.1865, "丈": 0.1883, "峠": 0.1885}, "大": {"太": 0.0186, "犬": 0.0188, "夫": 0.0506, "天": 0.0713, "失": 0.0724, "汰": 0.0823, "央": 0.0829, "矢": 0.0862, "沃": 0.1027, "決": 0.1056, "爽": 0.1147, "伏": 0.1147, "快": 0.1305, "状": 0.131, "英": 0.1388, "笑": 0.1438, "奈": 0.1454, "咲": 0.1457, "扶": 0.1469, "妖": 0.1485, "美": 0.1621, "参": 0.1545, "突": 0.1486}, "手": {"看": 0.131, "挙": 0.1509, "呼": 0.1599, "掌": 0.1604, "拳": 0.1703, "牛": 0.1746, "写": 0.1765, "承": 0.1784, "摯": 0.179, "摩": 0.1828, "撃": 0.1872, "件": 0.223, "拝": 0.2337, "執": 0.2351, "隣": 0.2379, "扱": 0.2442, "据": 0.245, "斜": 0.2456, "降": 0.2471, "握": 0.2483}, "出": {"山": 0.1048, "仙": 0.1116, "拙": 0.1226, "幽": 0.1274, "屈": 0.1336, "画": 0.161, "堀": 0.1683, "屯": 0.171, "掘": 0.1735, "凸": 0.1756, "両": 0.1791, "凶": 0.1794, "峠": 0.1797, "窟": 0.1817, "歯": 0.1863, "悩": 0.1884, "岐": 0.1891, "岳": 0.1898, "中": 0.1898, "本": 0.1904, "弔": 0.197, "凹": 0.1914}, "台": {"中": 0.1393, "名": 0.1495, "口": 0.141, "石": 0.1229, "右": 0.143, "公": 0.1603, "点": 0.1424, "広": 0.164, "古": 0.1285, "冶": 0.0724, "治": 0.0738, "怠": 0.1114, "占": 0.1166, "呂": 0.1267, "召": 0.1288, "舌": 0.1409, "始": 0.1412, "沿": 0.1424, "合": 0.1428, "吉": 0.1446, "谷": 0.1459, "胎": 0.1462, "否": 0.1466, "告": 0.1506, "仏": 0.1667}, "外": {"上": 0.1535, "下": 0.1529, "名": 0.1373, "夕": 0.1346, "列": 0.1388, "多": 0.1435, "訃": 0.1524, "止": 0.1531, "朴": 0.1547, "久": 0.1557, "死": 0.1576, "烈": 0.1702, "宛": 0.1744, "夜": 0.1753, "正": 0.1778, "例": 0.1792, "怨": 0.18, "残": 0.1817, "升": 0.1838, "拶": 0.1843, "非": 0.233}, "早": {"日": 0.1437, "単": 0.0508, "卓": 0.0566, "昇": 0.0617, "卑": 0.0833, "草": 0.0902, "章": 0.0948, "典": 0.1071, "甲": 0.1146, "悼": 0.1152, "果": 0.1189, "申": 0.1189, "里": 0.124, "昆": 0.1255, "昔": 0.1268, "旦": 0.1326, "曲": 0.1337, "油": 0.1343, "由": 0.1346, "旨": 0.1358, "宙": 0.1367, "古": 0.1395, "黒": 0.1423, "星": 0.1407, "世": 0.1608, "卒": 0.1538, "率": 0.1729, "弁": 0.153, "混": 0.147, "皇": 0.1418, "泉": 0.1413, "辛": 0.163, "傘": 0.1714, "湿": 0.1517, "碑": 0.1549}, "交": {"文": 0.1549, "校": 0.1281, "六": 0.1804, "父": 0.0951, "炎": 0.1364, "絞": 0.149, "郊": 0.1513, "支": 0.1579, "効": 0.1606, "較": 0.1629, "淡": 0.1688, "又": 0.1697, "伎": 0.1749, "充": 0.176, "攻": 0.1768, "京": 0.1779, "衣": 0.178, "玄": 0.1782, "方": 0.1783, "市": 0.179, "立": 0.1792, "亡": 0.1797}, "学": {"子": 0.1313, "字": 0.0479, "宇": 0.0994, "浮": 0.1244, "享": 0.1409, "季": 0.1481, "労": 0.1483, "栄": 0.1535, "存": 0.1562, "好": 0.1563, "孝": 0.1569, "営": 0.1603, "孔": 0.1605, "蛍": 0.1648, "厚": 0.1693, "党": 0.1704, "覚": 0.1721, "勃": 0.1742, "乳": 0.1754, "宝": 0.1791, "孤": 0.1971, "壱": 0.1835}, "未": {"本": 0.0165, "水": 0.2399, "木": 0.0421, "休": 0.0973, "体": 0.0976, "来": 0.0341, "東": 0.1199, "米": 0.0487, "妹": 0.1208, "味": 0.0808, "乗": 0.1387, "氷": 0.2263, "末": 0.0273, "朱": 0.0275, "束": 0.0938, "昧": 0.1088, "珠": 0.1117, "采": 0.1154, "床": 0.1175, "抹": 0.1178, "殊": 0.1273, "株": 0.1307, "栄": 0.132, "査": 0.1424, "永": 0.2032, "策": 0.1359}, "末": {"本": 0.0396, "木": 0.0587, "林": 0.1339, "休": 0.0955, "体": 0.0963, "来": 0.0324, "東": 0.1186, "光": 0.1669, "米": 0.1197, "妹": 0.1246, "味": 0.0854, "乗": 0.1397, "不": 0.16, "無": 0.195, "求": 0.1976, "未": 0.0273, "朱": 0.0375, "束": 0.0921, "昧": 0.113, "抹": 0.1138, "采": 0.1162, "珠": 0.1166, "床": 0.1185, "殊": 0.1292, "栄": 0.1328, "査": 0.139, "永": 0.2074, "策": 0.1366, "株": 0.1344, "丈": 0.1672, "彩": 0.1619, "矛": 0.1815, "朴": 0.1386}, "校": {"枚": 0.067, "板": 0.1018, "核": 0.1072, "枝": 0.1116, "牧": 0.1143, "柿": 0.115, "絞": 0.128, "交": 0.1281, "投": 0.1387, "枢": 0.1411, "枕": 0.1433, "柱": 0.1446, "桁": 0.1446, "机": 0.1456, "林": 0.1456, "杯": 0.1457, "郊": 0.1458, "松": 0.1462, "枯": 0.1467, "朽": 0.147, "父": 0.1643, "効": 0.1554, "桜": 0.1547, "攻": 0.1534, "炎": 0.1887, "淡": 0.1815, "桃": 0.1575, "牲": 0.1793, "拉": 0.1532, "栓": 0.1529}, "紙": {"細": 0.1427, "級": 0.1134, "低": 0.1163, "抵": 0.1234, "氏": 0.134, "民": 0.1359, "眠": 0.1366, "底": 0.1389, "紛": 0.14, "約": 0.1408, "絞": 0.1409, "給": 0.141, "紺": 0.1414, "絵": 0.1416, "紹": 0.1416, "紡": 0.1417, "統": 0.1418, "紋": 0.142, "純": 0.1422, "紅": 0.1429, "終": 0.143, "続": 0.1447, "総": 0.1435, "紀": 0.1444, "絶": 0.1493, "納": 0.1445, "縮": 0.1605, "邸": 0.1507, "糾": 0.1437}, "表": {"俵": 0.0774, "衷": 0.0906, "装": 0.1105, "袋": 0.1176, "喪": 0.1194, "衣": 0.1215, "哀": 0.1221, "依": 0.1253, "裂": 0.1311, "衰": 0.1353, "製": 0.145, "褒": 0.1472, "懐": 0.1697, "壊": 0.1699, "裏": 0.1706, "壌": 0.1707, "譲": 0.172, "猿": 0.1722, "襲": 0.1737, "貴": 0.1762, "斉": 0.1794, "乏": 0.2184}, "発": {"元": 0.1233, "廃": 0.0942, "完": 0.1224, "玩": 0.1319, "登": 0.1392, "冠": 0.1511, "院": 0.161, "澄": 0.1716, "奔": 0.1721, "丼": 0.1729, "井": 0.1736, "兄": 0.174, "先": 0.1747, "況": 0.1758, "充": 0.1761, "売": 0.1763, "光": 0.1765, "児": 0.1768, "免": 0.1775, "洗": 0.1776}, "送": {"近": 0.1463, "迭": 0.0449, "咲": 0.1193, "逃": 0.1219, "朕": 0.1319, "遷": 0.1366, "券": 0.1429, "迅": 0.144, "疾": 0.1441, "述": 0.1441, "巻": 0.1453, "逆": 0.1462, "迎": 0.1464, "辺": 0.1465, "迫": 0.1467, "巡": 0.1476, "渓": 0.1476, "込": 0.1478, "追": 0.1482, "遂": 0.1488, "族": 0.1569, "医": 0.1525, "関": 0.1873, "候": 0.1633, "迷": 0.1512, "退": 0.15, "涙": 0.1691, "還": 0.1529, "透": 0.1588, "随": 0.1561, "逮": 0.1646, "惨": 0.1768, "遭": 0.1658, "侯": 0.1526, "逐": 0.1548, "逝": 0.1569, "遵": 0.1729}, "速": {"遠": 0.1032, "和": 0.1218, "味": 0.1183, "述": 0.0656, "疎": 0.0994, "辣": 0.1062, "連": 0.1079, "透": 0.1083, "適": 0.1085, "束": 0.1117, "造": 0.1163, "達": 0.1179, "保": 0.1192, "逸": 0.1237, "逓": 0.1256, "逮": 0.1273, "架": 0.1297, "枯": 0.1307, "勅": 0.131, "程": 0.1332, "過": 0.1431, "税": 0.1333, "衆": 0.1814, "困": 0.161, "違": 0.1335, "避": 0.1496, "遣": 0.1385, "還": 0.139, "縫": 0.1755, "燥": 0.1615, "遵": 0.1754}, "放": {"気": 0.1898, "文": 0.1555, "方": 0.1636, "教": 0.1469, "数": 0.1529, "対": 0.1553, "倣": 0.0794, "枚": 0.1138, "救": 0.1155, "政": 0.1194, "牧": 0.121, "敷": 0.1211, "故": 0.1234, "改": 0.1254, "攻": 0.1266, "敗": 0.1372, "激": 0.1375, "致": 0.138, "族": 0.1384, "傲": 0.1407, "蚊": 0.1413, "紋": 0.1446, "敵": 0.1453, "赦": 0.1471, "敢": 0.1496, "旅": 0.152, "散": 0.1524, "旗": 0.174, "防": 0.1609, "済": 0.1716, "敬": 0.1509, "施": 0.1639, "坊": 0.1606, "斎": 0.1756, "斉": 0.1689, "芳": 0.1681, "旋": 0.1591}, "夫": {"大": 0.0506, "天": 0.036, "九": 0.1712, "火": 0.2026, "犬": 0.0506, "少": 0.1824, "太": 0.0506, "春": 0.1417, "丸": 0.1746, "矢": 0.063, "決": 0.1054, "君": 0.1393, "央": 0.0809, "漢": 0.1523, "不": 0.1586, "必": 0.1751, "失": 0.0276, "汰": 0.0822, "沃": 0.0925, "爽": 0.1127, "伏": 0.1146, "扶": 0.1236, "丈": 0.124, "咲": 0.1247, "券": 0.125, "渓": 0.1274, "快": 0.1304, "巻": 0.1304, "状": 0.1309, "参": 0.1575, "笑": 0.1376, "英": 0.1418, "奈": 0.1483, "蚕": 0.1414, "奉": 0.1434, "寿": 0.1633, "妖": 0.1415, "泰": 0.1362, "秩": 0.1443, "凡": 0.1829, "吏": 0.146, "屯": 0.161, "泌": 0.1824, "迭": 0.144}, "愛": {"後": 0.1667, "冬": 0.1724, "麦": 0.1547, "受": 0.1151, "客": 0.118, "変": 0.1557, "曖": 0.0924, "憂": 0.1095, "優": 0.1424, "夏": 0.1564, "密": 0.1576, "寧": 0.1605, "慶": 0.1625, "唆": 0.1629, "窓": 0.1638, "蜜": 0.1674, "俊": 0.1683, "授": 0.1696, "憲": 0.1703, "条": 0.1708, "処": 0.1762, "麺": 0.1851}, "可": {"一": 0.1858, "下": 0.1792, "何": 0.0991, "万": 0.1741, "才": 0.1758, "事": 0.1306, "号": 0.1225, "丁": 0.0914, "荷": 0.1476, "豆": 0.1431, "不": 0.1586, "司": 0.1504, "崎": 0.1611, "灯": 0.1477, "埼": 0.1518, "河": 0.0722, "訂": 0.0999, "苛": 0.1087, "呼": 0.1129, "衰": 0.1136, "奇": 0.1162, "否": 0.136, "后": 0.1392, "吏": 0.143, "寄": 0.1442, "衷": 0.1448, "呉": 0.1469, "庁": 0.1566, "与": 0.189, "互": 0.1874, "了": 0.1867, "叫": 0.1529, "亜": 0.1594, "矛": 0.1793, "𠮟": 0.1722, "牙": 0.1836}, "挙": {"手": 0.1509, "兵": 0.171, "誉": 0.1343, "掌": 0.1362, "看": 0.1476, "拳": 0.1527, "摯": 0.1625, "摩": 0.1682, "承": 0.1686, "脊": 0.1709, "撃": 0.1723, "浜": 0.1754, "寒": 0.1775, "基": 0.1787, "呉": 0.1792, "章": 0.1805, "単": 0.1817, "碁": 0.1836, "軍": 0.1856, "具": 0.1858, "並": 0.1903}, "越": {"走": 0.1262, "感": 0.1563, "起": 0.1255, "城": 0.1413, "徒": 0.1331, "減": 0.1433, "蔵": 0.16, "臓": 0.1526, "赴": 0.125, "超": 0.1251, "趣": 0.133, "域": 0.1416, "滅": 0.1453, "威": 0.1513, "栽": 0.1552, "戚": 0.1559, "裁": 0.157, "堤": 0.1574, "繊": 0.1577, "載": 0.1591, "茂": 0.1593}}}
