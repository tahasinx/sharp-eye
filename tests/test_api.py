import base64
import json

import httpx
import pytest

from sharp_eye import demo


def photo(name: str) -> dict:
    return {"data": base64.b64encode((demo.FOLDER / name).read_bytes()).decode()}


def code(reply) -> str:
    return reply.json()["code"]


def test_doors(web):
    nobody = web()
    assert nobody.get("/health").json() == "ok"
    for path in ("products", "looks", "report", "model", "names", "samples/CAP-28", "looks/1/picture", "photos/1"):
        assert nobody.get(f"/api/{path}").status_code == 401, path
    viewer = web("viewer")
    assert viewer.get("/api/products").json()[0]["code"] == "CAP-28"
    for method, path in (
        ("POST", "products"),
        ("PUT", "products/1"),
        ("POST", "products/1/looks"),
        ("POST", "products/1/teach"),
        ("POST", "looks/1/truth"),
        ("DELETE", "photos/1"),
        ("GET", "users"),
    ):
        assert viewer.request(method, f"/api/{path}", json={}).status_code == 403, path
    assert nobody.post("/api/v1/products/CAP-28/looks", json=photo("CAP-28/belt-00.webp")).status_code == 401
    assert nobody.post("/api/auth/login", content=b"{}", headers={"content-type": "text/plain"}).status_code == 415


def test_teach_a_new_product_and_use_it(web):
    inspector = web("inspector")
    new = {"code": "tst-1", "name": "Carton label", "surface": False}
    number = inspector.post("/api/products", json=new).json()
    assert code(inspector.post("/api/products", json=new)) == "product.taken"
    assert code(inspector.post("/api/products", json={**new, "code": "a/b"})) == "product.codeLetters"
    assert code(inspector.post(f"/api/products/{number}/looks", json=photo("LBL-250/belt-00.webp"))) == "look.untaught"
    ids = [inspector.post(f"/api/products/{number}/photos", json=photo(f"LBL-250/good-{i:02}.webp")).json() for i in range(9)]
    assert code(inspector.post(f"/api/products/{number}/teach", json={})) == "teach.few"
    for i in range(9, 16):
        inspector.post(f"/api/products/{number}/photos", json=photo(f"LBL-250/good-{i:02}.webp"))
    assert inspector.request("DELETE", f"/api/photos/{ids[0]}", json={}).status_code == 204
    assert inspector.post(f"/api/products/{number}/teach", json={}).status_code == 204
    row = inspector.get(f"/api/products/{number}").json()
    assert row["taughtWith"] == 15 and len(row["own"]) == 15 and max(row["own"]) < 1
    good = inspector.post(f"/api/products/{number}/looks", json=photo("LBL-250/belt-00.webp")).json()
    bad = inspector.post(f"/api/products/{number}/looks", json={**photo("LBL-250/belt-02.webp"), "batch": "A7"}).json()
    dark = inspector.post(f"/api/products/{number}/looks", json=photo("LBL-250/belt-09.webp")).json()
    assert (good["verdict"], bad["verdict"], dark["verdict"], dark["reason"]) == ("good", "bad", "unsure", "dark")
    assert bad["regions"] and "looks" not in bad["regions"][0]
    assert inspector.get(f"/api/looks/{bad['id']}/heat").headers["content-type"] == "image/png"
    assert inspector.get(f"/api/looks/{good['id']}/heat").status_code == 404
    # Another way of looking needs another lesson.
    inspector.put(f"/api/products/{number}", json={**new, "surface": True})
    assert inspector.get(f"/api/products/{number}").json()["taughtAt"] is None
    inspector.put(f"/api/products/{number}", json={**new, "active": False})
    assert code(inspector.post(f"/api/products/{number}/looks", json=photo("LBL-250/belt-00.webp"))) == "product.off"


def test_strictness_moves_the_limit(web):
    inspector = web("inspector")
    picture = photo("CAP-28/belt-00.webp")
    normal = inspector.post("/api/products/1/looks", json=picture).json()
    inspector.put("/api/products/1", json={"code": "CAP-28", "name": "Cap", "strict": 2})
    strict = inspector.post("/api/products/1/looks", json=picture).json()
    assert normal["verdict"] == "good" and strict["score"] == pytest.approx(2 * normal["score"], rel=0.01)
    assert strict["verdict"] == "bad"


def test_people_have_the_last_word_and_it_learns(web):
    inspector = web("inspector")
    before = inspector.get("/api/report?product=1").json()["judged"]
    seen = inspector.post("/api/products/1/looks", json=photo("CAP-28/belt-02.webp")).json()
    assert seen["guess"] == "Scratch"
    assert inspector.post(f"/api/looks/{seen['id']}/truth", json={"truth": "bad", "name": " Deep scratch "}).status_code == 204
    after = inspector.get("/api/report?product=1").json()
    assert after["judged"]["right"] == before["right"] + 1
    assert "Deep scratch" in inspector.get("/api/names").json()
    row = inspector.get("/api/looks?product=1").json()[0]
    assert (row["truth"], row["name"], row["judgedBy"]) == ("bad", "Deep scratch", "Sadia Khan")
    # Told that this was fine, it is taught again with one more good one.
    was = inspector.get("/api/products/1").json()
    assert inspector.post(f"/api/looks/{seen['id']}/truth", json={"truth": "good", "learn": True}).status_code == 204
    now = inspector.get("/api/products/1").json()
    assert now["taughtWith"] == was["taughtWith"] + 1 and now["taughtAt"] > was["taughtAt"]
    assert inspector.get("/api/report?product=1").json()["judged"]["falseAlarms"] == before["falseAlarms"] + 1


def test_lists(web):
    viewer = web("viewer")
    rows = viewer.get("/api/looks").json()
    assert len(rows) == 60 and rows == sorted(rows, key=lambda r: -r["id"])
    older = viewer.get(f"/api/looks?before={rows[-1]['id']}").json()
    assert older and older[0]["id"] < rows[-1]["id"]
    assert {r["verdict"] for r in viewer.get("/api/looks?verdict=bad").json()} == {"bad"}
    assert all(r["truth"] is None for r in viewer.get("/api/looks?open=true").json())
    report = viewer.get("/api/report?days=7").json()
    assert len(report["days"]) >= 7 and report["batches"]
    assert viewer.get("/api/samples/CAP-28/..%2f..%2fdemo.py").status_code == 404
    assert viewer.get("/api/samples/CAP-28/belt-00.webp").status_code == 200


def test_quality_desk_hears_of_a_bad_batch_once(web):
    inspector = web("inspector")
    for name in ("belt-02", "belt-04", "belt-07", "belt-11"):
        inspector.post("/api/products/1/looks", json={**photo(f"CAP-28/{name}.webp"), "batch": "B-9"})
    heard = []

    def answer(request: httpx.Request) -> httpx.Response:
        heard.append(request)
        return httpx.Response(503) if len(heard) == 1 else httpx.Response(200, json=57)

    messenger = inspector.app.state.messenger
    # Quality Desk is down at first. Nothing is lost.
    assert messenger.round(httpx.Client(transport=httpx.MockTransport(answer))) == 0
    assert messenger.round(httpx.Client(transport=httpx.MockTransport(answer))) == 1
    assert messenger.round(httpx.Client(transport=httpx.MockTransport(answer))) == 0
    assert len(heard) == 2
    assert str(heard[1].url) == "http://quality.test/api/v1/issues" and heard[1].headers["authorization"] == "Bearer qd_secret"
    sent = json.loads(heard[1].content)
    assert sent["title"] == "Bottle cap 28 mm: 3 of the last 3 damaged in batch B-9"
    assert (sent["product"], sent["quantity"], sent["severity"]) == ("CAP-28 B-9", 3, "major")
    assert base64.b64decode(sent["photo"]["data"])[:2] == b"\xff\xd8"
    notice = inspector.get("/api/report").json()["notices"][0]
    assert (notice["batch"], notice["sent"], notice["number"]) == ("B-9", True, 57)


def test_a_camera_with_a_key(web):
    inspector = web("inspector")
    made = inspector.post("/api/keys", json={"name": "Camera 2"}).json()
    camera, head = web(), {"Authorization": f"Bearer {made['secret']}"}
    seen = camera.post("/api/v1/products/cap-28/looks", json={**photo("CAP-28/belt-04.webp"), "batch": "Z"}, headers=head).json()
    assert (
        seen["verdict"] == "bad"
        and seen["name"] in {None, *demo.NAMES.values()}
        and set(seen["regions"][0]) == {"x", "y", "w", "h", "score"}
    )
    assert inspector.get("/api/looks").json()[0]["by"] == "Camera 2"
    assert code(camera.post("/api/v1/products/none/looks", json=photo("CAP-28/belt-04.webp"), headers=head)) == "notFound.product"
    inspector.post(f"/api/keys/{made['id']}/revoke", json={})
    assert camera.post("/api/v1/products/cap-28/looks", json=photo("CAP-28/belt-04.webp"), headers=head).status_code == 401


@pytest.mark.parametrize(
    ("data", "expected"), [("!!", "picture.broken"), ("", "picture.broken"), (base64.b64encode(b"hello").decode(), "picture.broken")]
)
def test_pictures_that_are_refused(web, data, expected):
    assert code(web("inspector").post("/api/products/1/looks", json={"data": data})) == expected
