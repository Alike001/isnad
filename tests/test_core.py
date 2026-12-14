"""Fast checks of the rules the verifier rests on. Needs data/build/corpus.json (make data)."""
import pytest

from isnad.corpus import canon_name, load, names_match
from isnad.extract import find
from isnad.norm import norm
from isnad.verify import MemoryGraph, Settings, Verifier, parse_books


def test_norm_strips_marks_and_unifies_letters():
    assert norm("إِنَّمَا الأَعْمَالُ بِالنِّيَّاتِ") == "انما الاعمال بالنيات"


def test_parse_books():
    assert parse_books("متفق عليه")[0] == {"bukhari", "muslim"}
    assert parse_books("رواه الترمذي")[0] == {"tirmidhi"}


def test_names():
    assert names_match(canon_name("عمر بن الخطاب"), canon_name("عمر بن الخطاب"))
    assert not names_match(canon_name("عبد الله"), canon_name("عبد الله بن عمر"))


def test_extract_finds_quotes_and_sources():
    cs = find("قال رسول الله ﷺ: «إنما الأعمال بالنيات» (رواه البخاري) وقال تعالى: ﴿إِنَّ مَعَ الْعُسْرِ يُسْرًا﴾")
    assert [c["kind"] for c in cs] == ["Hadith", "Ayah"]
    assert "البخاري" in cs[0]["claimed_source"]


@pytest.fixture(scope="module")
def v():
    c = load()
    return Verifier(c, MemoryGraph(c, 0.25), Settings(hops=2, near_k=3, fuzzy=0.9, fuzzy_min_words=6))


def test_real_hadith_real_source(v):
    r = v.check("Hadith", {"matn": "إنما الأعمال بالنيات", "claimed_source": "رواه البخاري ومسلم"})
    assert r["matn"].label == "correct" and r["claimed_source"].label == "correct"


def test_made_up_hadith(v):
    assert v.check("Hadith", {"matn": "اطلبوا العلم ولو بالصين"})["matn"].label == "incorrect"


def test_verse_wrong_surah(v):
    r = v.check("Ayah", {"Ayah": "وتعاونوا على البر والتقوى", "claimed_source": "سورة البقرة"})
    assert r["Ayah"].label == "correct" and r["claimed_source"].label == "incorrect"
