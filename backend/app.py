# backend/app.py
"""The HTTP and Socket.IO server around one Session (session.py), which holds all the behaviour."""
import logging
import os
import threading

from flask import Flask, jsonify, request
from flask_cors import CORS
from flask_socketio import SocketIO
from werkzeug.exceptions import HTTPException, RequestEntityTooLarge

from backend.session import Session

# Configure logging; LOG_LEVEL overrides the default
log_level = os.environ.get('LOG_LEVEL', 'INFO').upper()
logging.basicConfig(level=log_level, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# One session for the whole process: every client drives the same machine
session = Session()
simulator = session.simulator
# Held while a run's state is taken and sent, so that no request is answered in between: the state would arrive
# after the answer, although it is older
sending = threading.Lock()

# The pages that may use this server: the frontend's development server
ORIGINS = ["http://localhost:3000", "http://127.0.0.1:3000"]

app = Flask(__name__)
app.config["TRUSTED_HOSTS"] = ["localhost", "127.0.0.1"]    # a name that someone points at this machine is refused
app.config["MAX_CONTENT_LENGTH"] = 32 << 20                 # bytes; full data and text segments of a large program fit
CORS(app, resources={r"/api/*": {"origins": ORIGINS}})
socketio = SocketIO(app, cors_allowed_origins=ORIGINS, async_mode="threading")


@app.before_request
def refuse_other_websites():
    """Any website can make a browser send a plain request here; CORS only keeps the reply from it."""
    if request.headers.get("Origin", ORIGINS[0]) not in ORIGINS:
        return jsonify({"error": f"This server takes requests from {' and '.join(ORIGINS)} only."}), 403


def reply(status, body):
    return jsonify(body), status


def answer(op, data=None):
    with sending:
        status, body = session.request(op, data)
    return reply(status, body)


@app.errorhandler(RequestEntityTooLarge)
def too_large(_):
    message = f"The request is larger than {app.config['MAX_CONTENT_LENGTH'] >> 20} MB."
    return jsonify({"error": message, "errors": [{"message": message}]}), 413     # the second is how /assemble answers


def answer_body(op):
    """Answers op with the request's JSON body, which it needs."""
    try:
        data = request.get_json()
    except RequestEntityTooLarge:
        raise
    except HTTPException:
        return reply(*session.refusal(op, "The request's body must be JSON, sent as application/json."))
    return answer(op, data)


def answer_optional_body(op):
    """Answers op with the request's JSON body, or None if it has none that can be read."""
    return answer(op, request.get_json(silent=True))


@app.route('/')
def index():
    """Confirms that the backend is running."""
    return "MIPS Simulator Backend is running!"


@app.route('/api/ping', methods=['GET'])
def ping():
    return jsonify({"message": "pong"})


@app.route('/api/assemble', methods=['POST'])
def handle_assemble():
    """{assembly} or {files: [{filename, content}]} -> machine code, errors, data segment, address map."""
    return answer_body("assemble")


@app.route('/api/disassemble', methods=['POST'])
def handle_disassemble():
    """{machine_code: [hex, ...]} -> assembly text and errors."""
    return answer_body("disassemble")


@app.route('/api/simulate/load', methods=['POST'])
def handle_simulate_load():
    """Loads an assembled program: {machine_code, data_segment, entry_point?}. Ends a run in progress."""
    return answer_body("load")


@app.route('/api/simulate/step', methods=['POST'])
def handle_simulate_step():
    """Executes one instruction, or up to {count} of them."""
    return answer_optional_body("step")


@app.route('/api/simulate/step_backward', methods=['POST'])
def handle_simulate_step_backward():
    """Undoes one step."""
    return answer("step_back")


@app.route('/api/simulate/run', methods=['POST'])
def handle_simulate_run():
    """Runs until pause, finish, error, input needed, breakpoint or {steps}. The request returns at
    once; the states follow as state_update events, the last one always."""
    data = request.get_json(silent=True)
    with sending:
        status, body = session.request("run", data)
    if status == 200:
        socketio.start_background_task(stream, body["run"])
    return reply(status, body)


def stream(run):
    """Drives one run, giving way after every slice so that other requests are served."""
    try:
        while session.is_running(run):
            with sending:
                state = session.advance(run)
                if state is not None:
                    socketio.emit('state_update', state)
            socketio.sleep(0.001)     # long enough for a waiting request to get the session
    except Exception as e:
        with sending:
            session.fail_run(run, e)
            if session.is_running(run):
                socketio.emit('state_update', session.advance(run))


@app.route('/api/simulate/pause', methods=['POST'])
def handle_simulate_pause():
    """Ends the run in progress and returns the paused state."""
    return answer("pause")


@app.route('/api/simulate/provide_input', methods=['POST'])
def handle_simulate_provide_input():
    """Answers the read syscall the program is waiting in: {input_data}."""
    return answer_body("input")


@app.route('/api/simulate/reset', methods=['POST'])
def handle_simulate_reset():
    """Empties the simulator. Ends a run in progress."""
    return answer("reset")


@app.route('/api/simulate/state', methods=['GET'])
def handle_simulate_get_state():
    return answer("state")


@app.route('/api/simulate/memory', methods=['GET'])
def handle_simulate_memory():
    """?addr=&words= -> `words` aligned 32-bit words starting at `addr` rounded down to a multiple of 4."""
    return answer("memory", request.args)


@app.route('/api/simulate/pipeline', methods=['GET'])
def handle_simulate_pipeline():
    """?cycle= -> what the pipeline holds in that cycle of its diagram. Changes nothing."""
    return answer("pipeline", request.args)


@app.route('/api/simulate/config', methods=['GET', 'POST'])
def handle_simulate_config():
    """GET: the timing model's config. POST: apply any subset of it and replay the executed instructions."""
    if request.method == 'GET':
        return answer("get_config")
    return answer_optional_body("config")


@app.route('/api/debug/breakpoints', methods=['POST'])
def handle_set_breakpoints():
    """Replaces the breakpoints and/or watchpoints: {breakpoints?, watchpoints?}."""
    return answer_optional_body("breakpoints")


def serve(port=5001):
    """Answers this machine only, a thread for each request. Werkzeug's server is for development, as this one is."""
    socketio.run(app, host='127.0.0.1', port=port, allow_unsafe_werkzeug=True)


if __name__ == '__main__':
    logger.info("Starting Flask development server...")
    serve()
