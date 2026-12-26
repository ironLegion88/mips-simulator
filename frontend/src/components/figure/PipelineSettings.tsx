'use client';

import { NumberField, SelectField } from '@/components/ui/Fields';
import { useStudio } from '@/lib/store';
import type { ConfigPatch, SimConfig } from '@/lib/types';

const PREDICTORS: { value: SimConfig['predictor']; label: string }[] = [
  { value: 'not-taken', label: 'Always not taken' },
  { value: 'taken', label: 'Always taken' },
  { value: '1bit', label: '1-bit history' },
  { value: '2bit', label: '2-bit saturating' },
];
const BRANCH_STAGES = (['ID', 'EX', 'MEM'] as const).map((s) => ({ value: s, label: s }));

const set = (c: ConfigPatch) => useStudio.getState().setConfig(c);

/** What the timing of the pipeline depends on, apart from the caches. A setting that the simulator does not have is left out. */
export default function PipelineSettings() {
  const cfg = useStudio((s) => s.sim?.config);
  if (!cfg) return null;
  return (
    <div className="flex flex-wrap items-end gap-x-4 gap-y-3">
      <label className="inline-flex items-center gap-2 h-9 text-[13.5px] cursor-pointer">
        <input type="checkbox" checked={cfg.forwarding} onChange={(e) => void set({ forwarding: e.target.checked })} className="w-4 h-4 accent-[var(--plate)]" />
        Forwarding
      </label>
      <SelectField label="Branch predictor" value={cfg.predictor} options={PREDICTORS} onChange={(predictor) => void set({ predictor })} />
      {cfg.branch_stage && <SelectField label="Branches resolved in" value={cfg.branch_stage} options={BRANCH_STAGES} onChange={(branch_stage) => void set({ branch_stage })} />}
      {cfg.ex_cycles && (
        <>
          <div className="w-28"><NumberField label="Cycles to multiply" value={cfg.ex_cycles.multiply} min={1} max={100} onChange={(multiply) => set({ ex_cycles: { multiply } })} /></div>
          <div className="w-28"><NumberField label="Cycles to divide" value={cfg.ex_cycles.divide} min={1} max={100} onChange={(divide) => set({ ex_cycles: { divide } })} /></div>
        </>
      )}
    </div>
  );
}
