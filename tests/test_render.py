import numpy as np
import pytest

from vtf.make_dataset import build
from vtf.render import STYLES, RenderConfig, pair_seed, render_clean, render_task


@pytest.fixture(scope="module")
def pair():
    tasks, _ = build([0.5], per_cell=1, seed=9)
    first = tasks[0].pair_id
    return [t for t in tasks if t.pair_id == first]


@pytest.mark.parametrize("style", STYLES)
def test_every_style_renders(pair, style):
    base = pair[0]
    img = render_task(base, RenderConfig(style=style, severity=0.6, clutter=0.5, seed=1, px_per_m=20))
    assert img.mode == "RGB"
    assert img.width > 400 and img.height > 250


def test_same_seed_gives_identical_pixels(pair):
    cfg = RenderConfig(style="photo", severity=0.7, seed=5, px_per_m=20)
    a = np.asarray(render_task(pair[0], cfg))
    b = np.asarray(render_task(pair[0], cfg))
    assert np.array_equal(a, b)


def test_twin_differs_from_base_but_keeps_framing(pair):
    base, twin = pair
    cfg = RenderConfig(style="scan", severity=0.4, seed=pair_seed(base.pair_id), px_per_m=20)
    a, b = render_task(base, cfg), render_task(twin, cfg)
    assert a.size == b.size
    assert not np.array_equal(np.asarray(a), np.asarray(b))


def test_clean_render_is_pure_white_background(pair):
    img = np.asarray(render_clean(pair[0].spec, px_per_m=20))
    assert tuple(img[0, 0]) == (255, 255, 255)
