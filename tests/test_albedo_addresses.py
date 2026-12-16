"""Postcodes and addresses; raw values copied from the FSA / Companies House snapshot."""

import pytest

from alchemy.albedo.addresses import (find_postcode, house_number, normalise_county, normalise_postcode,
                                      standardise_address)


@pytest.mark.parametrize("raw, pc, issue", [
    ("dt117ag", "DT11 7AG", "reformatted"),
    ("DT110RF", "DT11 0RF", "reformatted"),
    ("Bh21 4aa", "BH21 4AA", "reformatted"),
    ("BH 4 8DT", "BH4 8DT", "reformatted"),
    ("BH19 1HB", "BH19 1HB", None),
])
def test_postcode_reformatted(raw, pc, issue):
    p = normalise_postcode(raw)
    assert p.valid and p.postcode == pc and p.issue == issue
    assert p.sector == pc[:-2] and p.district == pc.split()[0]


@pytest.mark.parametrize("raw, issue", [
    (None, "missing"),
    ("BH1", "outward code only"),
    ("BH1X 0LT", None),          # letter-suffix outward codes exist only in central London
    ("DT1 1CI", None),           # C, I, K, M, O, V are never used in the inward code
])
def test_postcode_invalid(raw, issue):
    p = normalise_postcode(raw)
    assert not p.valid and p.postcode is None
    if issue:
        assert p.issue == issue


def test_find_postcode_in_free_text():
    assert find_postcode("Unit 4, Forest Close, Verwood BH31 6DE") == "BH31 6DE"
    assert find_postcode("no postcode here") is None


@pytest.mark.parametrize("raw, county", [
    ("DOREST", "DORSET"), ("Hants", "HAMPSHIRE"), ("SELECT", None), ("Dorset", "DORSET"),
])
def test_county(raw, county):
    assert normalise_county(raw) == county


def test_standardise_address_real_examples():
    # FHRS AddressLine1..4 as published, with the repeated phrase and the county
    a = standardise_address(["Deverel Farm Deverel Farm Road", None, "Milborne St Andrew", "Dorset"],
                            postcode="DT11 0HX")
    assert a == "DEVEREL FARM ROAD, MILBORNE SAINT ANDREW"
    assert standardise_address(["29-31 High St", "Poole"]) == "29-31 HIGH STREET, POOLE"
    assert house_number("215A OLD CHRISTCHURCH ROAD, BOURNEMOUTH") == "215A"


def test_dr_is_drive_only_at_the_end_and_flat_numbers_are_not_premises():
    from alchemy.albedo.addresses import house_number, standardise_address
    assert standardise_address(["10 Dr Brown Rd"]) == "10 DR BROWN ROAD"
    assert standardise_address(["5 Park Dr"]) == "5 PARK DRIVE"
    assert house_number("FLAT 2, 10 HIGH STREET") == "10"
    assert house_number("FLAT 2, ROSE HOUSE") is None
    assert house_number("UNIT 4, HOLTON ROAD") == "4"
    assert house_number("12A HIGH STREET") == "12A"
