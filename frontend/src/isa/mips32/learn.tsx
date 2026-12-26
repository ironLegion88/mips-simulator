/*
 * The texts of the Learn page that are about MIPS32.
 */
import type { Differences, IsaModule } from '../types';

export const GUIDES: IsaModule['guides'] = [
  {
    id: 'calls', title: 'Procedure calls and the stack', body: (
      <>
        <p className="m-0"><code>jal fact</code> does two things at once: it saves the address of the next instruction in <code>$ra</code> and jumps. The called procedure returns with <code>jr $ra</code>. If it calls anything itself, that second <code>jal</code> would overwrite <code>$ra</code>, so it first saves <code>$ra</code> on the stack.</p>
        <p className="m-0">The stack grows toward lower addresses. Pushing a frame is <code>addi $sp, $sp, -8</code> followed by stores into the space just made; popping is the loads followed by <code>addi $sp, $sp, 8</code>. Every push needs exactly one matching pop on every path out of the procedure, or the caller comes back to the wrong <code>$sp</code>.</p>
        <p className="m-0">Open the recursive factorial, keep the Stack tab visible, and press Run: it stops at the push on every call. Each stop adds two words, and the Stack tab labels the saved <code>$ra</code> with the line it will return to.</p>
      </>
    ),
  },
  {
    id: 'stepping', title: 'Step, run, and step back', body: (
      <>
        <p className="m-0"><strong>Step</strong> (F10) runs one instruction and stops. The editor highlights the next line, the figure redraws the path that instruction will take, and every register or memory word it changed shows its old value struck through beside the new one.</p>
        <p className="m-0"><strong>Run</strong> (F5) keeps going until the program ends, waits for input, or reaches a breakpoint. Click a line number to set one.</p>
        <p className="m-0"><strong>Step back</strong> (Shift+F10) undoes one instruction exactly, up to a thousand of them. When you are lost, step back until things make sense again, then step forward slowly.</p>
      </>
    ),
  },
  {
    id: 'console', title: 'Console input and output', body: (
      <>
        <p className="m-0">Programs talk to the console through <code>syscall</code>: put a service number in <code>$v0</code>, arguments in <code>$a0</code> (or <code>$f12</code> for floating point), and execute <code>syscall</code>. Integers print with service 1, floats with 2, doubles with 3, strings with 4 and single characters with 11.</p>
        <p className="m-0">Reading works the same way: services 5, 6, 7, 8 and 12 read an integer, float, double, string or character. The program pauses, the Console tab opens and says what kind of value it expects; type it and press Send. Integers come back in <code>$v0</code>, floats and doubles in <code>$f0</code>, strings land in the buffer at <code>$a0</code>.</p>
      </>
    ),
  },
  {
    id: 'figure', title: 'Reading the datapath figure', body: (
      <>
        <p className="m-0">The figure is the single-cycle datapath from the textbook, redrawn for the instruction at the PC. Heavy wires and outlined units carry that instruction; thin grey ones sit idle. Blue lines are control signals, drawn solid when asserted.</p>
        <p className="m-0">Follow a load: the PC addresses instruction memory, the register file reads the base register, the sign-extended offset joins it in the ALU, the sum addresses data memory, and the word read comes back along the bottom into the register file. A store takes the same road to memory and stops there; a branch sends the ALU’s comparison to the adder that picks the next PC.</p>
      </>
    ),
  },
];

export const QUESTIONS: IsaModule['questions'] = [
  { q: 'Why does li show up as addiu in the machine code?', a: 'li is a pseudo-instruction: the assembler rewrites it into real ones. A constant that fits in 16 bits becomes one addiu; a larger one becomes lui followed by ori. Convert marks every rewritten line as pseudo so you can see the expansion.' },
  { q: 'What is the difference between Step and Run?', a: 'Step executes exactly one instruction and stops, so you can read what changed. Run keeps executing until the program ends, asks for input, or reaches a breakpoint. Press Run again to continue from where it stopped.' },
  { q: 'How far back can I step?', a: 'Up to the last 1,000 instructions. Each step back undoes the registers, memory, pipeline timing and cache state of one instruction exactly. Older history is dropped so long loops stay fast.' },
  { q: 'My program stopped with an address error. Why?', a: 'lw and sw need an address that is a multiple of 4, and lh and sh a multiple of 2, and nothing below 0x00400000 can be read or written, so a null pointer fails. The processor raises an exception instead of guessing: Coprocessor 0 records the cause, BadVAddr holds the address that failed, and with no exception handler loaded the program stops there. Check the base register and the offset.' },
  { q: 'Why does the console say it is waiting?', a: 'A read syscall (read_int, read_float, read_string, read_char) is paused until you type a value and press Send. The prompt says which kind of value the program expects.' },
  { q: 'Which syscalls can my program use?', a: 'The SPIM and MARS set, numbers 1 to 17, listed in the reference below. File syscalls 13 to 16 work on files in memory, never on your real disk; the files are gone when the program is loaded or reset.' },
  { q: 'Is the five-stage pipeline the same machine that runs my program?', a: 'The program runs instruction by instruction; the pipeline view replays the same instructions through a timing model of the classic five stages, with forwarding, stalls and branch prediction you can switch on and off. The results are identical; only the cycle count changes.' },
  { q: 'Why is memory shown backwards in the ASCII column?', a: 'It is not: MIPS here stores words little-endian, as MARS does, so the lowest-addressed byte is the least significant one. The ASCII column reads bytes in memory order, which is the order a string is stored in.' },
];

/** Where the simulator behaves differently from MARS 4.5 on purpose; README.md has the same list. */
export const DIFFERENCES: Differences = {
  from: 'MARS', version: 'MARS 4.5', anchor: 'mars',
  intro: 'Opcodile aims to run a program the way MARS 4.5 does, down to the addresses and the error messages. In three places it does something else on purpose. If the two disagree about your program, look here first.',
  refusedInput: 'MARS would stop the program here',
  rows: [
    {
      when: 'You type something the program cannot read, such as 12abc for an integer',
      here: 'The console says what is wrong and asks again.',
      there: 'The program stops with a runtime exception.',
      why: 'A typing slip should not cost you the run. No instruction executes until the input is accepted.',
    },
    {
      when: 'cvt.w.s and cvt.w.d turn a fraction into an integer',
      here: 'They round to the nearest integer, and a half goes to the even one: 2.5 gives 2, 3.5 gives 4. NaN and values that do not fit give 2147483647.',
      there: 'They cut the fraction off: 3.5 gives 3. NaN gives 0, and a value that does not fit gives the nearest integer that does.',
      why: 'MIPS32 processors start in round-to-nearest mode, and cvt.w follows the mode.',
    },
    {
      when: 'A program reads Count, Coprocessor 0 register $9',
      here: 'It goes up by 1 for each instruction executed.',
      there: 'There is no Count, and mfc0 reads 0.',
      why: 'MIPS32 has the register, and it lets a program measure itself: read it before and after a loop and subtract.',
    },
  ],
};
