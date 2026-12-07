from md2farsi.normalize import normalize_text


def norm(text, **kwargs):
    return normalize_text(text, **kwargs).text


def test_arabic_letters_are_converted():
    assert norm("يك كتاب") == "یک کتاب"


def test_digits_become_persian_in_persian_context():
    assert norm("سال 1402 بود") == "سال ۱۴۰۲ بود"


def test_version_numbers_are_protected():
    assert norm("نسخه 1.2.3 آمد") == "نسخه 1.2.3 آمد"


def test_urls_are_protected():
    text = "به https://example.com/2024/01 مراجعه کن"
    assert "https://example.com/2024/01" in norm(text)


def test_latin_only_text_is_untouched():
    assert norm("Version 1.2 released in 2024") == "Version 1.2 released in 2024"


def test_zwnj_prefix():
    assert norm("میروم") == "می‌روم"
    assert norm("نمیدانم") == "نمی‌دانم"


def test_zwnj_exceptions():
    assert norm("میدان انقلاب") == "میدان انقلاب"
    assert norm("میلیون تومان") == "میلیون تومان"
    assert norm("تنها راه") == "تنها راه"


def test_zwnj_suffix():
    assert norm("کتابها") == "کتاب‌ها"
    assert norm("کتابهای من") == "کتاب‌های من"


def test_zwnj_off():
    assert norm("میروم", zwnj="off") == "میروم"


def test_persian_punctuation():
    assert norm("سلام, چطوری?") == "سلام، چطوری؟"


def test_quotes_become_guillemets():
    assert norm('او گفت "سلام" و رفت') == "او گفت «سلام» و رفت"


def test_ellipsis():
    assert norm("خب...") == "خب…"


def test_digits_latn():
    assert norm("سال ۱۴۰۲", digits="latn") == "سال 1402"


def test_counts_are_reported():
    result = normalize_text("يك كتاب 12")
    assert result.total > 0
    assert "chars" in result.counts
    assert result.samples
