from md2farsi.bidi import (
    LRM,
    RLM,
    direction_of,
    has_rtl,
    split_runs,
    strip_markers,
)


def directions(text):
    return ["rtl" if is_rtl else "ltr" for _, is_rtl in split_runs(text)]


def test_split_latin_inside_persian_keeps_both_directions():
    runs = split_runs("متن (English) ادامه")
    assert directions("متن (English) ادامه") == ["rtl", "ltr", "rtl"]
    latin = [text for text, is_rtl in runs if not is_rtl]
    assert "English" in "".join(latin)


def test_brackets_stay_with_latin_run():
    runs = split_runs("متن (English) ادامه")
    latin = [text for text, is_rtl in runs if not is_rtl][0]
    assert "(English)" in latin
    assert runs[0][0].endswith("متن ")


def test_spaces_are_not_swallowed_by_latin_runs():
    runs = split_runs("که Word همچنان")
    assert [text for text, is_rtl in runs if not is_rtl] == ["Word"]
    assert runs[0][0].endswith(" ")
    assert runs[-1][0].startswith(" ")


def test_paragraph_starting_with_latin_is_detected_rtl():
    assert has_rtl("API چیست؟")
    assert direction_of("API چیست؟") == "rtl"
    assert directions("API چیست؟") == ["ltr", "rtl"]


def test_percent_and_version_stay_together():
    runs = split_runs("پیشرفت 100% بود و نسخه v1.2.3 آمد")
    assert any("100%" in text for text, _ in runs)
    assert any("v1.2.3" in text for text, _ in runs)
    assert "v1.2.3" in [text for text, is_rtl in runs if not is_rtl]
    assert direction_of("پیشرفت 100% بود") == "rtl"


def test_url_is_ltr():
    runs = split_runs("به https://example.com/a?b=1 مراجعه کنید")
    url_runs = [text for text, is_rtl in runs if not is_rtl]
    assert any("https://example.com/a?b=1" in text for text in url_runs)


def test_zwnj_does_not_break_rtl_run():
    runs = split_runs("می‌روم به خانه")
    assert len(runs) == 1
    assert runs[0][1] is True
    assert "می‌روم" in runs[0][0]


def test_guillemets_are_rtl():
    runs = split_runs("«سلام» دنیا")
    assert all(is_rtl for _, is_rtl in runs)


def test_number_and_unit():
    runs = split_runs("۳ کیلوگرم برنج")
    assert len(runs) == 1
    assert runs[0][1] is True


def test_markers_are_stripped_and_rebuilt():
    dirty = f"متن{RLM} با{LRM} علامت"
    assert strip_markers(dirty) == "متن با علامت"
    assert RLM not in strip_markers(dirty)


def test_latin_adjacent_to_persian_gets_guard_marker():
    runs = split_runs("APIچیست")
    latin = [text for text, is_rtl in runs if not is_rtl]
    assert latin and LRM in latin[0]
    assert latin[0].strip("\u200e") == "API"


def test_empty_text():
    assert split_runs("") == []
    assert direction_of("") == "ltr"
