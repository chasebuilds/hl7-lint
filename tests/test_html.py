import re
from html.parser import HTMLParser

import pytest
from helpers import clean, run

from hl7_lint.html_report import hbar, stacked, to_html, viewer_key
from hl7_lint.rules import RULES


@pytest.fixture(scope="module")
def page(demo_an):
    return to_html(demo_an)


def test_is_self_contained(page):
    assert not re.search(r"(src|href)=\"https?:", page) and "@import" not in page
    assert "<script src" not in page and "<link" not in page


@pytest.mark.parametrize("tab", ["overview", "types", "rules", "viewer", "observations"])
def test_every_tab_has_a_section_and_a_link(page, tab):
    assert f'<section id="{tab}"' in page and f'href="#{tab}"' in page


def test_has_inline_svg_charts(page):
    assert page.count("<svg") >= 5 and 'role="img"' in page


def test_theme_support(page):
    assert "prefers-color-scheme:dark" in page and 'data-theme=dark' in page
    assert "backdrop-filter" in page and 'id="theme"' in page


def test_is_well_formed_enough(page):
    class P(HTMLParser):
        def __init__(self):
            super().__init__()
            self.stack = []

        def handle_starttag(self, tag, attrs):
            if tag not in ("meta", "br", "link", "rect", "line", "path", "circle", "text", "title"):
                self.stack.append(tag)

        def handle_endtag(self, tag):
            if tag in ("text", "title", "rect", "line", "path", "circle"):
                return
            assert self.stack and self.stack.pop() == tag

    p = P()
    p.feed(page)
    assert p.stack == []


def test_viewer_marks_the_bad_field(page, demo_an):
    assert viewer_key(demo_an) is not None
    assert 'class="fld bad"' in page and "HL011" in page
    section = page.split('<section id="viewer"')[1].split("</section>")[0]
    assert "not a valid NM" in section and "OBX" in section and "PID" in section


def test_viewer_falls_back_to_first_flagged_message():
    lines = clean()
    lines[2] = lines[2].replace("19800214", "bad")
    an = run(lines)
    assert viewer_key(an) == ("t.hl7", 1)
    assert 'class="fld bad"' in to_html(an)


def test_clean_input_has_an_empty_viewer():
    an = run(clean())
    assert viewer_key(an) is None and "No flagged message" in to_html(an)


def test_every_rule_listed(page):
    for r in RULES:
        assert f"<td class=\"\">{r}</td>" in page


def test_filter_buttons_cover_fired_rules(page):
    assert page.count('data-k="HL0') == 17


def test_html_escapes_message_text():
    lines = clean()
    lines[2] = lines[2].replace("ALPHA", "<b>X</b>").replace("19800214", "bad")
    out = to_html(run(lines))
    assert "<b>X</b>" not in out and "&lt;b&gt;X&lt;/b&gt;" in out


def test_no_em_dash_in_page(page):
    assert chr(0x2014) not in page


def test_hbar_handles_empty_and_zero():
    assert "Nothing" in hbar([], "x") and "Nothing" in hbar([("a", 0, 1)], "x")
    assert "Nothing" in stacked([], "x")


def test_hbar_scales_to_the_largest_bar():
    svg = hbar([("a", 10, 1), ("b", 5, 2)], "t")
    widths = [float(w) for w in re.findall(r'width="([\d.]+)" height', svg)]
    assert widths[0] == pytest.approx(2 * widths[1], rel=0.01)


def test_report_is_deterministic(demo_an):
    assert to_html(demo_an) == to_html(demo_an)


def test_every_header_cell_has_col_scope(page):
    cells = page.count("<th ") + page.count("<th>")
    assert cells and cells == page.count('<th scope="col"')


def test_every_chart_sits_in_its_own_horizontal_scroller(page):
    assert page.count("<svg") == page.count('<div class="chart"><svg')
    assert ".chart{overflow-x:auto}.chart svg{min-width:640px" in page


def test_viewer_severity_is_not_colour_only(page):
    section = page.split('<section id="viewer"')[1].split("</section>")[0]
    assert ', error">' in section and "solid outline for an error, dashed for a warning" in section


def test_numeric_result_chart_has_a_text_table(page):
    section = page.split('<section id="observations"')[1].split("</section>")[0]
    assert '<th scope="col" class="">Test</th>' in section and ">Creatinine</td>" in section


def test_envelope_findings_have_their_own_tile(page, demo_an):
    t = demo_an.totals
    assert t["in_messages"] + t["envelope"] == t["issues"]
    assert f'Envelope findings</div><div class="v">{t["envelope"]}<' in page


def test_observation_tab_counts(page, demo_an):
    assert "numeric results" in page and "flagged low or high" in page


def test_long_bar_labels_get_room():
    svg = hbar([("(unusable delimiters)", 2, 1), ("ADT^A01", 5, 1)], "t")
    x = float(re.search(r'<rect class="bar b1" x="([\d.]+)"', svg).group(1))
    assert x >= 6 * len("(unusable delimiters)")
