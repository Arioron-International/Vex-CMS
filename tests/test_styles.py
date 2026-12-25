"""Turning style settings into CSS."""

import re

import pytest

from app.cms.render import element_css


@pytest.fixture
def css(app):
    def made(key="box", **style):
        with app.test_request_context():
            return element_css({"id": "t-1", "type": "el_text", "styles": {key: style}})
    return made


def test_tablets_phones_and_the_pointer_each_get_their_own(css):
    out = css("text", color="red", t_color="green", m_color="blue", h_color="black")
    order = [out.index(part) for part in ("{color:red", "@media (max-width:1024px){", "@media (max-width:640px){", "@media (hover:hover){")]
    assert order == sorted(order), "later ones win"
    assert ".k-text:hover{color:black!important;}" in out and ".k-text:focus-visible{color:black" in out and "transition:" in out
    assert "transition" not in css(color="red")


def test_hiding_on_tablets_leaves_phones_alone(css):
    assert css(t_hide=True) == '@media (min-width:641px) and (max-width:1024px){:is([data-b="t-1"],[data-c="t-1"]){display:none!important;}}'
    assert "max-width:640px" in css(m_hide=True)


def test_borders(css):
    assert "border-style:solid!important;border-color:var(--line)!important;border-width:2px!important" in css(bw=2)
    assert "border-width:0px 0px 3px 0px" in css(bw=3, bside="bottom", bs="dashed") and "border-style:dashed" in css(bw=3, bs="dashed")
    assert "border" not in css(bc="red"), "nothing to colour yet"
    # Only the width differs on a phone; the colour comes along.
    assert re.search(r"max-width:640px\)\{.*border-color:red!important;border-width:1px", css(bw=4, bc="red", m_bw=1))
    assert re.search(r":hover\{.*border-color:blue!important;border-width:4px", css(bw=4, bc="red", h_bc="blue"))


def test_shadows_and_backgrounds(css):
    assert "box-shadow:0px 6px 20px 0px rgba(0,0,0,.18)" in css(sh="medium") and "box-shadow:none" in css(sh="none")
    assert "box-shadow:3px 8px 0px 0px red" in css(sh="own", shx=3, shb=0, shc="red")
    assert "linear-gradient(90deg,red,blue)" in css(bg="red", bg2="blue", bga=90) and "{background:red!" in css(bg="red")


def test_one_side_wins_over_all_sides(css):
    out = css(pl=40, pad=10)
    assert out.index("padding:10px") < out.index("padding-left:40px")


def test_position_leaves_the_fade_in_alone(css):
    out = css(rot=10, sc=105, lift=-4, z=3, place="center")
    for part in ("rotate:10deg", "scale:105%", "translate:0 -4px", "z-index:3", "margin-left:auto!important;margin-right:auto!important"):
        assert part in out
    assert "transform:" not in out


def test_big_type_still_fits_a_phone(css):
    assert "clamp(" in css(size=90) and "clamp(" in css(t_size=80) and "clamp(" not in css(size=90, m_size=30)


@pytest.mark.parametrize("bad", ["red;}body{display:none", "</style><script>", {"a": 1}, ["x"], "url(javascript:alert(1))", None, ""])
def test_nothing_else_gets_in(css, bad):
    names = ("bg", "bg2", "bga", "bw", "bs", "bc", "bside", "sh", "shc", "shx", "place", "rot", "sc", "lift", "z", "mh", "pt", "nonsense")
    out = css(**{pre + n: bad for pre in ("", "t_", "m_", "h_") for n in names}) + css(bw=1, bc=bad, sh="own", shc=bad, bs=bad, bside=bad)
    assert "body" not in out and "script" not in out and "<" not in out and out.count("{") == out.count("}")
