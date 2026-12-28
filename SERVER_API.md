# Cat Feeder → Server Push API

The Raspberry Pi pushes data **to** the server. The server never polls the Pi. There is no
authentication; both endpoints are plain HTTP POST on the LAN.

- **Base URL:** `http://192.168.15.28:8088`
- **Device id:** `cat-feeder` (sent in the `X-Device-Id` header and in the body)
- **Transport:** HTTP/1.1, 5 s client timeout per request, no retries, no queue — if the
  server is down that sample is lost and the next one arrives on the next interval.
- **Common headers on both endpoints**

  | Header | Value |
  |---|---|
  | `User-Agent` | `cat-feeder` |
  | `X-Device-Id` | device id, e.g. `cat-feeder` |
  | `Content-Type` | see each endpoint |

Any **2xx** response is treated as success; the body is ignored. Anything else (4xx/5xx,
connection error, timeout) is counted as a failure on the Pi and logged in `GET /uploader`.

---

## 1. `POST /api/v1/readings`

**When:** immediately at Pi start-up, then every **60 s** (`READINGS_INTERVAL_S` in
`config.py`).

**Request:** `Content-Type: application/json`, one JSON object per request.

### Example

```json
{
  "device": "cat-feeder",
  "timestamp": 1700000060.412,
  "uptime": "3d 4h 12m",
  "cpu_percent": 12.5,
  "ram": {"total_mb": 924, "used_mb": 410, "percent": 44.4},
  "temperature_c": 48.3,
  "presence": false,
  "presence_raw": false,
  "presence_level": 0.0,
  "weight": {"grams": 32.4, "raw": -126144, "calibrated": true, "stable": true, "error": null},
  "auto_feeding": {
    "enabled": true,
    "state": "idle",
    "message": "32.4 g",
    "grams_per_step": 0.0812,
    "low_g": 10.0,
    "target_g": 40.0,
    "last_refill": {"t": 1700000010.5, "before": 8.9, "after": 39.6, "steps": 380, "cycles": 3, "result": "ok"}
  },
  "leds": {"on": false, "mode": "auto"}
}
```

### Fields

| Field | Type | Meaning / units |
|---|---|---|
| `device` | string | Device id. Always present. Same value as `X-Device-Id`. |
| `timestamp` | number | Unix epoch seconds (UTC), float with 3 decimals, from the Pi's clock. |
| `uptime` | string | Pi uptime, formatted `"<d>d <h>h <m>m"`. |
| `cpu_percent` | number | CPU usage over a 100 ms sample, 0–100. |
| `ram` | object | `total_mb`, `used_mb` (integers, MB) and `percent` (0–100). |
| `temperature_c` | number \| null | SoC temperature in °C (null if the thermal zone cannot be read). |
| `presence` | boolean | **Filtered (effective) presence** — the value the LED and photo trigger use. Rises ~2 s after motion starts, clears ~6 s after it stops (3 s attack / 10 s release, threshold 0.5). |
| `presence_raw` | boolean | Instantaneous PIR state at the moment of the reading (1 Hz sample, no filter). |
| `presence_level` | number | Filtered presence strength, 0.0–1.0 (slew-limited: +1/3 per second while motion, −1/10 per second while idle). |
| `weight.grams` | number \| null | Food weight in grams. **`null` when the scale is not calibrated** — handle it. |
| `weight.raw` | integer | Last raw 24-bit HX711 sample (signed). |
| `weight.calibrated` | boolean | `false` means fewer than 2 calibration points → `grams` is null. |
| `weight.stable` | boolean | Last 8 grams samples within 2 g. |
| `weight.error` | string \| null | Human-readable HX711/scale error, `null` when healthy. |
| `auto_feeding.enabled` | boolean | Auto-refill controller on/off. |
| `auto_feeding.state` | string | One of `idle`, `waiting`, `dosing`, `settling`, `fault`, `off`. |
| `auto_feeding.message` | string | Short human-readable status (e.g. `"cooldown 240s"`). |
| `auto_feeding.grams_per_step` | number | Learned dispenser yield, g per step. |
| `auto_feeding.low_g` / `target_g` | number | Refill-below and fill-to thresholds, grams. |
| `auto_feeding.last_refill` | object \| null | Last refill attempt: `t` (epoch), `before`/`after` (grams), `steps`, `cycles`, `result` (`ok`, `stopped`, `max cycles`, `nothing dispensed (hopper empty?)`, …). `null` until the first one. |
| `leds.on` | boolean | LED channel state. |
| `leds.mode` | string | `"auto"` (follows the PIR) or `"manual"` (a button override is active). A presence edge clears the override. |

The structure is stable: fields may be `null`, but the keys above are always present.

---

## 2. `POST /api/v1/photos`

**When:** only while `presence` is true, at most one photo every **5 s**
(`PHOTO_INTERVAL_S`). Nothing is sent when presence is false.

**Request:** `Content-Type: multipart/form-data`. Parts:

| Part name | Type | Meaning |
|---|---|---|
| `device` | text field | Device id |
| `timestamp` | text field | Unix epoch seconds, e.g. `1700000130.512` |
| `weight_g` | text field | Current weight in grams, **empty string when not calibrated** |
| `presence` | text field | `"true"` / `"false"` — the filtered presence (same value as `presence` in readings) |
| `photo` | file field | JPEG, `Content-Type: image/jpeg`, 640×480, filename `photo_YYYYMMDD_HHMMSS.jpg` |

Example with `curl` (what the Pi does, minus the boundary):

```
POST /api/v1/photos
Content-Type: multipart/form-data; boundary=----catfeeder<hex>

--boundary
Content-Disposition: form-data; name="device"

cat-feeder
--boundary
Content-Disposition: form-data; name="timestamp"

1700000130.512
--boundary
Content-Disposition: form-data; name="weight_g"

32.4
--boundary
Content-Disposition: form-data; name="presence"

true
--boundary
Content-Disposition: form-data; name="photo"; filename="photo_20231114_221530.jpg"
Content-Type: image/jpeg

<binary JPEG bytes>
--boundary--
```

Photo bytes are a fresh capture from `rpicam-still` at 640×480 and are **not stored** on the
Pi (the Pi's own Photos tab keeps its separate, slower local capture).

---

## Behaviour notes for the server implementation

- **One object per request**, no batching, no compression, no chunking.
- **No auth, no API key, no signature.** Keep the endpoint reachable from the LAN.
- **Dedupe** on `(device, timestamp)` if you care about repeats; the Pi does not retry, so
  duplicates are not expected anyway.
- **Server clock is not used** — trust the `timestamp` from the Pi.
- **Timestamps** are Unix epoch seconds as floats; some fields are text in the multipart case.
- **Presence is 1 Hz** in the Pi's own logic and **filtered** (3 s attack, 10 s release, 0.5 threshold) before it is sent as `presence`; the raw sample is `presence_raw`. The photo cadence is capped at 5 s regardless.
- **Uncalibrated scale:** `weight.grams` is null and the photo's `weight_g` field is an empty
  string. Do not assume a number.
- **Error visibility:** the Pi keeps its own counters at `GET /uploader` on
  `http://<pi>:5000/uploader` (`readings_sent`, `photos_sent`, `failures`, `last_error`).

## Suggested server handling

- Return `201` or `200` quickly (< 1 s); persist asynchronously.
- For readings, `INSERT` one row per object, keyed by `(device, timestamp)`.
- For photos, accept the multipart, store the JPEG (e.g. `photos/<device>/<timestamp>.jpg`),
  and store the text fields as columns.
- Respond `4xx` for malformed bodies so the Pi counts a failure.

## Reference receiver (for validating the contract)

```python
from flask import Flask, request, jsonify

app = Flask(__name__)

@app.post("/api/v1/readings")
def readings():
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or "timestamp" not in data:
        return jsonify({"error": "bad body"}), 400
    # persist data
    return jsonify({"ok": True}), 201

@app.post("/api/v1/photos")
def photos():
    if "photo" not in request.files:
        return jsonify({"error": "photo part missing"}), 400
    image = request.files["photo"]
    meta = {
        "device": request.form.get("device"),
        "timestamp": request.form.get("timestamp"),
        "weight_g": request.form.get("weight_g"),
        "presence": request.form.get("presence"),
    }
    # persist image.read() + meta
    return jsonify({"ok": True, "meta": meta}), 201

app.run(host="0.0.0.0", port=8088)
```
