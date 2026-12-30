# Sharp Eye

Turns any camera into a quality inspector. Show it ten photos of good products, and it finds the damaged ones, marks where the damage is and says when it cannot tell. No graphics card, no cloud. In English and Bangla.

![A bottle cap under inspection: the scratch is found, ringed and named](docs/live.webp)

## What it does

- **Learns from good ones only.** Ten to sixty photos, a few seconds of learning. Nobody has to collect faults first.
- **Finds and shows.** A verdict in about 0.03 seconds, with the damaged place ringed. A product that lies turned or shifted is laid straight first.
- **Products and surfaces.** Things with a shape, such as caps, labels and parts, and plain patterns such as cloth.
- **Does not guess.** Too dark, blurred, or something else under the camera gives "cannot say" and the reason, not a verdict.
- **Works by itself.** In the browser it watches the camera of the phone or computer and judges each product once, when it lies still. Fixed cameras use the API.
- **Learns on.** Name the damage a few times and it suggests the name. Say "it is good, learn from it" and it lets such ones pass.
- **Shows its room for error.** Before you make it stricter, you see how many good ones it would have stopped.
- **Tells others.** When one batch collects too many damaged ones, it opens an issue with a photo in the Quality Desk app, once for each batch.

![Findings waiting for a person](docs/findings.webp)

| Bangla, dark | On the phone |
|---|---|
| ![](docs/products-bangla-dark.webp) | <img src="docs/phone.webp" width="220"> |

## How well it sees

Four invented products, each taught from 24 photos: a bottle cap, a carton label, a machined plate and woven cloth. Then 800 good ones, 1,600 damaged ones and 1,300 with damage that is hardly visible. Light, position and angle change from photo to photo.

| | This app | Plain comparison with the average picture |
|---|---|---|
| Damage found | **100%** | 76.3% |
| Hardly visible damage found | **76.7%** | 43.5% |
| Good ones stopped by mistake | 0.5% | 0.1% |
| Marked at the right place | **99.9%** | |
| Named right, after eight examples of each kind | 91.7% | |

Hardly visible damage by product: plate 96.3%, cap 96.7%, label 81.3%, **cloth only 32.5%**. A faint stain drowns in the weave.

**What this does not say.** The products are drawn by a program. Real ones shine, bend and vary more, so expect lower figures, teach with many different good ones, and judge the first hundred findings yourself. The app counts its hits and false alarms on your own products and shows them. Do not let it decide alone where a missed fault could hurt somebody.

`python -m sharp_eye.evaluate` repeats the test.

## How it works

1. OpenCV lays the photo over the average of the good ones, by turning and shifting it until both fit.
2. The picture is cut into small cells. Each gets 15 numbers for colour, edges and texture.
3. From the good ones, every cell knows its usual numbers and how they vary together. The distance of a new cell from that (Mahalanobis) is its strangeness. For surfaces, where no cell has a fixed place, cells are compared with the kinds of cell the pattern consists of.
4. The limit comes from the good ones too: each is judged by an eye that has not seen it.
5. Names come from comparing the damaged cells with those that people have named.

There is no neural network. That is why ten photos are enough, why it learns in seconds on an ordinary processor, and why faint damage on cloth is beyond it.

## Try it

You need [Docker](https://www.docker.com/products/docker-desktop/).

```
git clone https://github.com/tahasinx/sharp-eye
cd sharp-eye
docker compose up --build
```

Open http://localhost:8000 after about half a minute and choose a role. The demo has a belt of its own, so no camera is needed.

Without Docker, with Python 3.12 or newer and Node 22:

```
pip install -e .
cd web && npm install && npm run build && cd ..
uvicorn --factory sharp_eye.app:create_app
```

## Run it for real

Put this in a file named `.env` next to `docker-compose.yml` and start it the same way:

```
DEMO=false
DATABASE_PASSWORD=...
ADMIN_EMAIL=you@example.com
ADMIN_PASSWORD=...
```

Browsers only allow the camera on `localhost` or over HTTPS, so put a proxy with HTTPS in front. Back up the `database` volume: photos and eyes are kept in it. For notices to Quality Desk, set `QUALITY_DESK_URL` and `QUALITY_DESK_KEY`.

## API

Make a key in the settings and send it as `Authorization: Bearer se_...`. The details are at `/api/docs`.

| | |
|---|---|
| `POST /api/v1/products/{code}/looks` | `{"data": "<Base64 photo>", "batch": "A7"}` gives the verdict, the places and the probable name |

## Tests

```
pip install -e ".[dev]"
pytest
cd web && npm test && npx playwright install chromium && npm run e2e
```

The browser test plays a film to the camera: a damaged plate slides in, lies still and has to be stopped.

## Licence

Copyright (c) 2026 Tahasin Islam. All rights reserved. See [LICENSE](LICENSE).
