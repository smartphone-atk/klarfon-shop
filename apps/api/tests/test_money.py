import pytest

from pricing.money import split_gross


@pytest.mark.parametrize(
    "gross,bp,net,vat",
    [
        (11900, 1900, 10000, 1900),
        (100, 1900, 84, 16),
        (1, 1900, 1, 0),
        (0, 1900, 0, 0),
        (999, 700, 934, 65),
        (500, 0, 500, 0),
    ],
)
def test_split_gross_returns_integer_parts_that_sum_to_gross(gross, bp, net, vat):
    assert split_gross(gross, bp) == (net, vat)
    assert sum(split_gross(gross, bp)) == gross


def test_split_gross_sums_for_every_cent_value():
    for gross in range(0, 5000):
        n, v = split_gross(gross, 1900)
        assert n + v == gross
        assert isinstance(n, int) and isinstance(v, int)


def test_split_gross_rejects_floats_and_negatives():
    with pytest.raises(TypeError):
        split_gross(10.0, 1900)
    with pytest.raises(ValueError):
        split_gross(-1, 1900)


@pytest.mark.parametrize(
    "text,cents",
    [
        ("119,90", 11990),
        ("119.90", 11990),
        ("1.234,50", 123450),
        ("1234,5", 123450),
        ("12", 1200),
        (" 0,05 € ", 5),
        ("0", 0),
    ],
)
def test_parse_euros_reads_german_and_plain_amounts_exactly(text, cents):
    from pricing.money import parse_euros

    assert parse_euros(text) == cents


@pytest.mark.parametrize("text", ["", "abc", "-1,00", "12,345", "1,2,3", "1.234.5", "1e3", "1.234"])
def test_parse_euros_refuses_anything_ambiguous(text):
    from pricing.money import parse_euros

    with pytest.raises(ValueError):
        parse_euros(text)
