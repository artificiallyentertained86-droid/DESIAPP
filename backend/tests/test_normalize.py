import pytest

from app.foods.normalize import normalize


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("Chawal", "chawal"),
        ("daal", "dal"),
        ("channay", "chanay"),
        ("Aloo-Gobi!", "aloo gobi"),
        ("  roti   wheat ", "roti wheat"),
        ("Crème", "creme"),
        ("چائے", "چاۓ"),  # two common spellings of chai
        ("كباب", "کباب"),  # Arabic kaf vs Urdu keheh
        ("روٹي", "روٹی"),  # Arabic yeh vs Urdu yeh
        ("حلوه", "حلوہ"),  # Arabic heh vs Urdu heh goal
        ("مُرغ", "مرغ"),  # diacritic removed
        ("روٹی\u200c", "روٹی"),  # zero-width non-joiner removed
    ],
)
def test_spellings_meet(a, b):
    assert normalize(a) == normalize(b)


def test_different_words_stay_different():
    assert normalize("chai") != normalize("chana")
    assert normalize("چاول") != normalize("چائے")


@pytest.mark.parametrize("text", ["", "   ", "!!!", "--"])
def test_no_letters_gives_empty(text):
    assert normalize(text) == ""
