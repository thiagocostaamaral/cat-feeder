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
from settings import Settings
import config
import os

app = Flask(__name__)
settings = Settings()

motor = StepperMotor(pins=config.MOTOR_PINS, mode=settings.get("motor_mode"),
                     delay=settings.get("motor_delay_ms") / 1000.0,
                     ramp=settings.get("motor_ramp_pulses"),
                     start_delay=settings.get("motor_start_delay_ms") / 1000.0)
motor2 = StepperMotor(pins=config.MOTOR2_PINS, mode=settings.get("motor_mode"),
                      delay=settings.get("motor_delay_ms") / 1000.0,
                      ramp=settings.get("motor_ramp_pulses"),
                      start_delay=settings.get("motor_start_delay_ms") / 1000.0)
camera = CameraTrigger(cooldown=60, enabled=settings.get("presence_features"))
presence = PresenceSensor(
    pin=config.PIR_PIN,
    on_detect=camera.on_detect,
    attack_s=settings.get("presence_attack_s"),
    release_s=settings.get("presence_release_s"),
    threshold=settings.get("presence_threshold")
)
scale = HX711(dt_pin=config.HX711_DT_PIN, sck_pin=config.HX711_SCK_PIN)
leds = Leds(pin=config.LED_PIN, presence=presence, enabled=settings.get("presence_features"))
weight_history = WeightLog(scale, presence)
weight_history.start()
auto_feeder = AutoFeeder(scale, motor)
auto_feeder.start()
uploader = Uploader(
    scale, presence, auto_feeder, leds,
    base_url=settings.get("server_url"),
    device_id=settings.get("device_id"),
    readings_interval=settings.get("readings_interval_s"),
    photo_interval=settings.get("photo_interval_s"),
    enabled=settings.get("upload_enabled"),
    features_enabled=settings.get("presence_features")
)
uploader.start()


def apply_settings(values):
    for stepper in (motor, motor2):
        stepper.mode = values["motor_mode"]
        stepper.delay = values["motor_delay_ms"] / 1000.0
        stepper.ramp = values["motor_ramp_pulses"]
        stepper.start_delay = values["motor_start_delay_ms"] / 1000.0
    presence.attack_s = values["presence_attack_s"]
    presence.release_s = values["presence_release_s"]
    presence.threshold = values["presence_threshold"]
    uploader.base_url = values["server_url"].rstrip("/")
    uploader.device_id = values["device_id"]
    uploader.readings_interval = values["readings_interval_s"]
    uploader.photo_interval = values["photo_interval_s"]
    uploader.enabled = values["upload_enabled"]
    uploader.features_enabled = values["presence_features"]
    camera.enabled = values["presence_features"]
    leds.enabled = values["presence_features"]

@app.post("/motor/open")
def open_motor():
    auto_feeder.stop()
    motor.rotate(settings.get("open_steps"))
    return jsonify({"status":"ok"})

@app.post("/motor/close")
def close_motor():
    auto_feeder.stop()
    motor.rotate(-settings.get("open_steps"))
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
    motor2.rotate(settings.get("open_steps"))
    return jsonify({"status":"ok"})

@app.post("/motor2/close")
def close_motor2():
    motor2.rotate(-settings.get("open_steps"))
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
    if not settings.get("presence_features") and data["on"]:
        return jsonify({"status":"error","error":"presence features are disabled in settings"}), 403
    if not leds.set(data["on"]):
        return jsonify({"status":"error","error":leds.error or "leds not available"}), 503
    return jsonify(leds.get_state())

@app.post("/leds/toggle")
def toggle_leds():
    if not settings.get("presence_features"):
        return jsonify({"status":"error","error":"presence features are disabled in settings"}), 403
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

@app.get("/settings")
def get_settings():
    return jsonify(settings.get())

@app.post("/settings")
def set_settings():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"status":"error","error":"settings must be an object"}), 400
    try:
        values = settings.update(data)
    except ValueError as exc:
        return jsonify({"status":"error","error":str(exc)}), 400
    apply_settings(values)
    return jsonify(values)

@app.get("/")
def index():
    return render_template("index.html")

app.run(host="::",port=5000,debug=False)