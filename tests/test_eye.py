"""The eye on the photos of the demo. The big test is `python -m sharp_eye.evaluate`."""

import io
import json

import cv2
import numpy as np
import pytest
from PIL import Image

from sharp_eye.demo import FOLDER, LINES
from sharp_eye.errors import RuleError
from sharp_eye.eye import SIDE, Eye, lay_over, name_for, open_picture, square


def photos(code: str, stem: str) -> dict[str, np.ndarray]:
    return {p.name: open_picture(p.read_bytes()) for p in sorted((FOLDER / code).glob(f"{stem}-*.webp"))}


@pytest.fixture(scope="module", params=[(c, s) for c, _, s in LINES], ids=[c for c, _, _ in LINES])
def line(request) -> tuple[str, Eye]:
    code, surface = request.param
    return code, Eye.learn(list(photos(code, "good").values()), surface)


def test_it_judges_every_photo_right(line):
    code, eye = line
    truth = json.loads((FOLDER / "truth.json").read_text())
    wanted = {None: "good", "dark": "unsure"}
    for stem in ("belt", "past"):
        for name, picture in photos(code, stem).items():
            look = eye.look(picture)
            assert look.verdict == wanted.get(truth[f"{code}/{name}"], "bad"), (name, look.score)


def test_an_eye_can_be_put_away_and_taken_out_again(line):
    code, eye = line
    picture = photos(code, "belt")["belt-02.webp"]
    again = Eye.unpack(eye.pack())
    assert again.look(picture).score == pytest.approx(eye.look(picture).score, rel=0.002)
    assert again.look(picture, strict=2).score == pytest.approx(2 * eye.look(picture).score, rel=0.01)


@pytest.fixture(scope="module")
def cap() -> Eye:
    return Eye.learn(list(photos("CAP-28", "good").values()), False)


def test_it_says_why_it_cannot_say(cap):
    picture = photos("CAP-28", "belt")["belt-00.webp"]
    assert cap.look((picture * 0.4).astype(np.uint8)).reason == "dark"
    assert cap.look(np.clip(picture.astype(int) * 3 + 60, 0, 255).astype(np.uint8)).reason == "bright"
    assert cap.look(cv2.GaussianBlur(picture, (0, 0), 7)).reason == "blurred"
    assert cap.look(photos("LBL-250", "belt")["belt-00.webp"]).reason == "other"
    empty = np.random.default_rng(1).normal(70, 14, picture.shape).clip(0, 255).astype(np.uint8)
    assert cap.look(empty).verdict == "unsure"


def test_it_marks_the_right_place(cap):
    picture = photos("CAP-28", "belt")["belt-00.webp"].copy()
    height, width = picture.shape[:2]
    cv2.circle(picture, (int(width * 0.62), int(height * 0.36)), width // 45, (40, 30, 20), -1)
    region = cap.look(picture).regions[0]
    assert abs(region.x + region.w / 2 - 0.62) < 0.06 and abs(region.y + region.h / 2 - 0.36) < 0.06


def test_a_turned_product_is_laid_straight(cap):
    picture = square(photos("CAP-28", "belt")["belt-00.webp"])
    turn = cv2.getRotationMatrix2D((SIDE / 2, SIDE / 2), 14, 1)
    turn[:, 2] += (12, -9)
    turned = cv2.warpAffine(picture, turn, (SIDE, SIDE), borderMode=cv2.BORDER_REPLICATE)
    _, fit, there = lay_over(turned, cap.parts["model"])
    assert fit > 0.97 and there.mean() > 0.6
    assert cap.look(turned).verdict == "good"


def test_teaching_needs_enough_that_look_alike():
    good = list(photos("CAP-28", "good").values())
    with pytest.raises(RuleError, match=r"teach\.few"):
        Eye.learn(good[:9], False)
    mixed = [p for pair in zip(good[:6], list(photos("LBL-250", "good").values())[:6], strict=True) for p in pair]
    with pytest.raises(RuleError, match=r"teach\.different"):
        Eye.learn(mixed, False)


def test_damage_gets_the_name_of_what_it_looks_like():
    known = [([10.0, 0, 0] + [0.0] * 12 + [2, 5, 0.3], "Scratch")] * 3 + [([-8.0, 4, 4] + [0.0] * 12 + [3, 1, 0.8], "Stain")] * 3
    assert name_for([9.0, 0.5, 0] + [0.0] * 12 + [2.2, 4.5, 0.3], known)[0] == "Scratch"
    assert name_for([-9.0, 3, 4] + [0.0] * 12 + [3, 1.2, 0.8], known)[0] == "Stain"
    assert name_for([1.0] * 18, known[:2]) is None


def test_files_that_are_no_picture():
    for content, code in ((b"nothing", "picture.broken"), (b"\xff\xd8\xff\xe0 no picture", "picture.broken")):
        with pytest.raises(RuleError) as e:
            open_picture(content)
        assert e.value.code == code
    gif = io.BytesIO()
    Image.new("RGB", (9, 9)).save(gif, "GIF")
    with pytest.raises(RuleError) as e:
        open_picture(gif.getvalue())
    assert e.value.code == "picture.type"
