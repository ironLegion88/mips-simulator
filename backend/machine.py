"""What the machines of all instruction sets share: the run loop, breakpoints and watchpoints, the timing model's
configuration, the console's text and the page's view of memory. Nothing here names a register."""
import logging
import time

from backend.isa.base import MAX_STEPS
from backend.timing_model import TimingModel, merge_config

logger = logging.getLogger(__name__)

# Executed-instruction records retained (since load) so a config change can be replayed.
MAX_RETAINED_TRACE = 200000
CONSOLE_LIMIT = 100_000     # characters of output kept, because every state carries them
MASK32 = 0xFFFFFFFF


class MachineBase:
    """The part of a Machine (backend/isa/base.py) that is the same for every instruction set.

    An instruction set's machine provides the rest: load_program, reset, retire_next, step_backward, provide_input,
    get_state and _peek_word(pc), the word at an address or 0. It has the attribute isa, and __init__ sets
        config, config_pending                  the timing model's configuration; whether it waits for the next load
        breakpoints, watchpoints                two sets, which a reset does not empty
    reset() sets the rest of what is used here:
        state, error_message, pc                "idle", None and the address of the first instruction
        memory                                  a dict of bytes by address; one that is missing is 0
        persistent_output, output_dropped       "" and 0: the console's text, and how much of it is no longer kept
        pause_requested, current_delta          False and None: the entry of the instruction being executed
        timing                                  a new TimingModel
        history, exec_trace                     empty; exec_trace_truncated is False
    history holds an entry per executed instruction, a dict in which this class reads
        registers_modified, memory_modified     what the instruction changed, by register number and by address
        blocks                                  (address, old bytes) of each block that a syscall stored
        printed, dropped                        what it added to the console's text, and what the console dropped
        timing                                  the timing model's undo token
    exec_trace holds the records that the timing model got, for replaying them with another configuration. Beyond
    MAX_RETAINED_TRACE of them it is emptied and exec_trace_truncated is set.
    """

    # --- Configuration (timing model) ---

    def apply_config(self, patch):
        """Validates and applies a (partial) config. Rebuilds the timing model and replays the
        retained instruction trace when possible. Raises ConfigError on invalid input."""
        new_cfg = merge_config(self.config, patch)
        self.config = new_cfg
        if self.exec_trace_truncated:
            self.config_pending = True
            return {"replayed": False, "pending": True,
                    "message": (f"Config saved, but this run has executed more than {MAX_RETAINED_TRACE} "
                                f"instructions so it cannot be replayed; the new settings apply from the next "
                                f"load or reset.")}
        model = TimingModel(self.isa, new_cfg, peek_word=self._peek_word)
        timing_deltas = [d for d in self.history if d.get("timing") is not None]
        n = len(self.exec_trace)
        start = max(0, n - len(timing_deltas))
        tokens = []
        for i, rec in enumerate(self.exec_trace):
            tok = model.record(rec, want_undo=i >= start)
            if i >= start:
                tokens.append(tok)
        for delta, tok in zip(timing_deltas[len(timing_deltas) - len(tokens):], tokens):
            delta["timing"] = tok
        self.timing = model
        self.config_pending = False
        return {"replayed": True, "pending": False,
                "message": f"Config applied; replayed {n} executed instruction(s) through the new model."}

    # --- Run loop ---

    def step(self, count=1):
        """
        Executes the instruction located at the current PC, or up to count instructions:
        fewer if the program needs input, ends or fails first. Breakpoints do not stop it.
        Updates simulator state (PC, registers, memory, status).
        Returns the updated state dictionary.
        """
        self.retire_next()
        while count > 1 and self.state == "paused":
            self.retire_next()
            count -= 1
        return self.get_state()

    def prepare_run(self):
        """Switches to 'running' if the program can run. Returns False otherwise."""
        if self.state not in ["loaded", "paused"]:
            logger.warning(f"Cannot run, simulator state is '{self.state}'")
            return False
        self.state = "running"
        self.pause_requested = False
        return True

    def _watch_or_break_hit(self):
        if self.history and self.watchpoints:
            last_delta = self.history[-1]
            for addr in last_delta["memory_modified"]:
                if addr in self.watchpoints:
                    logger.info(f"Watchpoint hit at memory address 0x{addr:08x}")
                    return True
            for start, old in last_delta["blocks"]:
                if any(start <= addr < start + len(old) for addr in self.watchpoints):
                    logger.info(f"Watchpoint hit in the block stored at 0x{start:08x}")
                    return True
            for reg in last_delta["registers_modified"]:
                if reg in self.watchpoints:
                    logger.info(f"Watchpoint hit at register {reg}")
                    return True
        if self.pc in self.breakpoints:
            logger.info(f"Breakpoint hit at PC 0x{self.pc:08x}")
            return True
        return False

    def yield_state(self, step_limit=MAX_STEPS, min_interval=None, clock=time.monotonic,
                    idle_interval=None, prepared=False):
        """Generator that runs the program and yields simulator states.

        min_interval=None: yield after every instruction.
        min_interval=<seconds>: yield at most once per interval while running, and always
        yield the final state (paused / finished / error / input_wait / breakpoint).
        idle_interval=<seconds>: also yield None about that often, so the caller can serve
        other requests (e.g. a pause request) during a long run.
        prepared=True: prepare_run() was already called by the caller."""
        if not prepared:
            if not self.prepare_run():
                yield self.get_state()
                return
        elif self.state != "running":
            yield self.get_state()
            return

        throttled = min_interval is not None
        steps_taken_this_run = 0
        last_emit = last_idle = clock()

        while steps_taken_this_run < step_limit:
            if self.state != "running":
                if throttled:
                    yield self.get_state()
                return
            if self.pause_requested:
                self.state = "paused"
                self.pause_requested = False
                yield self.get_state()
                return

            self.retire_next()
            steps_taken_this_run += 1

            if self.state == "running" and self._watch_or_break_hit():
                self.state = "paused"

            if self.state != "running":
                yield self.get_state()
                return

            if not throttled:
                yield self.get_state()
            else:
                now = clock()
                if now - last_emit >= min_interval:
                    last_emit = now
                    yield self.get_state()
                if idle_interval is not None and now - last_idle >= idle_interval:
                    yield None
                    last_idle = clock()

        if steps_taken_this_run >= step_limit and self.state == "running":
            self.state = "paused"
            self.error_message = f"Run stopped: Maximum simulation steps ({step_limit}) exceeded."
            logger.warning(self.error_message)
            yield self.get_state()

    def run(self, step_limit=MAX_STEPS):
        """Runs the simulation continuously until pause, finish, error, etc."""
        last_state = None
        for state in self.yield_state(step_limit, min_interval=float('inf')):
            last_state = state
        return last_state if last_state is not None else self.get_state()

    def request_pause(self):
        """Signals the run loop to pause at the next convenient point."""
        if self.state == "running":
            self.pause_requested = True
            logger.info("Pause requested for running simulation.")

    # --- Console and memory ---

    def _print(self, text):
        """Adds text to the console. When that has more than CONSOLE_LIMIT characters, the oldest go until
        nine tenths are left, as in MARS, which keeps ten times as many."""
        shown = self.persistent_output + text
        extra = len(shown) - CONSOLE_LIMIT * 9 // 10 if len(shown) > CONSOLE_LIMIT else 0
        self.persistent_output = shown[extra:]
        self.output_dropped += extra
        delta = self.current_delta
        if delta is not None:
            delta["printed"] += text
            delta["dropped"] += shown[:extra]

    def read_memory_window(self, address, words):
        """Reads `words` aligned 32-bit words starting at address rounded down to 4 (no side effects)."""
        base = address & ~3 & MASK32
        out = []
        for i in range(words):
            a = (base + 4 * i) & MASK32
            out.append(int.from_bytes(bytes(self.memory.get((a + j) & MASK32, 0) & 0xFF for j in range(4)),
                                      'little'))
        return base, out

    def read_pipeline(self, cycle):
        """The pipeline in one cycle of its diagram (no side effects). Raises CycleError for any other cycle."""
        return self.timing.pipeline_view(cycle)
