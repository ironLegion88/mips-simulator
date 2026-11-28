'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import { MoveHorizontal } from 'lucide-react';
import type { Activation, Control, Decoded } from '@/lib/mips';

const WIRES: Record<string, string> = {
  pc_im: 'M70 245 H110',
  pc_add: 'M90 245 V28 H110',
  four: 'M96 64 H110',
  pc4: 'M150 46 H700',
  pc4_badd: 'M570 46 V70 H590',
  bus: 'M210 245 H250 M250 14 V392',
  op_ctrl: 'M250 125 H284',
  rs: 'M250 200 H330',
  rt: 'M250 238 H330',
  rt_dst: 'M270 238 V284 H290',
  rd_dst: 'M250 308 H290',
  dst_reg: 'M304 296 H330',
  imm: 'M250 392 H344',
  sext_out: 'M436 392 H470 V322',
  alusrc_in1: 'M470 322 H500',
  shift_in: 'M470 322 V140 H518',
  shift_badd: 'M562 140 H574 V106 H590',
  badd_mux: 'M630 88 H700',
  jump: 'M250 14 H680 V112 H700',
  mux_pc: 'M716 80 H732 V4 H14 V245 H30',
  rd1_alu: 'M460 215 H560',
  rd2_alusrc: 'M460 300 H500',
  rd2_dm: 'M484 300 V350 H690',
  alusrc_alu: 'M514 312 H560',
  alu_dm: 'M620 265 H690',
  alu_wb: 'M650 265 V398 H828 V302 H840',
  dm_wb: 'M800 280 H840',
  wb_loop: 'M854 286 H880 V428 H316 V330 H330',
  zero_and: 'M620 232 H646 V170 H660',
  hilo: 'M590 323 V372',
};

const JUNCTIONS: [string, number, number][] = [
  ['pc_add', 90, 245], ['rs', 250, 200], ['rt', 250, 238], ['rt_dst', 270, 238], ['rd_dst', 250, 308], ['imm', 250, 392],
  ['op_ctrl', 250, 125], ['pc4_badd', 570, 46], ['shift_in', 470, 322], ['rd2_dm', 484, 300], ['alu_wb', 650, 265],
];

type Variant = 'compact' | 'full';

/** Horizontal extent of each unit, so a narrow screen can scroll the step's subject into view. */
const UNIT_X: Record<string, [number, number]> = {
  pc: [30, 70], add4: [110, 150], im: [110, 210], ctrl: [284, 376], regdst: [290, 304], reg: [330, 460], sext: [344, 436],
  shift: [518, 562], badd: [590, 630], alusrc: [500, 514], alu: [560, 620], and: [660, 686], pcsrc: [700, 716],
  dm: [690, 800], memtoreg: [840, 854], hilo: [566, 614],
};
const ALWAYS = new Set(['pc', 'add4', 'im', 'ctrl', 'pcsrc']);

function Unit({ id, on, children, ctl = false }: { id: string; on: boolean; children: React.ReactNode; ctl?: boolean }) {
  return <g data-unit={id} className={on ? (ctl ? 'unit ctl' : 'unit') : 'unit idle'}>{children}</g>;
}

function Label({ x, y, on, children, sm = false, anchor = 'middle', ctl = false }: { x: number; y: number; on: boolean; children: React.ReactNode; sm?: boolean; anchor?: 'start' | 'middle' | 'end'; ctl?: boolean }) {
  return <text x={x} y={y} textAnchor={anchor} className={`ulabel${sm ? ' sm' : ''}${on ? (ctl ? ' ctl' : '') : ' idle'}`}>{children}</text>;
}

function Stub({ d, on, label, x, y, value }: { d: string; on: boolean; label: string; x: number; y: number; value: string }) {
  return (
    <g>
      <path d={d} className={on ? 'stub on' : 'stub'} />
      <text x={x} y={y} textAnchor="middle" className={on ? 'sig on' : 'sig'}>{label} {value}</text>
    </g>
  );
}

export default function DatapathFigure({ decoded, act, variant, inkKey, figureNo = 1 }: { decoded: Decoded | null; act: Activation | null; variant: Variant; inkKey: number; figureNo?: number }) {
  const on = (u: string) => !!act?.units.has(u);
  const w = (id: string) => !!act?.wires.has(id);
  const full = variant === 'full';
  const c: Control | null = act?.control ?? null;
  const sig = (k: keyof Control) => (c ? String(c[k]) : '–');
  const asserted = (k: keyof Control) => c?.[k] === 1;

  const scroller = useRef<HTMLDivElement>(null);
  const [edges, setEdges] = useState({ left: false, right: false });
  const measure = useCallback(() => {
    const el = scroller.current;
    if (!el) return;
    setEdges({ left: el.scrollLeft > 4, right: el.scrollLeft + el.clientWidth < el.scrollWidth - 4 });
  }, []);
  useEffect(() => {
    const el = scroller.current;
    if (!el) return;
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    return () => ro.disconnect();
  }, [measure]);
  // On a narrow screen, bring the units this step uses into view.
  useEffect(() => {
    const el = scroller.current;
    if (!el || !act || el.scrollWidth <= el.clientWidth + 4) return;
    const xs = [...act.units].filter((u) => !ALWAYS.has(u)).flatMap((u) => UNIT_X[u] ?? []);
    const [lo, hi] = xs.length ? [Math.min(...xs), Math.max(...xs)] : [30, 376];
    const scale = el.scrollWidth / 940;
    const target = ((lo + hi) / 2) * scale - el.clientWidth / 2;
    const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    el.scrollTo({ left: Math.max(0, target), behavior: reduce ? 'auto' : 'smooth' });
  }, [act, inkKey]);
  const fade = edges.left && edges.right ? 'linear-gradient(to right, transparent, black 7%, black 93%, transparent)'
    : edges.right ? 'linear-gradient(to right, black 90%, transparent)' : edges.left ? 'linear-gradient(to right, transparent, black 10%)' : undefined;

  return (
    <figure className="m-0 flex flex-col gap-2 min-w-0">
      <div ref={scroller} onScroll={measure} className="overflow-x-auto -mx-1 px-1" style={fade ? { maskImage: fade, WebkitMaskImage: fade } : undefined}
        tabIndex={edges.left || edges.right ? 0 : undefined} aria-label={edges.left || edges.right ? 'Datapath figure, scrolls sideways' : undefined}>
      <svg viewBox="0 0 940 440" className={`fig ${full ? 'full min-w-[720px] md:min-w-0' : 'compact min-w-[600px] sm:min-w-0'} w-full h-auto ${full ? '' : 'max-h-[300px]'}`} role="img"
        aria-label={act ? `Single-cycle datapath for ${decoded?.text ?? 'the next instruction'}. ${act.caption}` : 'Single-cycle datapath, idle'}>
        {/* idle wiring first, active wiring painted over it */}
        <g>
          {Object.entries(WIRES).map(([id, d]) => <path key={id} d={d} className="wire" />)}
        </g>
        <g key={inkKey}>
          {Object.entries(WIRES).filter(([id]) => w(id)).map(([id, d]) => (
            <path key={id} d={d} pathLength={1} className="wire on ink-in" />
          ))}
          {JUNCTIONS.filter(([id]) => w(id)).map(([id, x, y]) => <circle key={id + x} cx={x} cy={y} r={3.2} className="dot" />)}
        </g>
        <text x={88} y={69} className="sig">4</text>

        <Unit id="pc" on={on('pc')}><rect x={30} y={200} width={40} height={90} rx={2} /></Unit>
        <Label x={50} y={250} on={on('pc')}>PC</Label>

        <Unit id="add4" on={on('add4')}><path d="M110 14 L150 30 L150 62 L110 78 L110 54 L118 46 L110 38 Z" /></Unit>
        <Label x={full ? 134 : 132} y={full ? 51 : 53} on={on('add4')} sm={full}>{full ? 'Add' : '+'}</Label>

        <Unit id="im" on={on('im')}><rect x={110} y={185} width={100} height={120} rx={2} className="shade" /></Unit>
        <Label x={160} y={241} on={on('im')} sm>{full ? 'Instruction' : 'Instr.'}</Label>
        <Label x={160} y={257} on={on('im')} sm>memory</Label>

        <Unit id="ctrl" on={on('ctrl')} ctl><ellipse cx={330} cy={125} rx={46} ry={24} /></Unit>
        <Label x={330} y={130} on={on('ctrl')} ctl>Control</Label>

        <Unit id="regdst" on={on('regdst')}><rect x={290} y={274} width={14} height={44} rx={7} /></Unit>

        <Unit id="reg" on={on('reg')}><rect x={330} y={180} width={130} height={170} rx={2} className="shade" /></Unit>
        <Label x={395} y={268} on={on('reg')}>Registers</Label>
        {full && (
          <g>
            <Label x={337} y={204} on={on('reg')} sm anchor="start">rs</Label>
            <Label x={337} y={242} on={on('reg')} sm anchor="start">rt</Label>
            <Label x={337} y={300} on={on('reg')} sm anchor="start">write reg</Label>
            <Label x={337} y={334} on={on('reg')} sm anchor="start">write data</Label>
            <Label x={454} y={211} on={on('reg')} sm anchor="end">data 1</Label>
            <Label x={454} y={296} on={on('reg')} sm anchor="end">data 2</Label>
          </g>
        )}

        <Unit id="sext" on={on('sext')}><ellipse cx={390} cy={392} rx={46} ry={16} /></Unit>
        <Label x={390} y={396} on={on('sext')} sm>{full ? 'Sign-extend' : 'Sign-ext.'}</Label>

        <Unit id="shift" on={on('shift')}><ellipse cx={540} cy={140} rx={22} ry={13} /></Unit>
        <Label x={540} y={144} on={on('shift')} sm>≪ 2</Label>

        <Unit id="badd" on={on('badd')}><path d="M590 56 L630 72 L630 104 L590 120 L590 96 L598 88 L590 80 Z" /></Unit>
        <Label x={full ? 614 : 612} y={full ? 92 : 94} on={on('badd')} sm={full}>{full ? 'Add' : '+'}</Label>

        <Unit id="alusrc" on={on('alusrc')}><rect x={500} y={290} width={14} height={44} rx={7} /></Unit>

        <Unit id="alu" on={on('alu')}><path d="M560 190 L620 225 L620 305 L560 340 L560 280 L575 265 L560 250 Z" className="shade" /></Unit>
        <Label x={596} y={270} on={on('alu')}>ALU</Label>

        <Unit id="and" on={on('and')} ctl><path d="M660 150 H673 A13 13 0 0 1 673 176 H660 Z" /></Unit>

        <Unit id="pcsrc" on={on('pcsrc')}><rect x={700} y={30} width={16} height={100} rx={8} /></Unit>

        <Unit id="dm" on={on('dm')}><rect x={690} y={210} width={110} height={170} rx={2} className="shade" /></Unit>
        <Label x={745} y={287} on={on('dm')} sm>Data</Label>
        <Label x={745} y={303} on={on('dm')} sm>memory</Label>

        <Unit id="memtoreg" on={on('memtoreg')}><rect x={840} y={256} width={14} height={60} rx={7} /></Unit>

        <Unit id="hilo" on={on('hilo')}><rect x={566} y={372} width={48} height={30} rx={2} /></Unit>
        <Label x={590} y={391} on={on('hilo')} sm>HI LO</Label>

        {/* control signals into each unit (blue when asserted) */}
        {full && c && (
          <g>
            <Stub d="M297 262 V274" on={asserted('RegDst')} label="RegDst" value={sig('RegDst')} x={297} y={256} />
            <Stub d="M395 166 V180" on={asserted('RegWrite')} label="RegWrite" value={sig('RegWrite')} x={402} y={162} />
            <Stub d="M507 278 V290" on={asserted('ALUSrc')} label="ALUSrc" value={sig('ALUSrc')} x={512} y={272} />
            <Stub d="M576 180 V199" on={c.ALUOp !== 'X'} label="ALUOp" value={sig('ALUOp')} x={590} y={176} />
            <Stub d="M720 196 V210" on={asserted('MemWrite')} label="MemWrite" value={sig('MemWrite')} x={718} y={192} />
            <Stub d="M782 196 V210" on={asserted('MemRead')} label="MemRead" value={sig('MemRead')} x={790} y={180} />
            <Stub d="M847 244 V256" on={asserted('MemtoReg')} label="MemtoReg" value={sig('MemtoReg')} x={850} y={240} />
            <Stub d="M666 138 V150" on={asserted('Branch')} label="Branch" value={sig('Branch')} x={662} y={134} />
            <path d="M686 163 H708 V130" className={asserted('Branch') ? 'stub on' : 'stub'} />
          </g>
        )}

        {full && act && (
          <g>
            {act.values.rs && <text x={516} y={207} textAnchor="middle" className="val">{act.values.rs}</text>}
            {act.values.imm && <text x={300} y={384} textAnchor="middle" className="val">{act.values.imm}</text>}
            {act.values.alu && <text x={655} y={256} textAnchor="middle" className="val" style={{ fontSize: 10 }}>{act.values.alu}</text>}
            {act.values.rt && decoded && (decoded.klass === 'store') && <text x={600} y={344} textAnchor="middle" className="val">{act.values.rt}</text>}
            {act.values.mem && <text x={745} y={336} textAnchor="middle" className="val">reads {act.values.mem}</text>}
            {act.values.wb && <text x={258} y={290} textAnchor="end" className="val">$ra ← {act.values.wb}</text>}
            {act.values.next && <text x={24} y={322} className="val">next {act.values.next}</text>}
          </g>
        )}
      </svg>
      </div>
      {(edges.left || edges.right) && (
        <p className="m-0 flex items-center gap-1.5 text-[12.5px] text-ink-3"><MoveHorizontal size={14} aria-hidden="true" />Swipe the figure sideways for the rest of the datapath.</p>
      )}
      <figcaption className="caption max-w-[78ch]">
        <b>Figure {figureNo}.</b>{' '}
        {act && decoded ? act.caption : 'The single-cycle datapath. Load a program and step to see which units and wires carry each instruction.'}
        {full && <span className="block mt-1 text-[13px] text-ink-3">Black wires carry this instruction; grey ones idle. Control lines are blue when asserted.</span>}
      </figcaption>
    </figure>
  );
}
