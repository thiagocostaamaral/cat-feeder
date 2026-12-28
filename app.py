from flask import Flask, jsonify, render_template, request, send_from_directory
from motor import StepperMotor
from presence import PresenceSensor
from system import get_stats
from camera import CameraTrigger, list_photos, delete_photo, PHOTOS_DIR
from scale import HX711
from weightlog import WeightLog
from auto_feeder import AutoFeeder
from leds import Leds
from uploader import Uploader
import config
import os

app = Flask(__name__)
motor = StepperMotor(pins=config.MOTOR_PINS)
motor2 = StepperMotor(pins=config.MOTOR2_PINS)
camera = CameraTrigger(cooldown=60)
presence = PresenceSensor(
    pin=config.PIR_PIN,
    on_detect=camera.on_detect,
    attack_s=config.PRESENCE_ATTACK_S,
    release_s=config.PRESENCE_RELEASE_S,
    threshold=config.PRESENCE_THRESHOLD
)
scale = HX711(dt_pin=config.HX711_DT_PIN, sck_pin=config.HX711_SCK_PIN)
leds = Leds(pin=config.LED_PIN, presence=presence)
weight_history = WeightLog(scale, presence)
weight_history.start()
auto_feeder = AutoFeeder(scale, motor)
auto_feeder.start()
uploader = Uploader(
    scale, presence, auto_feeder, leds,
    base_url=config.SERVER_URL,
    device_id=config.DEVICE_ID,
    readings_interval=config.READINGS_INTERVAL_S,
    photo_interval=config.PHOTO_INTERVAL_S,
    enabled=config.UPLOAD_ENABLED
)
uploader.start()

@app.post("/motor/open")
def open_motor():
    auto_feeder.stop()
    motor.rotate(512)
    return jsonify({"status":"ok"})

@app.post("/motor/close")
def close_motor():
    auto_feeder.stop()
    motor.rotate(-512)
    return jsonify({"status":"ok"})

@app.post("/motor/rotate")
def rotate_motor():
    auto_feeder.stop()
    data = request.get_json()
    rotation = int(data["rotation"])
    motor.rotate(rotation)
    return jsonify({"status":"ok","rotation":rotation})

@app.post("/motor2/open")
def open_motor2():
    motor2.rotate(512)
    return jsonify({"status":"ok"})

@app.post("/motor2/close")
def close_motor2():
    motor2.rotate(-512)
    return jsonify({"status":"ok"})

@app.post("/motor2/rotate")
def rotate_motor2():
    data = request.get_json()
    rotation = int(data["rotation"])
    motor2.rotate(rotation)
    return jsonify({"status":"ok","rotation":rotation})

@app.get("/weight")
def get_weight():
    return jsonify(scale.get_state())

@app.post("/weight/tare")
def tare_weight():
    raw = scale.tare()
    if raw is None:
        return jsonify({"status":"error","error":"no reading, check the load cell"}), 503
    return jsonify({"status":"ok","raw":raw})

@app.post("/weight/capture")
def capture_weight():
    reading = scale.capture()
    if reading is None:
        return jsonify({"status":"error","error":"no reading, check the load cell"}), 503
    return jsonify(reading)

@app.post("/calibration")
def save_calibration():
    data = request.get_json(silent=True) or {}
    points = data.get("points")
    if not isinstance(points, list):
        return jsonify({"status":"error","error":"points must be a list"}), 400
    try:
        scale.set_points(points)
    except (KeyError, TypeError, ValueError) as exc:
        return jsonify({"status":"error","error":str(exc)}), 400
    return jsonify(scale.get_state())

@app.get("/configure")
def configure():
    return render_template("configure.html")

@app.post("/weight/reset")
def reset_weight():
    if not scale.reset():
        return jsonify({"status":"error","error":"scale not available"}), 503
    return jsonify({"status":"ok"})

@app.get("/weight/history")
def get_weight_history():
    return jsonify({
        "samples": weight_history.get_all(),
        "count": weight_history.count(),
        "idle_interval": weight_history.idle_interval(),
        "presence_interval": weight_history.presence_interval,
        "presence": bool(presence.current)
    })

@app.delete("/weight/history")
def clear_weight_history():
    weight_history.clear()
    return jsonify({"status":"ok"})

@app.get("/presence")
def get_presence():
    return jsonify(presence.get_state())

@app.get("/status")
def get_status():
    return jsonify(get_stats())

@app.get("/auto")
def get_auto():
    return jsonify(auto_feeder.get_state())

@app.post("/auto")
def set_auto():
    data = request.get_json(silent=True) or {}
    try:
        auto_feeder.set_config(data)
    except (ValueError, TypeError) as exc:
        return jsonify({"status":"error","error":str(exc)}), 400
    return jsonify(auto_feeder.get_state())

@app.post("/auto/dose")
def dose_auto():
    auto_feeder.dose_once()
    return jsonify({"status":"ok"})

@app.post("/auto/stop")
def stop_auto():
    auto_feeder.stop()
    return jsonify({"status":"ok"})

@app.get("/leds")
def get_leds():
    return jsonify(leds.get_state())

@app.get("/uploader")
def get_uploader():
    return jsonify(uploader.get_state())

@app.post("/leds")
def set_leds():
    data = request.get_json(silent=True) or {}
    if "on" not in data:
        return jsonify({"status":"error","error":"on required"}), 400
    if not leds.set(data["on"]):
        return jsonify({"status":"error","error":leds.error or "leds not available"}), 503
    return jsonify(leds.get_state())

@app.post("/leds/toggle")
def toggle_leds():
    if not leds.toggle():
        return jsonify({"status":"error","error":leds.error or "leds not available"}), 503
    return jsonify(leds.get_state())

@app.get("/photos")
def get_photos():
    return jsonify(list_photos())

@app.get("/photos/<name>")
def serve_photo(name):
    return send_from_directory(PHOTOS_DIR, name)

@app.delete("/photos/<name>")
def remove_photo(name):
    delete_photo(name)
    return jsonify({"status":"ok"})

@app.get("/")
def index():
    return render_template("index.html")

app.run(host="::",port=5000,debug=False)