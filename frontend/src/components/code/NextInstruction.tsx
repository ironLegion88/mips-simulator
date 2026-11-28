'use client';

import { hex } from '@/lib/format';
import { rtl } from '@/lib/mips';
import { useMachine } from '@/lib/useMachine';

/** The instruction at the PC, set at display size: hierarchy by scale. */
export default function NextInstruction() {
  const { decoded, pc, pcLine, sourceLines, sim, ended } = useMachine();
  const srcText = pcLine ? sourceLines[pcLine - 1]?.split('#')[0].trim() : null;
  const asWritten = srcText && srcText.replace(/^\s*[A-Za-z_][\w.]*:\s*/, '');
  const expanded = decoded && asWritten && asWritten.split(/\s+/)[0] !== decoded.mnemonic;
  const live = !!decoded && !ended;

  let heading: React.ReactNode;
  let sub: React.ReactNode;
  if (ended) {
    heading = sim?.state === 'error' ? 'Stopped' : 'Finished';
    sub = sim?.state === 'error' ? sim.error : `The program ran ${sim?.steps ?? 'all its'} instructions. Step back to revisit any of them, or reset to run again.`;
  } else if (!decoded) {
    heading = 'No program loaded';
    sub = 'Write MIPS in the editor or pick an example, then press Step or Run.';
  } else {
    heading = asWritten || decoded.text;
    sub = rtl(decoded);
  }

  return (
    <div className="flex flex-col gap-1 min-w-0">
      <h1 className={`m-0 font-semibold tracking-[-0.01em] leading-tight break-words ${live ? 'mono text-[clamp(26px,2.8vw,40px)]' : 'text-[clamp(22px,2.2vw,30px)]'}`}>
        {live && <span className="sr-only">Next instruction: </span>}{heading}
      </h1>
      <p className="m-0 text-[14.5px] text-ink-2 min-h-[1.45em]">
        {sub}
        {expanded && <span className="text-ink-3"> · assembled as <span className="mono">{decoded!.text}</span></span>}
      </p>
      {live && (
        <p className="m-0 flex flex-wrap gap-x-3 text-[12.5px] text-ink-3">
          {pcLine && <span>line {pcLine}</span>}
          <span className="mono">{hex(pc)}</span>
          <span>{decoded.format === 'R' ? 'R-format' : decoded.format === 'I' ? 'I-format' : decoded.format === 'J' ? 'J-format' : 'Coprocessor 1'}</span>
          <span className="mono">{hex(decoded.word)}</span>
        </p>
      )}
    </div>
  );
}
