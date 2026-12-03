from flask import Flask, request, render_template
from flask_cors import CORS
import json
import wda
import tidevice
import time
import os
import subprocess
from logzero import logger

app = Flask(__name__, template_folder='static')
CORS(app, supports_credentials=True, resources={r"/*": {"origins": "*"}}, send_wildcard=True)

path = os.path.dirname(os.path.abspath(__file__))
device = None
client = None


def _get_device():
    global device
    if device is None:
        device = tidevice.Device()
    return device


def _get_client():
    global client
    if client is None:
        client = connect_device()
    return client


def _parse_form_data():
    return json.loads(request.form.get('data'))


def _get_bundle_id():
    for info in _get_device().installation.iter_installed():
        if info.get('CFBundleDisplayName') == 'WebDriverAgentRunner-Runner':
            return info['CFBundleIdentifier']
    raise Exception('No Bundle!!!!')


def connect_device():
    bundle_id = _get_bundle_id()
    return wda.USBClient(wda_bundle_id=bundle_id)


@app.route('/')
def index():
    return render_template('index.html')


@app.route('/remote', methods=['POST'])
def remote():
    data = _parse_form_data()
    raw_port = data['text']
    if isinstance(raw_port, bool):
        return ("invalid port", 400)
    try:
        port = int(str(raw_port).strip())
    except (TypeError, ValueError):
        return ("invalid port", 400)
    if not 1 <= port <= 65535:
        return ("invalid port", 400)

    logger.info('remote to: {}'.format(port))
    subprocess.Popen(['tidevice', 'relay', str(port), '9100'], stdout=subprocess.DEVNULL)
    return "remote screen"


@app.route('/click', methods=['POST'])
def click():
    data = _parse_form_data()
    disX = float(data['disX'])
    disY = float(data['disY'])
    _get_client().click(disX, disY)
    logger.info('click: ({}, {})'.format(disX, disY))
    return "click it"


@app.route('/drag', methods=['POST'])
def drag():
    data = _parse_form_data()
    disX = float(data['disX'])
    disY = float(data['disY'])
    toX = float(data['toX'])
    toY = float(data['toY'])
    _get_client().swipe(x1=disX, y1=disY, x2=toX, y2=toY, duration=0)
    logger.info('drag: ({}, {}) and drag to: ({}, {})'.format(disX, disY, toX, toY))
    return "click and drag it"


@app.route('/home', methods=['POST'])
def home():
    _get_device().instruments.app_launch('com.apple.springboard')
    _get_client().orientation = 'PORTRAIT'
    logger.info('Back to home')
    return "click home button"


@app.route('/backspace', methods=['POST'])
def backspace():
    _get_client().send_keys('\b')
    logger.info('Click backspace')
    return "click backspace"


@app.route('/enter', methods=['POST'])
def enter():
    _get_client().send_keys('\n')
    logger.info('Click enter')
    return "click enter"


@app.route('/lock', methods=['POST'])
def lock():
    _get_client().lock()
    logger.info('Press lock button to lock/unlock')
    return "press lock button"


@app.route('/screenshot', methods=['POST'])
def screenshot():
    screenshot_name = time.strftime("%Y-%m-%d-%H-%M-%S", time.localtime())
    screenshot_dir = os.path.join(path, 'screenshot')
    os.makedirs(screenshot_dir, exist_ok=True)
    _get_device().screenshot().convert("RGB").save(
        os.path.join(screenshot_dir, f'{screenshot_name}.png')
    )
    logger.info('Press screenshot button to screenshot')
    return "press screenshot button"


@app.route('/rotation', methods=['POST'])
def rotation():
    wda_client = _get_client()
    if wda_client.orientation == 'PORTRAIT':
        wda_client.orientation = 'LANDSCAPE'
    else:
        wda_client.orientation = 'PORTRAIT'
    logger.info('Switch orientation')
    return "switch orientation"


@app.route('/reboot', methods=['POST'])
def reboot():
    _get_device().reboot()
    logger.info('Press reboot button to reboot')
    return "press reboot button"


@app.route('/send', methods=['POST'])
def send():
    data = _parse_form_data()
    content = data['text']
    _get_client().send_keys(content)
    logger.info('send text content: {}'.format(content))
    return "send text"


if __name__ == '__main__':
    _get_device()
    _get_client()
    debug_enabled = os.environ.get('FLASK_DEBUG', '').lower() in ('1', 'true')
    app.run(debug=debug_enabled)
