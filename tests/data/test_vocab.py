import pytest

from lawrag.data import vocab


def test_reference_type_known_and_groups():
    assert vocab.reference_type(10).label_vi == "Văn bản được sửa đổi bổ sung"
    assert vocab.reference_type("9").group == "genealogy"
    assert vocab.reference_type(3).group == "open_citation"
    assert vocab.VALIDITY_CODES <= {
        c for c, t in vocab.REFERENCE_TYPES.items() if t.group == "genealogy"
    }


def test_reference_type_unknown_raises():
    with pytest.raises(vocab.UnknownCodeError):
        vocab.reference_type(13)
    with pytest.raises(vocab.UnknownCodeError):
        vocab.reference_type("abc")


def test_eff_status_prefix_mapping():
    assert vocab.eff_status("CHL").effect == "in_force"
    assert vocab.eff_status("HHL1P3").effect == "expired_partial"
    assert vocab.eff_status("TNHL1P").effect == "suspended_partial"
    with pytest.raises(vocab.UnknownCodeError):
        vocab.eff_status("HHL1PX")
