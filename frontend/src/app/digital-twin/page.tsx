'use client';

import { Suspense, useMemo, useState } from 'react';
import dynamic from 'next/dynamic';
import Link from 'next/link';
import { useQuery } from '@tanstack/react-query';
import { ArrowLeft, CheckCircle2, Eye, Layers, Lock, RotateCw, ShieldCheck } from 'lucide-react';
import { useSearchParams } from 'next/navigation';
import { Button } from '@/components/ui/button';
import { Pill } from '@/components/ui/pill';
import { fetchJobs } from '@/lib/api';
import { useAuth } from '@/lib/auth-context';
import { sha256Hex, useDemoStore } from '@/lib/demo-store';
import { DigitalTwinInspection, ThreeLockStatus } from '@/lib/types';
import { formatGrams } from '@/lib/utils';
import type { TwinViewMode } from '@/components/three/DigitalTwinStudio3D';

const DigitalTwinStudio3D = dynamic(() => import('@/components/three/DigitalTwinStudio3D'), {
  ssr: false,
  loading: () => (
    <div className="flex h-[430px] w-full items-center justify-center rounded-2xl border border-white/[0.08] bg-[#0b0b0e] md:h-[500px]">
      <span className="font-mono text-[11px] uppercase tracking-widest text-[#98938a]">
        Loading 3D Digital Twin...
      </span>
    </div>
  ),
});

function inferDesignType(designName: string): 'pendant' | 'jhumka' | 'kada' {
  const lower = designName.toLowerCase();
  if (lower.includes('jhumka')) return 'jhumka';
  if (lower.includes('kada') || lower.includes('bangle')) return 'kada';
  return 'pendant';
}

function lockTone(status: ThreeLockStatus) {
  if (status === 'PASS') return 'forest';
  if (status === 'WARNING') return 'gold';
  return 'oxblood';
}

function DigitalTwinContent() {
  const searchParams = useSearchParams();
  const initialJobId = searchParams.get('jobId');
  const { token } = useAuth();
  const { jobs: demoJobs, saveDigitalTwinInspection } = useDemoStore();

  const jobsQuery = useQuery({
    queryKey: ['twin-jobs', token],
    queryFn: () => fetchJobs(token!, { limit: 50 }),
    enabled: Boolean(token),
    retry: 0,
  });

  const normalizedJobs = useMemo(() => {
    const backendJobs = jobsQuery.data?.items || [];
    if (backendJobs.length > 0) {
      return backendJobs.map((j) => ({
        id: j.id,
        job_code: j.job_code,
        karigar_name: j.karigar_name,
        design_name: j.design_name,
        purity_karat: j.purity_karat,
        issued_gold_g: Number(j.issued_gold_g),
        expected_min_g: Number(j.expected_min_g),
        expected_max_g: Number(j.expected_max_g),
        wastage_allowance_g: Number(j.wastage_allowance_g),
        returned_piece_g: j.returned_piece_g != null ? Number(j.returned_piece_g) : null,
        signed_variance_g: j.signed_variance_g != null ? Number(j.signed_variance_g) : null,
        handover_confirmed_at: j.created_at,
        return_confirmed_at: j.updated_at,
      }));
    }
    return demoJobs;
  }, [jobsQuery.data, demoJobs]);

  const [selectedJobId, setSelectedJobId] = useState<string>(initialJobId || '');
  const [viewMode, setViewMode] = useState<TwinViewMode>('heatmap');
  const [wireframe, setWireframe] = useState(false);
  const [autoSpin, setAutoSpin] = useState(true);
  const [toleranceMm, setToleranceMm] = useState(0.35);
  const [saving, setSaving] = useState(false);
  const [localSeal, setLocalSeal] = useState<DigitalTwinInspection | null>(null);

  const selectedJob =
    normalizedJobs.find((j) => j.id === (selectedJobId || initialJobId)) || normalizedJobs[0];

  const computedPreview = useMemo(() => {
    if (!selectedJob) return null;
    const variance = Math.abs(selectedJob.signed_variance_g ?? 0.25);
    const devAmp = Number(Math.max(0.18, Math.min(0.95, 0.2 + variance * 0.42)).toFixed(2));
    const maxDev = Number((devAmp * 1.18).toFixed(3));
    const meanDev = Number((devAmp * 0.46).toFixed(3));
    const rmsDev = Number((devAmp * 0.58).toFixed(3));
    const withinPct = Number(Math.max(58, Math.min(99.2, 100 - (devAmp / toleranceMm) * 18)).toFixed(1));

    const shapeStatus: ThreeLockStatus =
      maxDev <= toleranceMm ? 'PASS' : maxDev <= toleranceMm * 1.45 ? 'WARNING' : 'FAIL';

    const returnedG = selectedJob.returned_piece_g ?? selectedJob.expected_max_g;
    const expectedMidG = (selectedJob.expected_min_g + selectedJob.expected_max_g) / 2;
    const volRatio = expectedMidG > 0 ? returnedG / expectedMidG : 1;
    const volumeStatus: ThreeLockStatus =
      returnedG >= selectedJob.expected_min_g && returnedG <= selectedJob.expected_max_g
        ? 'PASS'
        : Math.abs(returnedG - expectedMidG) <= selectedJob.wastage_allowance_g + 0.7
        ? 'WARNING'
        : 'FAIL';

    const metalStatus: ThreeLockStatus =
      selectedJob.signed_variance_g === null
        ? 'WARNING'
        : Math.abs(selectedJob.signed_variance_g) <= selectedJob.wastage_allowance_g
        ? 'PASS'
        : Math.abs(selectedJob.signed_variance_g) <= selectedJob.wastage_allowance_g * 2
        ? 'WARNING'
        : 'FAIL';

    const overall: ThreeLockStatus =
      shapeStatus === 'FAIL' || volumeStatus === 'FAIL' || metalStatus === 'FAIL'
        ? 'FAIL'
        : shapeStatus === 'WARNING' || volumeStatus === 'WARNING' || metalStatus === 'WARNING'
        ? 'WARNING'
        : 'PASS';

    return {
      devAmp,
      maxDev,
      meanDev,
      rmsDev,
      withinPct,
      volRatio,
      shapeStatus,
      volumeStatus,
      metalStatus,
      overall,
    };
  }, [selectedJob, toleranceMm]);

  const handleRunInspection = async (confirm = false) => {
    if (!selectedJob || !computedPreview) return;
    setSaving(true);
    try {
      const now = new Date().toISOString();
      const reportHash = await sha256Hex(
        JSON.stringify({
          job_code: selectedJob.job_code,
          maxDev: computedPreview.maxDev,
          toleranceMm,
          overall: computedPreview.overall,
          now,
        })
      );

      const inspection: DigitalTwinInspection = {
        inspection_id: `DT-${selectedJob.job_code}-${Date.now().toString(36).toUpperCase().slice(-4)}`,
        job_id: selectedJob.id,
        job_code: selectedJob.job_code,
        cad_model: {
          file_name: `${selectedJob.job_code.toLowerCase()}_cad_master.stl`,
          format: 'PROCEDURAL_DEMO',
          source_kind: 'CAD_DESIGN',
          dimensions_mm: { x: 28.4, y: 34.2, z: 8.6 },
          volume_cm3: Number((selectedJob.expected_max_g / 17.6).toFixed(3)),
          vertex_count: 4680,
          triangle_count: 9320,
          uploaded_at: selectedJob.handover_confirmed_at || now,
        },
        as_made_model: {
          file_name: `${selectedJob.job_code.toLowerCase()}_as_made_scan.obj`,
          format: 'PROCEDURAL_DEMO',
          source_kind: 'SIMULATED_DEMO',
          dimensions_mm: { x: 28.1, y: 33.9, z: 8.4 },
          volume_cm3: Number(((selectedJob.returned_piece_g ?? selectedJob.expected_min_g) / 17.6).toFixed(3)),
          vertex_count: 4680,
          triangle_count: 9320,
          uploaded_at: selectedJob.return_confirmed_at || now,
        },
        deviation: {
          min_deviation_mm: 0.012,
          max_deviation_mm: computedPreview.maxDev,
          mean_abs_deviation_mm: computedPreview.meanDev,
          rms_deviation_mm: computedPreview.rmsDev,
          within_tolerance_pct: computedPreview.withinPct,
          missing_material_pct: Number((100 - computedPreview.withinPct).toFixed(1)),
          excess_material_pct: 1.4,
          tolerance_mm: toleranceMm,
        },
        shape_lock: {
          lock_name: 'Shape Lock',
          result_label: computedPreview.shapeStatus === 'PASS' ? 'Contour Aligned' : 'Review Surface Band',
          measured_value: `${computedPreview.maxDev.toFixed(3)} mm max`,
          expected_value: `≤ ${toleranceMm.toFixed(2)} mm`,
          tolerance: `±${toleranceMm.toFixed(2)} mm`,
          status: computedPreview.shapeStatus,
          explanation: 'Simulated CAD-to-scan deviation check against tolerance band.',
          score_pct: computedPreview.withinPct,
        },
        volume_lock: {
          lock_name: 'Volume Lock',
          result_label: computedPreview.volumeStatus === 'PASS' ? 'Band Matched' : 'Mass Band Review',
          measured_value: formatGrams(selectedJob.returned_piece_g ?? selectedJob.expected_max_g),
          expected_value: `${selectedJob.expected_min_g.toFixed(1)}–${selectedJob.expected_max_g.toFixed(1)} g`,
          tolerance: `±${selectedJob.wastage_allowance_g.toFixed(2)} g`,
          status: computedPreview.volumeStatus,
          explanation: 'Compares returned ornament mass against expected finished-weight envelope.',
          score_pct: Number(Math.min(100, computedPreview.volRatio * 100).toFixed(1)),
        },
        metal_lock: {
          lock_name: 'Metal Lock',
          result_label: computedPreview.metalStatus === 'PASS' ? 'Allowance Balanced' : 'Joint Review Flag',
          measured_value:
            selectedJob.signed_variance_g !== null
              ? `${selectedJob.signed_variance_g.toFixed(3)} g var`
              : 'Pending Return',
          expected_value: `≤ ${selectedJob.wastage_allowance_g.toFixed(3)} g`,
          tolerance: `${selectedJob.purity_karat} Mass Balance`,
          status: computedPreview.metalStatus,
          explanation: 'Mass-conservation accounting across issued gold, returned ornament, scrap, and process loss.',
          score_pct: computedPreview.metalStatus === 'PASS' ? 98.5 : 74.0,
        },
        overall_status: computedPreview.overall,
        engine_source: 'LOCAL_ENGINE',
        inspected_at: now,
        report_hash: reportHash,
      };

      setLocalSeal(inspection);
      await saveDigitalTwinInspection(selectedJob.id, inspection, confirm);
    } finally {
      setSaving(false);
    }
  };

  if (!selectedJob || !computedPreview) return null;

  return (
    <div className="space-y-8">
      <section className="hairline-b flex flex-wrap items-end justify-between gap-4 pb-5">
        <div>
          <div className="eyebrow mb-2 text-[#e7cc78]">TOLATWIN · 3D DIGITAL TWIN</div>
          <h1 className="font-editorial text-[34px] font-medium tracking-[-0.02em] text-[#f5f3ee] md:text-[42px]">
            CAD-to-As-Made <span className="italic text-[#e7cc78]">Verification.</span>
          </h1>
          <p className="mt-2 max-w-2xl text-[13px] text-[#98938a]">
            Interactive 3D geometry preview paired with live Karigar job mass-balance figures.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button variant="secondary" size="sm" asChild>
            <Link href="/jobs">
              <ArrowLeft size={13} /> Karigar Works
            </Link>
          </Button>
          <Pill tone="gold">3D MESH PREVIEW</Pill>
        </div>
      </section>

      <div className="grid gap-6 xl:grid-cols-[1.35fr_0.65fr]">
        <div className="space-y-4">
          <div className="atelier-surface flex flex-wrap items-center justify-between gap-3 p-3">
            <div className="flex flex-wrap gap-1.5">
              {(
                [
                  { id: 'heatmap', label: 'Deviation Heatmap' },
                  { id: 'overlay', label: 'Overlay' },
                  { id: 'cad', label: 'CAD Master' },
                  { id: 'as_made', label: 'As-Made' },
                ] as { id: TwinViewMode; label: string }[]
              ).map((m) => (
                <button
                  key={m.id}
                  type="button"
                  onClick={() => setViewMode(m.id)}
                  className={`rounded-lg border px-3 py-1.5 text-[11px] font-medium transition ${
                    viewMode === m.id
                      ? 'border-[#d4af37]/60 bg-[#d4af37]/15 text-[#f4e2a8]'
                      : 'border-white/[0.08] bg-transparent text-[#98938a] hover:text-white'
                  }`}
                >
                  {m.label}
                </button>
              ))}
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => setWireframe((v) => !v)}
                className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-[11px] ${
                  wireframe ? 'border-[#d4af37]/60 bg-[#d4af37]/15 text-[#f4e2a8]' : 'border-white/[0.08] text-[#98938a]'
                }`}
              >
                <Layers size={12} /> Wireframe
              </button>
              <button
                type="button"
                onClick={() => setAutoSpin((v) => !v)}
                className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-[11px] ${
                  autoSpin ? 'border-[#d4af37]/60 bg-[#d4af37]/15 text-[#f4e2a8]' : 'border-white/[0.08] text-[#98938a]'
                }`}
              >
                <RotateCw size={12} /> Spin
              </button>
            </div>
          </div>

          <DigitalTwinStudio3D
            designType={inferDesignType(selectedJob.design_name)}
            viewMode={viewMode}
            wireframe={wireframe}
            autoSpin={autoSpin}
            deviationAmplitudeMm={computedPreview.devAmp}
            toleranceMm={toleranceMm}
          />
        </div>

        <div className="space-y-5">
          <div className="atelier-surface space-y-4 p-5">
            <div className="flex items-center justify-between">
              <div className="eyebrow">JOB CARD</div>
              <Pill tone={lockTone(computedPreview.overall)}>{computedPreview.overall}</Pill>
            </div>

            <select
              className="atelier-input text-[13px] font-medium"
              value={selectedJob.id}
              onChange={(e) => setSelectedJobId(e.target.value)}
              aria-label="Select karigar job card"
            >
              {normalizedJobs.map((j) => (
                <option key={j.id} value={j.id}>
                  {j.job_code} — {j.design_name}
                </option>
              ))}
            </select>

            <div className="grid grid-cols-2 gap-3 border-y border-white/[0.08] py-3 text-[12px]">
              <div>
                <div className="eyebrow">ISSUED</div>
                <div className="tabular-nums mt-1 font-medium text-[#f5f3ee]">
                  {formatGrams(selectedJob.issued_gold_g)}
                </div>
              </div>
              <div>
                <div className="eyebrow">RETURNED</div>
                <div className="tabular-nums mt-1 font-medium text-[#e7cc78]">
                  {selectedJob.returned_piece_g !== null ? formatGrams(selectedJob.returned_piece_g) : 'Pending'}
                </div>
              </div>
              <div>
                <div className="eyebrow">MAX DEVIATION</div>
                <div className="tabular-nums mt-1 font-medium text-[#f5f3ee]">
                  {computedPreview.maxDev.toFixed(3)} mm
                </div>
              </div>
              <div>
                <div className="eyebrow">WITHIN BAND</div>
                <div className="tabular-nums mt-1 font-medium text-[#7be0b1]">{computedPreview.withinPct}%</div>
              </div>
            </div>

            <div>
              <div className="mb-1.5 flex items-center justify-between text-[11px]">
                <span className="text-[#98938a]">Tolerance Threshold</span>
                <span className="mono text-[#e7cc78]">±{toleranceMm.toFixed(2)} mm</span>
              </div>
              <input
                type="range"
                min="0.15"
                max="0.60"
                step="0.05"
                value={toleranceMm}
                onChange={(e) => setToleranceMm(Number(e.target.value))}
                className="w-full accent-[#d4af37]"
              />
            </div>
          </div>

          <div className="atelier-surface space-y-3 p-5">
            <div className="flex items-center gap-2 border-b border-white/[0.08] pb-3">
              <Lock size={14} className="text-[#e7cc78]" />
              <span className="font-editorial text-[20px] font-medium text-[#f5f3ee]">Three-Lock Check</span>
            </div>

            {[
              { name: 'Shape Lock', status: computedPreview.shapeStatus, detail: `${computedPreview.maxDev.toFixed(3)} mm max` },
              { name: 'Volume Lock', status: computedPreview.volumeStatus, detail: `${selectedJob.expected_min_g.toFixed(1)}–${selectedJob.expected_max_g.toFixed(1)} g band` },
              {
                name: 'Metal Lock',
                status: computedPreview.metalStatus,
                detail: selectedJob.signed_variance_g !== null ? `${selectedJob.signed_variance_g.toFixed(3)} g variance` : 'Pending return',
              },
            ].map((lock) => (
              <div key={lock.name} className="flex items-center justify-between rounded-lg border border-white/[0.07] bg-white/[0.02] px-3 py-2.5">
                <div>
                  <div className="text-[12px] font-medium text-[#f5f3ee]">{lock.name}</div>
                  <div className="text-[11px] text-[#8f8a81]">{lock.detail}</div>
                </div>
                <Pill tone={lockTone(lock.status)}>{lock.status}</Pill>
              </div>
            ))}

            <div className="flex flex-col gap-2 pt-2">
              <Button onClick={() => void handleRunInspection(false)} disabled={saving} variant="secondary">
                <Eye size={14} /> Record Check
              </Button>
              <Button onClick={() => void handleRunInspection(true)} disabled={saving}>
                <ShieldCheck size={14} /> Confirm &amp; Seal Preview
              </Button>
            </div>

            {localSeal && (
              <div className="rounded-lg border border-[#3d9c72]/35 bg-[#123325]/50 p-3 text-[11px] text-[#7be0b1]">
                <div className="flex items-center gap-1.5 font-medium">
                  <CheckCircle2 size={13} /> Sealed: {localSeal.inspection_id}
                </div>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

export default function DigitalTwinPage() {
  return (
    <Suspense
      fallback={
        <div className="atelier-surface p-10 text-center font-mono text-xs uppercase tracking-widest text-[#98938a]">
          Initializing 3D Studio...
        </div>
      }
    >
      <DigitalTwinContent />
    </Suspense>
  );
}
