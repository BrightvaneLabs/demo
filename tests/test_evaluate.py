from halden.assistant.evaluate import results_match


def test_exact_match_ignores_row_order_and_float_noise():
    assert results_match([("meta", 1.38), ("google", 1.82)], [("google", 1.8200001), ("meta", 1.38)])


def test_extra_columns_and_column_order_are_allowed():
    assert results_match([("Linen Throw",)], [(-7292.86, "Linen Throw")])


def test_different_values_or_row_counts_fail():
    assert not results_match([(100.0,)], [(101.0,)])
    assert not results_match([("a",), ("b",)], [("a",)])


def test_case_and_whitespace_in_text_are_ignored():
    assert results_match([("Meta",)], [(" meta ",)])


def test_answer_columns_ignore_supporting_detail():
    expected = [("Linen Throw", -7292.86)]
    assert results_match(expected, [("Linen Throw",)], answer_columns=[0])
    assert not results_match(expected, [("Soy Candle Duo",)], answer_columns=[0])
