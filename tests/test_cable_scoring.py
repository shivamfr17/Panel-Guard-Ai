from desktop.services.open_vocabulary_detector import OpenVocabularyProposal
from scripts.evaluate_cable_desktop import score


def box(name="bent_wire", x=0):
    return OpenVocabularyProposal(name, name, name, 0.8, x, 0, x+10, 10)


def test_one_match_per_label_and_per_proposal():
    assert list(score([box(), box()], [box()])) == [("bent_wire", "tp"), ("bent_wire", "fp")]
    assert list(score([box()], [box(), box()])) == [("bent_wire", "tp"), ("bent_wire", "fn")]


def test_wrong_class_or_wrong_location_is_a_miss():
    assert list(score([box("cable_swap")], [box()])) == [("cable_swap", "fp"), ("bent_wire", "fn")]
    assert list(score([box(x=9)], [box()])) == [("bent_wire", "fp"), ("bent_wire", "fn")]
    assert list(score([], [])) == []
