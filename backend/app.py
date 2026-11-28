# backend/app.py
from flask import Flask, request, jsonify
from flask_cors import CORS
import logging
import os # For environment variables potentially

# Import backend modules using absolute path from package root
from backend.mips_assembler import MipsAssembler
from backend.mips_disassembler import MipsDisassembler
from backend.mips_simulator import MipsSimulator, MAX_STEPS
from backend.timing_model import ConfigError

# Configure logging
# Use environment variable for log level, default to INFO
log_level = os.environ.get('LOG_LEVEL', 'INFO').upper()
logging.basicConfig(level=log_level, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__) # Logger for this module

# Instantiate services (single instances shared across requests)
assembler = MipsAssembler()
disassembler = MipsDisassembler()
simulator = MipsSimulator() # Instantiate the MIPS simulator

# Create Flask app instance
app = Flask(__name__)

# Configure CORS (Cross-Origin Resource Sharing)
CORS(app, resources={r"/api/*": {"origins": ["http://localhost:3000", "http://127.0.0.1:3000"]}})

# Configure SocketIO
from flask_socketio import SocketIO, emit
socketio = SocketIO(app, cors_allowed_origins="*")

# Run streaming: at most one state_update per RUN_EMIT_INTERVAL seconds while running
# (the final state is always emitted), and yield to the server about every
# RUN_IDLE_INTERVAL seconds so pause/state requests are served during a run.
RUN_EMIT_INTERVAL = 0.05
RUN_IDLE_INTERVAL = 0.005
MEMORY_WINDOW_MAX_WORDS = 256

# --- Basic Routes ---

@app.route('/')
def index():
    """Simple index route to confirm backend is running."""
    return "MIPS Simulator Backend is running!"

@app.route('/api/ping', methods=['GET'])
def ping():
    """Simple endpoint to check API connectivity."""
    logger.debug("Ping endpoint called")
    return jsonify({"message": "pong"})

# --- Assemble/Disassemble Endpoints ---

@app.route('/api/assemble', methods=['POST'])
def handle_assemble():
    """Handles assembly code input and returns machine code, errors, data segment, and address map."""
    try:
        data = request.get_json()
        if not data:
            return jsonify({"errors": [{"message": "Empty request."}]}), 400
            
        payload = None
        if 'files' in data:
            payload = data['files']
            logger.info(f"Received multi-file assembly request ({len(payload)} files).")
        elif 'assembly' in data:
            payload = data['assembly']
            logger.info(f"Received assembly request (length {len(payload)} chars).")
        else:
            logger.warning("Assemble request missing 'assembly' or 'files' key.")
            return jsonify({"errors": [{"message": "Missing 'assembly' or 'files' key in request."}]}), 400

        # Perform assembly using the assembler instance
        result = assembler.assemble(payload)

        # Log success or failure
        if result['errors']:
             logger.warning(f"Assembly failed with {len(result['errors'])} errors.")
        else:
             logger.info(f"Assembly successful. Code length: {len(result['machine_code'])}, Data size: {len(result['data_segment'])//2} bytes")

        # Return the result (includes machine_code list, errors list, data_segment hex, address_map dict)
        return jsonify(result)

    except Exception as e:
        # Catch unexpected errors during assembly process
        logger.error(f"Unexpected error during assembly: {e}", exc_info=True)
        # Return a generic server error response
        return jsonify({"errors": [{"message": f"Internal server error during assembly: {e}"}]}), 500

@app.route('/api/disassemble', methods=['POST'])
def handle_disassemble():
    """Handles machine code hex lines and returns disassembled assembly code."""
    try:
        data = request.get_json()
        # Input validation
        if not data or 'machine_code' not in data or not isinstance(data['machine_code'], list):
             logger.warning("Disassemble request missing/invalid 'machine_code' key.")
             return jsonify({"errors": [{"message": "Missing/invalid 'machine_code' key (must be list of hex strings)."}]}), 400

        machine_code_lines = data['machine_code']
        logger.info(f"Received disassemble request for {len(machine_code_lines)} lines.")
        logger.debug(f"Disassemble input snippet: {machine_code_lines[:5]}")

        # Perform disassembly
        result = disassembler.disassemble(machine_code_lines)

        logger.info(f"Disassembly completed. Output lines: {result.get('assembly_code', '').count(chr(10)) + 1 if result.get('assembly_code') else 0}")
        # Return the result (includes assembly_code string, errors list)
        return jsonify(result)

    except Exception as e:
        # Catch unexpected errors
        logger.error(f"Unexpected error during disassembly: {e}", exc_info=True)
        return jsonify({"errors": [{"message": f"Internal server error during disassembly: {e}"}]}), 500

# --- Simulation Endpoints ---

@app.route('/api/simulate/load', methods=['POST'])
def handle_simulate_load():
    """Loads assembled code and data into the simulator instance."""
    try:
        data = request.get_json()
        # Validate input payload
        if not data or 'machine_code' not in data or 'data_segment' not in data:
             logger.warning("Simulate load request missing 'machine_code' or 'data_segment'.")
             return jsonify({"error": "Missing 'machine_code' or 'data_segment' in request."}), 400

        # Extract hex machine code from the structured input
        machine_code_hex = [item['hex'] for item in data['machine_code']]
        data_segment_hex = data['data_segment']
        logger.info(f"Received simulate load request. Code length: {len(machine_code_hex)}, Data size: {len(data_segment_hex)//2} bytes")

        # Call the simulator's load method
        # TODO: Add options for base addresses if needed in future
        success = simulator.load_program(machine_code_hex, data_segment_hex)

        if success:
            logger.info("Program loaded into simulator successfully.")
            # Return the initial state of the simulator
            return jsonify(simulator.get_state())
        else:
             # If loading failed (e.g., invalid hex format reported by simulator)
             logger.error(f"Simulator failed to load program. Error: {simulator.error_message}")
             # Return the simulator state (which should indicate 'error') and a 400 status
             return jsonify(simulator.get_state()), 400

    except Exception as e:
        # Catch unexpected errors during the loading process
        logger.error(f"Unexpected error during simulation load: {e}", exc_info=True)
        return jsonify({"error": f"Internal server error during simulation load: {e}"}), 500


@app.route('/api/simulate/step', methods=['POST'])
def handle_simulate_step():
    """Executes one step in the simulator."""
    try:
        # Check if the simulator is in a state that allows stepping
        if simulator.state not in ["loaded", "paused", "input_wait"]:
             logger.warning(f"Step request received but simulator state is '{simulator.state}'.")
             return jsonify({"error": f"Simulator not in a state that can step (state={simulator.state})."}), 400

        logger.debug("Executing simulator step...")
        # Execute the step and get the updated state
        state = simulator.step()
        logger.debug(f"Step completed. New state: {state.get('state')}, PC: 0x{state.get('pc'):08x}")
        # Return the complete updated state
        return jsonify(state)

    except Exception as e:
        # Catch unexpected errors during the step execution
        logger.error(f"Unexpected error during simulation step: {e}", exc_info=True)
        # Attempt to return the current simulator state even on internal error
        try:
            current_state = simulator.get_state()
            # Add or update error message in the state
            current_state["error"] = current_state.get("error") or f"Internal server error during step: {e}"
            current_state["state"] = "error" # Ensure state reflects error
            return jsonify(current_state), 500
        except Exception as inner_e:
            # If even getting state fails, return a minimal error
            logger.error(f"Failed to get simulator state after step error: {inner_e}", exc_info=True)
            return jsonify({"error": f"Internal server error during simulation step and state retrieval: {e}"}), 500

@app.route('/api/simulate/step_backward', methods=['POST'])
def handle_simulate_step_backward():
    """Reverts one step in the simulator."""
    try:
        if simulator.state == "running":
            return jsonify({"error": "Pause the running simulation before stepping backward."}), 400
        logger.debug("Executing simulator step_backward...")
        state = simulator.step_backward()
        logger.debug(f"Step backward completed. New state: {state.get('state')}, PC: 0x{state.get('pc'):08x}")
        return jsonify(state)
    except Exception as e:
        logger.error(f"Unexpected error during simulation step_backward: {e}", exc_info=True)
        try:
            current_state = simulator.get_state()
            current_state["error"] = current_state.get("error") or f"Internal server error during step backward: {e}"
            current_state["state"] = "error"
            return jsonify(current_state), 500
        except Exception as inner_e:
            return jsonify({"error": f"Internal server error during simulation step backward and state retrieval: {e}"}), 500

@app.route('/api/simulate/run', methods=['POST'])
def handle_simulate_run():
    """Runs the simulation until pause, finish, error, input needed, or step limit. Streams via WebSocket."""
    try:
        if simulator.state not in ["loaded", "paused"]:
             logger.warning(f"Run request received but simulator state is '{simulator.state}'.")
             return jsonify({"error": f"Simulator not in a state that can run (state={simulator.state})."}), 400

        data = request.get_json(silent=True)
        step_limit = MAX_STEPS
        if data and "steps" in data:
            try:
                 limit_req = int(data["steps"])
                 step_limit = min(limit_req, MAX_STEPS * 10)
            except (ValueError, TypeError):
                 pass

        logger.info(f"Executing simulator run (limit: {step_limit} steps)...")

        # Switch to 'running' synchronously so a /state or /pause right after this call sees it
        if not simulator.prepare_run():
            return jsonify({"error": f"Simulator not in a state that can run (state={simulator.state})."}), 400

        # Run in a background task so the HTTP request returns immediately. States are
        # throttled to ~20/s; the final state (paused/finished/error/input_wait/breakpoint)
        # is always emitted.
        def run_sim():
            try:
                for state in simulator.yield_state(step_limit, min_interval=RUN_EMIT_INTERVAL,
                                                   on_idle=lambda: socketio.sleep(0),
                                                   idle_interval=RUN_IDLE_INTERVAL, prepared=True):
                    socketio.emit('state_update', state)
                    socketio.sleep(0)
            except Exception as run_error:
                logger.error(f"Error during simulation run: {run_error}", exc_info=True)
                simulator.state = "error"
                simulator.error_message = f"Internal error during run: {run_error}"
                socketio.emit('state_update', simulator.get_state())

        socketio.start_background_task(run_sim)
        return jsonify({"message": "Simulation run started. State updates will stream via WebSocket."})

    except Exception as e:
        logger.error(f"Unexpected error starting simulation run: {e}", exc_info=True)
        return jsonify({"error": f"Internal server error starting simulation run: {e}"}), 500

@app.route('/api/debug/breakpoints', methods=['POST'])
def handle_set_breakpoints():
    """Sets breakpoints and watchpoints for the simulator."""
    try:
        data = request.get_json(silent=True) or {}

        def to_int_set(values):
            out = set()
            for v in values or []:
                out.add(int(v, 0) if isinstance(v, str) else int(v))
            return out

        try:
            if 'breakpoints' in data:
                simulator.breakpoints = to_int_set(data['breakpoints'])
                logger.info(f"Breakpoints updated: {simulator.breakpoints}")
            if 'watchpoints' in data:
                simulator.watchpoints = to_int_set(data['watchpoints'])
                logger.info(f"Watchpoints updated: {simulator.watchpoints}")
        except (TypeError, ValueError) as e:
            return jsonify({"error": f"Breakpoints/watchpoints must be integer addresses: {e}"}), 400
            
        return jsonify({"message": "Breakpoints updated", "breakpoints": list(simulator.breakpoints), "watchpoints": list(simulator.watchpoints)})
    except Exception as e:
        logger.error(f"Error setting breakpoints: {e}", exc_info=True)
        return jsonify({"error": str(e)}), 500

@app.route('/api/simulate/pause', methods=['POST'])
def handle_simulate_pause():
    """Requests the simulator's run loop to pause."""
    try:
        logger.info("Received pause request.")
        simulator.request_pause()
        # Return the current state immediately (run loop will update state later)
        return jsonify(simulator.get_state())
    except Exception as e:
        logger.error(f"Unexpected error during simulation pause request: {e}", exc_info=True)
        return jsonify({"error": f"Internal server error during pause request: {e}"}), 500

@app.route('/api/simulate/mmio_write', methods=['POST'])
def handle_simulate_mmio_write():
    """Writes to MMIO address (e.g. from frontend terminal)."""
    try:
        data = request.get_json()
        if not data or 'address' not in data or 'value' not in data:
            return jsonify({"error": "Missing 'address' or 'value' in request."}), 400
        
        address = int(data['address'])
        value = int(data['value'])
        
        logger.info(f"MMIO Write: [0x{address:08X}] = {value}")
        
        # In a full refactor, this goes through mips_mmu.py. For now, we interact with simulator directly.
        simulator.write_memory(address, value, 4)
        
        # Trigger hardware interrupt via Coprocessor 0 (Ext Int 0)
        # Exception Code 0 = Interrupt
        if hasattr(simulator, 'coproc0'):
            # Set IP0 bit in Cause register (bit 8)
            cause = simulator.coproc0.read_reg(13)
            simulator.coproc0.write_reg(13, cause | (1 << 8))
            
            # Jump to exception handler
            simulator.coproc0.trigger_exception(0, simulator.pc)
            simulator.pc = 0x80000180
            
        return jsonify(simulator.get_state())
    except Exception as e:
        logger.error(f"Unexpected error during MMIO write: {e}", exc_info=True)
        return jsonify({"error": str(e)}), 500

@app.route('/api/simulate/provide_input', methods=['POST'])
def handle_simulate_provide_input():
    """Provides input data to the simulator when it's waiting."""
    try:
        data = request.get_json()
        if not data or 'input_data' not in data:
            logger.warning("Provide input request missing 'input_data' key.")
            return jsonify({"error": "Missing 'input_data' in request."}), 400

        if simulator.state != "input_wait":
            logger.warning("Provide input request received but simulator is not waiting for input.")
            return jsonify({"error": "Simulator is not currently waiting for input."}), 400

        input_data = str(data['input_data']) # Ensure it's a string
        logger.info(f"Received input data: '{input_data}'")

        success = simulator.provide_input(input_data)

        # Return the simulator state (which might indicate success, failure, or still waiting)
        state_after_input = simulator.get_state()
        status_code = 200 if success or state_after_input["state"] == "input_wait" else 400 # Use 400 if input was invalid format
        return jsonify(state_after_input), status_code

    except Exception as e:
        logger.error(f"Unexpected error during provide input: {e}", exc_info=True)
        try:
            current_state = simulator.get_state()
            current_state["error"] = current_state.get("error") or f"Internal server error providing input: {e}"
            # Don't necessarily set state to error, might recover
            return jsonify(current_state), 500
        except Exception as inner_e:
            logger.error(f"Failed to get simulator state after input error: {inner_e}", exc_info=True)
            return jsonify({"error": f"Internal server error during provide input and state retrieval: {e}"}), 500


@app.route('/api/simulate/reset', methods=['POST'])
def handle_simulate_reset():
     """Resets the simulator to its initial (empty) state."""
     try:
         logger.info("Resetting simulator state.")
         simulator.reset()
         # Return the freshly reset state
         return jsonify(simulator.get_state())
     except Exception as e:
        logger.error(f"Unexpected error during simulation reset: {e}", exc_info=True)
        return jsonify({"error": f"Internal server error during simulation reset: {e}"}), 500

@app.route('/api/simulate/config', methods=['GET', 'POST'])
def handle_simulate_config():
    """GET: current timing-model config. POST: apply any subset of it (validated), rebuild the
    timing model and replay the executed instructions so stats/pipeline/caches reflect it."""
    if request.method == 'GET':
        return jsonify(simulator.config)
    try:
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify({"error": "Request body must be a JSON object with config fields."}), 400
        # Accept either the config fields directly or wrapped as {"config": {...}}
        patch = data["config"] if set(data.keys()) == {"config"} and isinstance(data["config"], dict) else data
        if simulator.state == "running":
            return jsonify({"error": "Pause the running simulation before changing the configuration."}), 409
        result = simulator.apply_config(patch)
        state = simulator.get_state()
        state.update({"message": result["message"], "replayed": result["replayed"], "pending": result["pending"]})
        return jsonify(state)
    except ConfigError as e:
        return jsonify({"error": str(e), "config": simulator.config}), 400
    except Exception as e:
        logger.error(f"Unexpected error updating config: {e}", exc_info=True)
        return jsonify({"error": f"Internal server error updating config: {e}"}), 500


@app.route('/api/simulate/memory', methods=['GET'])
def handle_simulate_memory():
    """Returns `words` aligned 32-bit words starting at `addr` rounded down to a multiple of 4."""
    addr_raw = request.args.get('addr', '').strip()
    words_raw = request.args.get('words', '64').strip()
    try:
        addr = int(addr_raw, 0)
    except ValueError:
        return jsonify({"error": f"Invalid 'addr': '{addr_raw}' (use a decimal or 0x-prefixed hex integer)."}), 400
    try:
        words = int(words_raw, 0)
    except ValueError:
        return jsonify({"error": f"Invalid 'words': '{words_raw}'."}), 400
    if not (0 <= addr <= 0xFFFFFFFF):
        return jsonify({"error": "'addr' must be a 32-bit unsigned address."}), 400
    if not (1 <= words <= MEMORY_WINDOW_MAX_WORDS):
        return jsonify({"error": f"'words' must be between 1 and {MEMORY_WINDOW_MAX_WORDS}."}), 400
    base, values = simulator.read_memory_window(addr, words)
    return jsonify({"base": base, "words": values})


@app.route('/api/simulate/state', methods=['GET'])
def handle_simulate_get_state():
    """Gets the current state of the simulator without executing."""
    try:
        logger.debug("Get simulator state request received.")
        # Return the current complete state
        return jsonify(simulator.get_state())
    except Exception as e:
        logger.error(f"Unexpected error getting simulator state: {e}", exc_info=True)
        return jsonify({"error": f"Internal server error getting simulator state: {e}"}), 500


# --- Export Endpoints (Placeholders for Week 7) ---
@app.route('/api/export/asm', methods=['POST'])
def handle_export_asm():
     # TODO Week 7: Accept assembly code in request, return as file download
     logger.warning("Export ASM endpoint called but not implemented.")
     return jsonify({"message": "Export ASM not implemented yet"}), 501 # 501 Not Implemented

@app.route('/api/export/binary', methods=['POST'])
def handle_export_binary():
    # TODO Week 7: Accept machine code list in request, format and return as file download
    logger.warning("Export Binary endpoint called but not implemented.")
    return jsonify({"message": "Export Binary not implemented yet"}), 501


# --- Example Loading (Placeholders for Week 7) ---
@app.route('/api/examples', methods=['GET'])
def handle_get_examples():
     # TODO Week 7: Scan a directory for .asm files and return list
     logger.debug("Get examples list endpoint called (returning dummy data).")
     return jsonify({"examples": ["factorial.asm", "arraysum.asm", "hello.asm"]}), 200 # Dummy data

@app.route('/api/examples/<filename>', methods=['GET'])
def handle_get_example_code(filename):
     # TODO Week 7: Read content of ../examples/{filename}.asm (sanitize filename!)
     logger.warning(f"Get example code endpoint called for '{filename}' (not implemented).")
     # Basic sanitization placeholder
     if ".." in filename or not filename.endswith(".asm"):
          return jsonify({"error": "Invalid filename"}), 400
     return jsonify({"filename": filename, "code": f"# Code for {filename} not loaded yet"}), 501


# --- Main execution for development server ---
if __name__ == '__main__':
    # Note: When running with `flask run`, Flask detects the 'app' instance.
    # This __main__ block is useful if you run `python backend/app.py` directly,
    # but setting FLASK_APP and using `flask run` is generally preferred.
    logger.info("Starting Flask development server...")
    # Use host='0.0.0.0' to make it accessible on the network if needed
    # Turn off debug mode for potentially better performance/stability during simulation runs
    socketio.run(app, debug=False, port=5001, host='127.0.0.1')