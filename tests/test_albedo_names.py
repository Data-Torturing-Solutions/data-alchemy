"""Company/business name normalisation; every input is a real name from the FSA or Companies House snapshot."""

import pytest

from alchemy.albedo.names import (candidate_legal_names, clean_text, legal_form, name_tokens,
                                  normalise_company_name, split_trading_as)


@pytest.mark.parametrize("raw, norm", [
    ("G. & N. INTERNATIONAL LIMITED", "GN INTERNATIONAL"),
    ("C & J Stores Ltd", "CJ STORES"),
    ("C J STORES LIMITED", "CJ STORES"),
    ("LET’S MIX LTD", "LETS MIX"),                       # curly apostrophe
    ("GRAND HOTEL SWANAGE LIMITED(THE)", "GRAND HOTEL SWANAGE"),
    ("Grand Hotel (Swanage) Ltd", "GRAND HOTEL SWANAGE"),
    ("B&M Retail Ltd", "BM RETAIL"),
    ("Daniels Fish & Chips Ltd", "DANIELS FISH AND CHIPS"),
    ("BARKING CAT BREWING COMPANY LTD.", "BARKING CAT BREWING CO"),
    ("Barking Cat Brewing Company Limited", "BARKING CAT BREWING CO"),
    ("A ONE INSURANCE SERVICES (BLANDFORD) LLP", "A ONE INSURANCE SERVICES BLANDFORD"),
])
def test_normalise_company_name(raw, norm):
    assert normalise_company_name(raw) == norm


def test_both_sides_meet():
    # an FSA name and its Companies House record normalise to the same key
    assert normalise_company_name("Weyfish Ltd") == normalise_company_name("WEYFISH LTD.")
    assert normalise_company_name("St. Tropez Club") == normalise_company_name("ST TROPEZ CLUB LTD")


def test_legal_form_and_trading_as():
    assert legal_form("2020 ACCOUNTANCY LLP") == "LLP"
    assert legal_form("Weyfish Ltd") == legal_form("WEYFISH LIMITED") == "LIMITED"
    legal, trading = split_trading_as("Libre Living T/A Ashwell Lodge")
    assert clean_text(legal) == "LIBRE LIVING" and [clean_text(t) for t in trading] == ["ASHWELL LODGE"]


def test_candidates_cover_trading_names_and_brackets():
    c = candidate_legal_names("Ecotone (Events) T/A Clipper Teas")
    assert "CLIPPER TEAS" in c and "ECOTONE EVENTS" in c
    assert "SRINIKASRII" in candidate_legal_names("Srinikasrii Limited t/a Premier Store")


def test_tokens_drop_stopwords():
    assert name_tokens("The Tea Cabin") == ["TEA", "CABIN"]


def test_bare_ta_is_not_trading_as():
    from alchemy.albedo.names import split_trading_as
    assert split_trading_as("Coffee Ta Shop") == ("Coffee Ta Shop", [])
    assert split_trading_as("Mr Ta Lee") == ("Mr Ta Lee", [])
    assert split_trading_as("ABC Ltd T/A Joe's Cafe") == ("ABC Ltd", ["Joe's Cafe"])
    assert split_trading_as("ABC Ltd T.A. Joes Cafe") == ("ABC Ltd", ["Joes Cafe"])
