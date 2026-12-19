'use client';

import { Suspense, useEffect, useRef, useState } from 'react';
import dynamic from 'next/dynamic';
import Link from 'next/link';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  ArrowLeft,
  CheckCircle2,
  FileBox,
  FileCheck2,
  Layers,
  Lock,
  RotateCw,
  Scale,
  Settings2,
  Upload,
  X,
} from 'lucide-react';
import { useSearchParams } from 'next/navigation';
import { Button } from '@/components/ui/button';
import { Pill } from '@/components/ui/pill';
import {
  deleteDigitalTwinDocumentApi,
  fetchAuthenticatedGlbUrl,
  fetchCadModels,
  fetchDigitalTwinDocuments,
  fetchDigitalTwinInspections,
  fetchJobs,
  loadExampleCadModelsApi,
  makeIdempotencyKey,
  retryCadModelApi,
  runDigitalTwinCompareApi,
  uploadCadModelApi,
  uploadDigitalTwinDocumentApi,
} from '@/lib/api';
import { useAuth } from '@/lib/auth-context';
import { CadRoleKind, DigitalTwinDocumentKind, LockCheckStatus } from '@/lib/types';
import { formatGrams } from '@/lib/utils';
import type {
  ClientGeometryStats,
  MeshRenderStyle,
  PresentationMaterial,
  TwinViewMode,
} from '@/components/three/DigitalTwinStudio3D';

const DigitalTwinStudio3D = dynamic(() => import('@/components/three/DigitalTwinStudio3D'), {
  ssr: false,
  loading: () => (
    <div className="flex h-[460px] w-full items-center justify-center rounded-2xl border border-white/[0.08] bg-[#0b0b0e] md:h-[560px]">
      <span className="font-mono text-[11px] uppercase tracking-widest text-[#98938a]">
        Initializing 3D Viewport...
      </span>
    </div>
  ),
});

function lockTone(status: LockCheckStatus) {
  if (status === 'PASS') return 'forest';
  if (status === 'WARNING') return 'gold';
  if (status === 'FAIL' || status === 'INVALID_MESH') return 'oxblood';
  return 'neutral';
}

const SUPPORTED_CAD_EXTENSIONS = new Set([
  '.step',
  '.stp',
  '.igs',
  '.iges',
  '.stl',
  '.obj',
  '.glb',
  '.gltf',
  '.3dm',
]);
const MAX_CAD_BYTES = 50 * 1024 * 1024;

function formatFileSize(bytes: number): string {
  if (bytes >= 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
  return `${Math.max(1, Math.round(bytes / 1024))} KB`;
}

function DigitalTwinContent() {
  const searchParams = useSearchParams();
  const initialJobId = searchParams.get('jobId') || '';
  const { token, role, principal } = useAuth();
  const queryClient = useQueryClient();
  const canUpload = ['owner', 'manager', 'staff', 'karigar'].includes(role);

  const [selectedJobId, setSelectedJobId] = useState<string>(initialJobId);
  const [selectedCadId, setSelectedCadId] = useState<string>('');
  const [selectedAsMadeId, setSelectedAsMadeId] = useState<string>('');
  const [viewMode, setViewMode] = useState<TwinViewMode>('3d');
  const [materialPreset, setMaterialPreset] = useState<PresentationMaterial>('gold');
  const [renderStyle, setRenderStyle] = useState<MeshRenderStyle>('solid');
  const [autoSpin, setAutoSpin] = useState(true);
  const [toleranceMm, setToleranceMm] = useState(0.35);
  const [selectedComponent, setSelectedComponent] = useState<string | null>(null);

  // Metal Lock & Inspection Setup inputs
  const [alloyCode, setAlloyCode] = useState<string>('22K');
  const [measuredMassG, setMeasuredMassG] = useState<string>('');
  const [showInspectionSetup, setShowInspectionSetup] = useState(false);
  const [expectedVolumeCm3, setExpectedVolumeCm3] = useState<string>('');
  const [permittedVolDevPct, setPermittedVolDevPct] = useState<number>(5.0);
  const [expectedMetalType, setExpectedMetalType] = useState<'GOLD' | 'SILVER' | 'PLATINUM'>('GOLD');
  const [expectedPurity, setExpectedPurity] = useState<string>('22K');
  const [selectedMaterialCertId, setSelectedMaterialCertId] = useState<string>('');
  const [selectedAssayReportId, setSelectedAssayReportId] = useState<string>('');
  const [docUploadingKind, setDocUploadingKind] = useState<DigitalTwinDocumentKind | null>(null);
  const [setupError, setSetupError] = useState<string | null>(null);

  // Upload states
  const [showUploadPanel, setShowUploadPanel] = useState(false);
  const [uploadRole, setUploadRole] = useState<CadRoleKind>('CAD_MASTER');
  const [unitSystem, setUnitSystem] = useState<'mm' | 'cm' | 'in'>('mm');
  const [uploadProgress, setUploadProgress] = useState<number | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [compareError, setCompareError] = useState<string | null>(null);
  const [uploadSuccess, setUploadSuccess] = useState<string | null>(null);
  const [lastFile, setLastFile] = useState<{ file: File; kind: CadRoleKind; idempotencyKey: string } | null>(null);
  const [dragActive, setDragActive] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  // Authenticated GLB Blob URLs
  const [cadGlbUrl, setCadGlbUrl] = useState<string | null>(null);
  const [asMadeGlbUrl, setAsMadeGlbUrl] = useState<string | null>(null);
  const [heatmapGlbUrl, setHeatmapGlbUrl] = useState<string | null>(null);
  const [glbLoading, setGlbLoading] = useState(false);
  const [glbError, setGlbError] = useState<string | null>(null);
  const [measuredFallback, setMeasuredFallback] = useState<ClientGeometryStats | null>(null);
  const pollStartRef = useRef<number | null>(null);
  const [pollTimedOut, setPollTimedOut] = useState(false);

  useEffect(() => {
    if (typeof window === 'undefined' || !principal?.store_id) return;
    const savedCad = window.sessionStorage.getItem(`jp_dt_cad_${principal.store_id}`);
    const savedScan = window.sessionStorage.getItem(`jp_dt_asmade_${principal.store_id}`);
    if (savedCad) setSelectedCadId((prev) => prev || savedCad);
    if (savedScan) setSelectedAsMadeId((prev) => prev || savedScan);
  }, [principal?.store_id]);

  const jobsQuery = useQuery({
    queryKey: ['dt-jobs', token],
    queryFn: () => fetchJobs(token!, { limit: 100 }),
    enabled: Boolean(token),
    retry: 0,
  });

  const modelsQuery = useQuery({
    queryKey: ['dt-models', token],
    queryFn: () => fetchCadModels(token!),
    enabled: Boolean(token),
    refetchInterval: (query) => {
      if (query.state.status === 'error' || query.state.errorUpdateCount >= 3) {
        return false;
      }
      const items = query.state.data?.items || [];
      const hasPending = items.some((m) => m.status === 'QUEUED' || m.status === 'PROCESSING');
      if (!hasPending) {
        pollStartRef.current = null;
        return false;
      }
      if (pollStartRef.current === null) {
        pollStartRef.current = Date.now();
      }
      if (Date.now() - pollStartRef.current > 180_000) {
        return false;
      }
      return 2000;
    },
    retry: 0,
  });

  useEffect(() => {
    const items = modelsQuery.data?.items || [];
    const hasPending = items.some((m) => m.status === 'QUEUED' || m.status === 'PROCESSING');
    if (!hasPending) {
      pollStartRef.current = null;
      setPollTimedOut(false);
      return;
    }
    const timer = window.setInterval(() => {
      if (pollStartRef.current !== null && Date.now() - pollStartRef.current > 180_000) {
        setPollTimedOut(true);
      }
    }, 5000);
    return () => window.clearInterval(timer);
  }, [modelsQuery.data]);

  const inspectionsQuery = useQuery({
    queryKey: ['dt-inspections', token, selectedJobId],
    queryFn: () => fetchDigitalTwinInspections(token!, selectedJobId || undefined),
    enabled: Boolean(token),
    retry: 0,
  });

  const documentsQuery = useQuery({
    queryKey: ['dt-documents', token, selectedJobId],
    queryFn: () => fetchDigitalTwinDocuments(token!, { job_id: selectedJobId || undefined }),
    enabled: Boolean(token),
    retry: 0,
  });

  const jobs = jobsQuery.data?.items || [];
  const allModels = modelsQuery.data?.items || [];
  const realCadModels = allModels.filter((m) => m.role_kind === 'CAD_MASTER' && !m.metadata?.is_example);
  const realAsMadeModels = allModels.filter((m) => m.role_kind === 'AS_MADE' && !m.metadata?.is_example);

  const activeJob = jobs.find((j) => j.id === selectedJobId) || jobs[0] || null;
  const activeCad =
    allModels.find((m) => m.id === selectedCadId && m.role_kind === 'CAD_MASTER') ||
    realCadModels.find((m) => m.status === 'READY') ||
    realCadModels[0] ||
    null;
  const activeAsMade = allModels.find((m) => m.id === selectedAsMadeId && m.role_kind === 'AS_MADE') || null;
  const isExampleActive = Boolean(activeCad?.metadata?.is_example || activeAsMade?.metadata?.is_example);
  const activeCadId = activeCad?.id || null;
  const activeCadStatus = activeCad?.status || null;
  const activeAsMadeId = activeAsMade?.id || null;
  const activeAsMadeStatus = activeAsMade?.status || null;

  useEffect(() => {
    if (typeof window === 'undefined' || !principal?.store_id) return;
    if (selectedCadId) {
      window.sessionStorage.setItem(`jp_dt_cad_${principal.store_id}`, selectedCadId);
    }
    if (selectedAsMadeId) {
      window.sessionStorage.setItem(`jp_dt_asmade_${principal.store_id}`, selectedAsMadeId);
    } else {
      window.sessionStorage.removeItem(`jp_dt_asmade_${principal.store_id}`);
    }
  }, [principal?.store_id, selectedCadId, selectedAsMadeId]);

  const latestInspection =
    inspectionsQuery.data?.items.find(
      (i) =>
        i.cad_model_id === activeCadId &&
        (!activeAsMadeId || i.as_made_model_id === activeAsMadeId)
    ) || null;
  const latestInspectionId = latestInspection?.id || null;
  const latestHeatmapPath = latestInspection?.heatmap_glb_path || null;

  useEffect(() => {
    let revoked = false;
    let objectUrl: string | null = null;
    if (!token || !activeCadId || activeCadStatus !== 'READY') {
      setCadGlbUrl(null);
      setGlbError(null);
      setGlbLoading(false);
      return;
    }
    setGlbLoading(true);
    setGlbError(null);
    fetchAuthenticatedGlbUrl(token, `/digital-twin/models/${activeCadId}/glb`)
      .then((url) => {
        if (revoked) URL.revokeObjectURL(url);
        else {
          objectUrl = url;
          setCadGlbUrl(url);
          setGlbError(null);
        }
      })
      .catch((err) => {
        if (!revoked) {
          setCadGlbUrl(null);
          setGlbError(err instanceof Error ? err.message : 'Failed to load 3D CAD geometry.');
        }
      })
      .finally(() => {
        if (!revoked) setGlbLoading(false);
      });
    return () => {
      revoked = true;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [token, activeCadId, activeCadStatus]);

  useEffect(() => {
    let revoked = false;
    let objectUrl: string | null = null;
    if (!token || !activeAsMadeId || activeAsMadeStatus !== 'READY') {
      setAsMadeGlbUrl(null);
      return;
    }
    fetchAuthenticatedGlbUrl(token, `/digital-twin/models/${activeAsMadeId}/glb`)
      .then((url) => {
        if (revoked) URL.revokeObjectURL(url);
        else {
          objectUrl = url;
          setAsMadeGlbUrl(url);
        }
      })
      .catch((err) => {
        if (!revoked) {
          setAsMadeGlbUrl(null);
          setGlbError(err instanceof Error ? err.message : 'Failed to load As-Made 3D geometry.');
        }
      });
    return () => {
      revoked = true;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [token, activeAsMadeId, activeAsMadeStatus]);

  const autoComparedPairRef = useRef<string | null>(null);

  useEffect(() => {
    let revoked = false;
    let objectUrl: string | null = null;
    if (!token || !latestInspectionId || !latestHeatmapPath) {
      setHeatmapGlbUrl(null);
      return;
    }
    fetchAuthenticatedGlbUrl(token, `/digital-twin/inspections/${latestInspectionId}/heatmap.glb`)
      .then((url) => {
        if (revoked) URL.revokeObjectURL(url);
        else {
          objectUrl = url;
          setHeatmapGlbUrl(url);
          setGlbError(null);
        }
      })
      .catch((err) => {
        if (!revoked) {
          setHeatmapGlbUrl(null);
          setGlbError(err instanceof Error ? err.message : 'Failed to load deviation heatmap.');
        }
      });
    return () => {
      revoked = true;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [token, latestInspectionId, latestHeatmapPath]);

  const handleFileUpload = async (file: File, kind: CadRoleKind, retryKey?: string) => {
    if (!token || uploadProgress !== null) return;
    const ext = file.name.includes('.') ? `.${file.name.split('.').pop()!.toLowerCase()}` : '';
    if (!SUPPORTED_CAD_EXTENSIONS.has(ext)) {
      setUploadSuccess(null);
      setUploadError(
        `Unsupported format '${ext || 'unknown'}'. Supported: ${Array.from(SUPPORTED_CAD_EXTENSIONS).join(', ')}.`
      );
      return;
    }
    if (file.size === 0) {
      setUploadSuccess(null);
      setUploadError('Selected CAD file is empty.');
      return;
    }
    if (file.size > MAX_CAD_BYTES) {
      setUploadSuccess(null);
      setUploadError(`File exceeds 50 MB limit (${formatFileSize(file.size)}).`);
      return;
    }

    const idemKey = retryKey || makeIdempotencyKey('cad-upload');
    setLastFile({ file, kind, idempotencyKey: idemKey });
    setUploadError(null);
    setUploadSuccess(null);
    setUploadProgress(0);
    try {
      const created = await uploadCadModelApi(
        token,
        file,
        kind,
        activeJob?.id,
        (pct) => setUploadProgress(pct),
        unitSystem,
        idemKey
      );
      setUploadProgress(null);
      setUploadSuccess(
        `${kind === 'CAD_MASTER' ? 'CAD Master' : 'As-Made Scan'} "${created.original_filename}" (${formatFileSize(file.size)}) uploaded and queued for geometry processing.`
      );
      if (kind === 'CAD_MASTER') {
        setSelectedCadId(created.id);
        setViewMode('3d');
      } else {
        setSelectedAsMadeId(created.id);
        setViewMode('as_made');
      }
      await queryClient.invalidateQueries({ queryKey: ['dt-models'] });
    } catch (err) {
      setUploadProgress(null);
      setUploadError(err instanceof Error ? err.message : 'CAD upload failed.');
    }
  };

  const loadExampleMutation = useMutation({
    mutationFn: (roleKind: 'BOTH' | 'CAD_MASTER' | 'AS_MADE') =>
      loadExampleCadModelsApi(token!, roleKind),
    onSuccess: async (res, roleKind) => {
      setUploadError(null);
      const defs = res.inspection_defaults;
      if (defs) {
        setToleranceMm(defs.tolerance_mm);
        setExpectedVolumeCm3(String(defs.expected_volume_cm3));
        setPermittedVolDevPct(defs.permitted_volume_deviation_pct);
        setExpectedMetalType(defs.expected_metal_type);
        setExpectedPurity(defs.expected_purity);
        setAlloyCode(defs.alloy_code);
        setMeasuredMassG(String(defs.measured_mass_g));
      }
      const exCad = res.models.CAD_MASTER;
      const exAsMade = res.models.AS_MADE;
      if (exCad) {
        setSelectedCadId(exCad.id);
      }
      if (exAsMade) {
        setSelectedAsMadeId(exAsMade.id);
      }
      await queryClient.invalidateQueries({ queryKey: ['dt-models'] });

      if (roleKind === 'BOTH' && exCad && exAsMade && defs) {
        try {
          await runDigitalTwinCompareApi(token!, {
            cad_model_id: exCad.id,
            as_made_model_id: exAsMade.id,
            tolerance_mm: defs.tolerance_mm,
            alloy_code: defs.alloy_code,
            measured_mass_g: defs.measured_mass_g,
            expected_volume_cm3: defs.expected_volume_cm3,
            permitted_volume_deviation_pct: defs.permitted_volume_deviation_pct,
            expected_metal_type: defs.expected_metal_type,
            expected_purity: defs.expected_purity,
            inspection_setup: true,
          });
          await queryClient.invalidateQueries({ queryKey: ['dt-inspections'] });
          setViewMode('heatmap');
          setUploadSuccess(
            'Example CAD Master & As-Made Scan loaded, compared, and deviation heatmap generated.'
          );
        } catch (err) {
          setViewMode('3d');
          setUploadError(err instanceof Error ? err.message : 'Example comparison failed.');
        }
      } else if (roleKind === 'AS_MADE') {
        setViewMode('as_made');
        setUploadSuccess('Example As-Made Scan loaded.');
      } else {
        setViewMode('3d');
        setUploadSuccess('Example CAD Master loaded.');
      }
    },
    onError: (err) => {
      setUploadError(err instanceof Error ? err.message : 'Unable to load example models.');
    },
  });

  const handleEvidenceRemove = async (docId: string, kind: DigitalTwinDocumentKind) => {
    if (!token) return;
    setSetupError(null);
    try {
      await deleteDigitalTwinDocumentApi(token, docId);
      if (kind === 'MATERIAL_CERTIFICATE' && selectedMaterialCertId === docId) {
        setSelectedMaterialCertId('');
      }
      if (kind === 'ASSAY_REPORT' && selectedAssayReportId === docId) {
        setSelectedAssayReportId('');
      }
      await queryClient.invalidateQueries({ queryKey: ['dt-documents'] });
    } catch (err) {
      setSetupError(err instanceof Error ? err.message : 'Unable to remove document.');
    }
  };

  const retryModelMutation = useMutation({
    mutationFn: (modelId: string) => retryCadModelApi(token!, modelId),
    onSuccess: () => {
      setUploadError(null);
      pollStartRef.current = Date.now();
      setPollTimedOut(false);
      void queryClient.invalidateQueries({ queryKey: ['dt-models'] });
    },
    onError: (err) => {
      setUploadError(err instanceof Error ? err.message : 'Failed to retry model processing.');
    },
  });

  const handleEvidenceUpload = async (file: File, kind: DigitalTwinDocumentKind) => {
    if (!token) return;
    setSetupError(null);
    setDocUploadingKind(kind);
    try {
      const uploaded = await uploadDigitalTwinDocumentApi(token, file, kind, activeJob?.id);
      if (kind === 'MATERIAL_CERTIFICATE') {
        setSelectedMaterialCertId(uploaded.id);
      } else {
        setSelectedAssayReportId(uploaded.id);
      }
      await queryClient.invalidateQueries({ queryKey: ['dt-documents'] });
    } catch (err) {
      setSetupError(err instanceof Error ? err.message : 'Document upload failed.');
    } finally {
      setDocUploadingKind(null);
    }
  };

  const compareMutation = useMutation({
    mutationFn: (fromSetup: boolean = false) =>
      runDigitalTwinCompareApi(token!, {
        cad_model_id: activeCad!.id,
        as_made_model_id: activeAsMade?.id || null,
        job_id: activeJob?.id || null,
        tolerance_mm: toleranceMm,
        alloy_code: alloyCode || null,
        measured_mass_g: measuredMassG ? Number(measuredMassG) : null,
        expected_volume_cm3:
          fromSetup && expectedVolumeCm3 && Number(expectedVolumeCm3) > 0
            ? Number(expectedVolumeCm3)
            : null,
        permitted_volume_deviation_pct: permittedVolDevPct,
        expected_metal_type: fromSetup ? expectedMetalType : null,
        expected_purity: fromSetup ? expectedPurity : null,
        material_certificate_id: fromSetup ? selectedMaterialCertId || null : null,
        assay_report_id: fromSetup ? selectedAssayReportId || null : null,
        inspection_setup: fromSetup,
      }),
    onSuccess: (insp) => {
      setCompareError(null);
      setSetupError(null);
      setShowInspectionSetup(false);
      void queryClient.invalidateQueries({ queryKey: ['dt-inspections'] });
      if (insp.heatmap_glb_path) setViewMode('heatmap');
    },
    onError: (err) => {
      const msg = err instanceof Error ? err.message : 'Comparison failed.';
      setCompareError(msg);
      setSetupError(msg);
    },
  });

  // Automatically run comparison & generate deviation heatmap when both CAD Master and As-Made are READY
  useEffect(() => {
    if (
      !token ||
      !canUpload ||
      !activeCadId ||
      activeCadStatus !== 'READY' ||
      !activeAsMadeId ||
      activeAsMadeStatus !== 'READY' ||
      inspectionsQuery.isLoading ||
      compareMutation.isPending
    ) {
      return;
    }
    const pairKey = `${activeCadId}:${activeAsMadeId}`;
    if (latestHeatmapPath || autoComparedPairRef.current === pairKey) {
      return;
    }
    autoComparedPairRef.current = pairKey;
    compareMutation.mutate(false);
  }, [
    token,
    canUpload,
    activeCadId,
    activeCadStatus,
    activeAsMadeId,
    activeAsMadeStatus,
    inspectionsQuery.isLoading,
    latestHeatmapPath,
    compareMutation,
  ]);

  const emptyViewportMessage = compareMutation.isPending
    ? 'Comparing CAD Master and As-Made geometry & generating deviation heatmap...'
    : glbLoading
      ? 'Loading 3D geometry...'
      : glbError
        ? glbError
        : activeCad && (activeCad.status === 'QUEUED' || activeCad.status === 'PROCESSING')
          ? `Processing geometry for ${activeCad.original_filename} (${activeCad.status})...`
          : activeCad && activeCad.status === 'FAILED'
            ? `Conversion failed for ${activeCad.original_filename}.`
            : viewMode === 'heatmap' && !activeAsMade
              ? 'Deviation analysis unavailable. Upload an As-Made 3D scan.'
              : viewMode === 'as_made' && !activeAsMade
                ? 'Awaiting actual 3D scan. Upload an As-Made scan to inspect.'
                : 'Upload your first CAD model to begin.';

  const shapeLock = latestInspection?.shape_lock || {
    lock_name: 'Shape Lock' as const,
    status: (activeAsMade ? 'AWAITING_DATA' : 'AWAITING_REFERENCE_MODEL') as LockCheckStatus,
    result_label: activeAsMade ? 'Ready to Compare' : 'Awaiting Reference Model',
    measured_value: activeAsMade ? 'Run Three-Lock Check' : 'Awaiting As-Made Scan',
    expected_value: `<= ${toleranceMm.toFixed(2)} mm`,
    explanation: activeAsMade
      ? 'Run comparison to compute actual geometric deviations.'
      : 'Deviation analysis unavailable. Upload an As-Made 3D scan.',
  };

  const volumeLock = latestInspection?.volume_lock || {
    lock_name: 'Volume Lock' as const,
    status: (activeCad?.metadata?.mesh_valid === false ? 'INVALID_MESH' : 'AWAITING_DATA') as LockCheckStatus,
    result_label: activeCad?.metadata?.mesh_valid === false ? 'Non-Watertight Mesh' : 'Awaiting Data',
    measured_value:
      activeCad?.metadata?.volume_cm3 != null
        ? `${activeCad.metadata.volume_cm3} cm³`
        : activeCad
          ? 'Enclosed volume unreliable'
          : 'Awaiting Data',
    expected_value: 'Watertight manifold mesh',
    explanation: 'Validates watertightness, winding consistency, and enclosed volume.',
  };

  const metalLock = latestInspection?.metal_lock || {
    lock_name: 'Metal Lock' as const,
    status: 'AWAITING_DATA' as LockCheckStatus,
    result_label: 'Awaiting Data',
    measured_value: 'Awaiting Data',
    expected_value: 'Valid volume + alloy + measured mass',
    explanation: 'Requires watertight volume, alloy density, and measured mass (g).',
  };

  return (
    <div className="space-y-7">
      <section className="hairline-b flex flex-wrap items-end justify-between gap-4 pb-5">
        <div>
          <div className="eyebrow mb-2 text-[#e7cc78]">TOLATWIN · 3D DIGITAL TWIN</div>
          <h1 className="font-editorial text-[34px] font-medium tracking-[-0.02em] text-[#f5f3ee] md:text-[42px]">
            CAD-to-As-Made <span className="italic text-[#e7cc78]">Verification.</span>
          </h1>
          <p className="mt-2 max-w-2xl text-[13px] text-[#98938a]">
            Upload STEP, IGES, STL, OBJ, GLB/glTF, or Rhino 3DM jewellery models. Presentation materials are visual
            only and never assert physical alloy composition.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {canUpload && (
            <Button
              onClick={() => {
                setUploadRole('CAD_MASTER');
                setShowUploadPanel((v) => !v);
              }}
            >
              <Upload size={14} /> Upload CAD Model
            </Button>
          )}
          {canUpload && (
            <Button
              variant="secondary"
              onClick={() => {
                setUploadRole('AS_MADE');
                setShowUploadPanel(true);
              }}
            >
              <FileBox size={14} /> Upload As-Made Scan
            </Button>
          )}
          <Button variant="outline" size="sm" asChild>
            <Link href="/jobs">
              <ArrowLeft size={13} /> Karigar Works
            </Link>
          </Button>
        </div>
      </section>

      {showUploadPanel && canUpload && (
        <section
          onDragOver={(e) => {
            e.preventDefault();
            setDragActive(true);
          }}
          onDragLeave={() => setDragActive(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragActive(false);
            const f = e.dataTransfer.files?.[0];
            if (f) void handleFileUpload(f, uploadRole);
          }}
          className={`atelier-surface space-y-4 p-6 transition ${
            dragActive ? 'border-[#d4af37] bg-[#d4af37]/10' : ''
          }`}
        >
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <div className="eyebrow text-[#e7cc78]">
                {uploadRole === 'CAD_MASTER' ? 'CAD MASTER UPLOAD' : 'AS-MADE PHYSICAL SCAN UPLOAD'}
              </div>
              <div className="mt-1 text-[12px] text-[#98938a]">
                Supported: .step, .stp, .igs, .iges, .stl, .obj, .glb, .gltf, .3dm (Max 50 MB)
              </div>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <select
                className="atelier-input w-auto py-1.5 text-[12px]"
                value={unitSystem}
                onChange={(e) => setUnitSystem(e.target.value as 'mm' | 'cm' | 'in')}
                aria-label="CAD Unit System"
              >
                <option value="mm">Units: Millimetres (mm)</option>
                <option value="cm">Units: Centimetres (cm)</option>
                <option value="in">Units: Inches (in)</option>
              </select>
              <Button
                size="sm"
                variant={uploadRole === 'CAD_MASTER' ? 'default' : 'outline'}
                onClick={() => setUploadRole('CAD_MASTER')}
              >
                CAD Master
              </Button>
              <Button
                size="sm"
                variant={uploadRole === 'AS_MADE' ? 'default' : 'outline'}
                onClick={() => setUploadRole('AS_MADE')}
              >
                As-Made Scan
              </Button>
            </div>
          </div>

          <div
            onClick={() => {
              if (uploadProgress === null) fileInputRef.current?.click();
            }}
            className={`rounded-xl border border-dashed border-white/[0.18] bg-white/[0.02] p-8 text-center transition ${
              uploadProgress !== null
                ? 'cursor-not-allowed opacity-65'
                : 'cursor-pointer hover:border-[#d4af37]/50'
            }`}
          >
            <Upload size={22} className="mx-auto mb-2 text-[#e7cc78]" />
            <div className="text-[13px] font-medium text-[#f5f3ee]">
              {uploadProgress !== null
                ? 'Upload in progress...'
                : 'Drag & drop a 3D CAD file here, or click to browse'}
            </div>
            {lastFile && (
              <div className="mt-1.5 text-[11px] text-[#98938a]">
                Selected: <span className="text-[#e7cc78]">{lastFile.file.name}</span> ({formatFileSize(lastFile.file.size)})
              </div>
            )}
            <input
              ref={fileInputRef}
              type="file"
              accept=".step,.stp,.igs,.iges,.stl,.obj,.glb,.gltf,.3dm"
              className="hidden"
              disabled={uploadProgress !== null}
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) void handleFileUpload(f, uploadRole);
                e.target.value = '';
              }}
            />
          </div>

          {uploadProgress !== null && (
            <div className="space-y-1">
              <div className="flex justify-between text-[11px] text-[#e7cc78]">
                <span>
                  Uploading {lastFile?.file.name} ({lastFile ? formatFileSize(lastFile.file.size) : ''})...
                </span>
                <span>{uploadProgress}%</span>
              </div>
              <div className="h-1.5 w-full overflow-hidden rounded-full bg-white/[0.08]">
                <div className="h-full bg-[#d4af37] transition-all" style={{ width: `${uploadProgress}%` }} />
              </div>
            </div>
          )}

          {uploadSuccess && (
            <div className="flex items-center justify-between gap-3 rounded-xl border border-[#3d9c72]/40 bg-[#123325]/60 p-3 text-[12px] text-[#7be0b1]">
              <span>{uploadSuccess}</span>
              <button
                type="button"
                onClick={() => setUploadSuccess(null)}
                className="text-[11px] underline hover:text-white"
              >
                Dismiss
              </button>
            </div>
          )}
        </section>
      )}

      {uploadError && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#d65c74]/40 bg-[#441320]/60 p-3.5 text-[12px] text-[#f4a5b4]">
          <span>{uploadError}</span>
          {lastFile && (
            <Button
              size="sm"
              variant="outline"
              onClick={() => void handleFileUpload(lastFile.file, lastFile.kind, lastFile.idempotencyKey)}
            >
              Retry Upload
            </Button>
          )}
        </div>
      )}

      {modelsQuery.isError && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#d65c74]/40 bg-[#441320]/60 p-3.5 text-[12px] text-[#f4a5b4]">
          <span>
            Unable to load CAD models from the backend:{' '}
            {modelsQuery.error instanceof Error ? modelsQuery.error.message : 'Service temporarily unavailable.'}
            {' '}Your session has been preserved.
          </span>
          <Button
            size="sm"
            variant="outline"
            onClick={() => {
              pollStartRef.current = Date.now();
              setPollTimedOut(false);
              void modelsQuery.refetch();
            }}
          >
            Retry
          </Button>
        </div>
      )}

      {activeCad && (activeCad.status === 'QUEUED' || activeCad.status === 'PROCESSING') && !modelsQuery.isError && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#d4af37]/40 bg-[#d4af37]/10 p-3.5 text-[12px] text-[#f4e2a8]">
          <span>
            {pollTimedOut
              ? `Geometry processing for ${activeCad.original_filename} is taking longer than expected. Click Check Status to refresh.`
              : `Processing geometry for ${activeCad.original_filename} (${activeCad.status})...`}
          </span>
          {pollTimedOut && (
            <Button
              size="sm"
              variant="outline"
              onClick={() => {
                pollStartRef.current = Date.now();
                setPollTimedOut(false);
                void modelsQuery.refetch();
              }}
            >
              Check Status
            </Button>
          )}
        </div>
      )}
      {activeCad && activeCad.status === 'FAILED' && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#d65c74]/40 bg-[#441320]/60 p-3.5 text-[12px] text-[#f4a5b4]">
          <span>
            Conversion failed for <b>{activeCad.original_filename}</b>: {activeCad.error_message}
          </span>
          {canUpload && (
            <Button
              size="sm"
              variant="outline"
              disabled={retryModelMutation.isPending}
              onClick={() => retryModelMutation.mutate(activeCad.id)}
            >
              {retryModelMutation.isPending ? 'Retrying...' : 'Retry Processing'}
            </Button>
          )}
        </div>
      )}

      <div className="grid gap-6 xl:grid-cols-[1.45fr_0.55fr]">
        {/* Left: Advanced 3D Inspection Viewport */}
        <div className="space-y-4">
          <div className="atelier-surface flex flex-wrap items-center justify-between gap-3 p-3">
            <div className="flex flex-wrap gap-1.5">
              {(
                [
                  { id: '3d', label: '3D' },
                  { id: 'heatmap', label: 'Deviation Heatmap' },
                  { id: 'overlay', label: 'Overlay' },
                  { id: 'side_by_side', label: 'Side-by-Side' },
                  { id: 'cad', label: 'CAD Master' },
                  { id: 'as_made', label: 'As-Made' },
                ] as { id: TwinViewMode; label: string }[]
              ).map((m) => (
                <button
                  key={m.id}
                  type="button"
                  onClick={() => setViewMode(m.id)}
                  className={`rounded-lg border px-2.5 py-1.5 text-[11px] font-medium transition ${
                    viewMode === m.id
                      ? 'border-[#d4af37]/60 bg-[#d4af37]/15 text-[#f4e2a8]'
                      : 'border-white/[0.08] bg-transparent text-[#98938a] hover:text-white'
                  }`}
                >
                  {m.label}
                </button>
              ))}
            </div>

            <div className="flex flex-wrap items-center gap-1.5">
              <select
                className="atelier-input w-auto py-1 text-[11px]"
                value={materialPreset}
                onChange={(e) => setMaterialPreset(e.target.value as PresentationMaterial)}
                aria-label="Presentation material"
              >
                <option value="gold">Material: Gold</option>
                <option value="silver">Material: Silver</option>
                <option value="platinum">Material: Platinum</option>
                <option value="neutral">Material: Neutral</option>
              </select>

              <select
                className="atelier-input w-auto py-1 text-[11px]"
                value={renderStyle}
                onChange={(e) => setRenderStyle(e.target.value as MeshRenderStyle)}
                aria-label="Mesh render style"
              >
                <option value="solid">Solid</option>
                <option value="wireframe">Cyan Wireframe</option>
                <option value="solid_wireframe">Solid + Wireframe</option>
              </select>

              <button
                type="button"
                onClick={() =>
                  setRenderStyle((s) => (s === 'wireframe' ? 'solid' : 'wireframe'))
                }
                className={`inline-flex items-center gap-1 rounded-lg border px-2.5 py-1.5 text-[11px] ${
                  renderStyle !== 'solid'
                    ? 'border-[#22d3ee]/60 bg-[#22d3ee]/15 text-[#67e8f9]'
                    : 'border-white/[0.08] text-[#98938a]'
                }`}
              >
                <Layers size={12} /> Wireframe
              </button>

              <button
                type="button"
                onClick={() => setAutoSpin((v) => !v)}
                className={`inline-flex items-center gap-1 rounded-lg border px-2.5 py-1.5 text-[11px] ${
                  autoSpin ? 'border-[#d4af37]/60 bg-[#d4af37]/15 text-[#f4e2a8]' : 'border-white/[0.08] text-[#98938a]'
                }`}
              >
                <RotateCw size={12} /> Spin
              </button>
            </div>
          </div>

          <DigitalTwinStudio3D
            cadUrl={cadGlbUrl}
            asMadeUrl={asMadeGlbUrl}
            heatmapUrl={heatmapGlbUrl}
            viewMode={viewMode}
            materialPreset={materialPreset}
            renderStyle={renderStyle}
            autoSpin={autoSpin}
            selectedComponent={selectedComponent}
            onSelectComponent={setSelectedComponent}
            onGeometryMeasured={setMeasuredFallback}
            toleranceMm={toleranceMm}
            emptyMessage={emptyViewportMessage}
          />

          <div className="atelier-surface grid gap-4 p-4 sm:grid-cols-2">
            <div>
              <label className="eyebrow mb-1.5 block">CAD MASTER MODEL ({realCadModels.length})</label>
              <select
                className="atelier-input py-1.5 text-[12px]"
                value={activeCad && !activeCad.metadata?.is_example ? activeCad.id : ''}
                onChange={(e) => setSelectedCadId(e.target.value)}
              >
                {realCadModels.length === 0 && <option value="">No uploaded CAD models</option>}
                {activeCad?.metadata?.is_example && (
                  <option value="">Select an uploaded CAD model...</option>
                )}
                {realCadModels.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.original_filename} ({(m.file_size_bytes / 1024).toFixed(0)} KB · {m.status})
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="eyebrow mb-1.5 block">AS-MADE 3D SCAN ({realAsMadeModels.length})</label>
              <select
                className="atelier-input py-1.5 text-[12px]"
                value={activeAsMade && !activeAsMade.metadata?.is_example ? activeAsMade.id : ''}
                onChange={(e) => setSelectedAsMadeId(e.target.value)}
              >
                <option value="">None selected</option>
                {realAsMadeModels.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.original_filename} ({(m.file_size_bytes / 1024).toFixed(0)} KB · {m.status})
                  </option>
                ))}
              </select>
            </div>
          </div>

          {canUpload && (
            <div className="atelier-surface flex flex-wrap items-center justify-between gap-3 p-4">
              <div>
                <div className="flex items-center gap-2">
                  <span className="eyebrow text-[#e7cc78]">EXAMPLE JEWELLERY ASSETS</span>
                  {isExampleActive && <Pill tone="gold">EXAMPLE ACTIVE</Pill>}
                </div>
                <p className="mt-1 text-[11px] text-[#98938a]">
                  Separate from your shop&apos;s uploaded models. Loads a watertight ring pair with a real 0.55 mm shoulder deviation.
                </p>
              </div>
              <div className="flex flex-wrap gap-2">
                <Button
                  size="sm"
                  variant="secondary"
                  disabled={loadExampleMutation.isPending}
                  onClick={() => loadExampleMutation.mutate('BOTH')}
                >
                  {loadExampleMutation.isPending ? 'Loading & Comparing...' : 'Load Example Pair'}
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  disabled={loadExampleMutation.isPending}
                  onClick={() => loadExampleMutation.mutate('CAD_MASTER')}
                >
                  Example CAD Master
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  disabled={loadExampleMutation.isPending}
                  onClick={() => loadExampleMutation.mutate('AS_MADE')}
                >
                  Example As-Made Scan
                </Button>
                {isExampleActive && realCadModels.length > 0 && (
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() => {
                      const firstReady = realCadModels.find((m) => m.status === 'READY') || realCadModels[0];
                      setSelectedCadId(firstReady.id);
                      setSelectedAsMadeId('');
                      setViewMode('3d');
                    }}
                  >
                    Switch to My Uploads
                  </Button>
                )}
              </div>
            </div>
          )}

          {latestInspection && (() => {
            const statuses = [shapeLock.status, volumeLock.status, metalLock.status];
            const displayOutcome = statuses.includes('FAIL')
              ? 'FAIL'
              : statuses.includes('INVALID_MESH')
                ? 'NEEDS_REPAIR'
                : statuses.every((s) => s === 'PASS')
                  ? 'PASS'
                  : 'AWAITING_DATA';
            const bannerClass =
              displayOutcome === 'PASS'
                ? 'border-[#3d9c72]/50 bg-[#123325]/60 text-[#7be0b1]'
                : displayOutcome === 'FAIL'
                  ? 'border-[#d65c74]/50 bg-[#441320]/65 text-[#f4a5b4]'
                  : 'border-[#d4af37]/45 bg-[#2a2210]/65 text-[#f4e2a8]';
            return (
              <div className={`rounded-2xl border p-5 space-y-4 ${bannerClass}`}>
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <div className="font-mono text-[10px] uppercase tracking-[0.2em] opacity-80">
                      OVERALL INSPECTION RESULT
                    </div>
                    <div className="font-editorial text-[28px] font-semibold tracking-[-0.01em] text-white">
                      {displayOutcome.replace(/_/g, ' ')}
                    </div>
                  </div>
                  <div className="text-right font-mono text-[10px] opacity-80">
                    <div>{new Date(latestInspection.created_at).toLocaleString()}</div>
                    {activeCad && <div className="mt-0.5 text-[#c7c2b9]">{activeCad.original_filename}</div>}
                  </div>
                </div>
                <div className="grid gap-3 md:grid-cols-3">
                  {[shapeLock, volumeLock, metalLock].map((lock) => (
                    <div
                      key={`banner-${lock.lock_name}`}
                      className="rounded-xl border border-white/10 bg-black/35 p-3 space-y-1 text-[#f5f3ee]"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-[12px] font-semibold">{lock.lock_name}</span>
                        <Pill tone={lockTone(lock.status)}>{lock.status.replace(/_/g, ' ')}</Pill>
                      </div>
                      <div className="mono text-[11px] text-[#e7cc78]">{lock.measured_value}</div>
                      <div className="text-[10px] text-[#98938a]">Expected: {lock.expected_value}</div>
                      <div className="text-[10px] text-[#c7c2b9]">{lock.explanation}</div>
                    </div>
                  ))}
                </div>
              </div>
            );
          })()}
        </div>

        {/* Right: Job Card, Mesh Metadata & Three-Lock Check */}
        <div className="space-y-5">
          <div className="atelier-surface space-y-4 p-5">
            <div className="flex items-center justify-between">
              <div className="eyebrow">JOB CARD &amp; MESH</div>
              <Pill tone={lockTone(latestInspection?.overall_status || 'AWAITING_DATA')}>
                {(latestInspection?.overall_status || 'AWAITING_DATA').replace(/_/g, ' ')}
              </Pill>
            </div>

            {jobsQuery.isError ? (
              <div className="rounded-lg border border-[#d65c74]/40 bg-[#441320]/60 p-3 text-[12px] text-[#f4a5b4]">
                Failed to load jewellery jobs: {jobsQuery.error instanceof Error ? jobsQuery.error.message : 'Request error'}
              </div>
            ) : jobs.length === 0 ? (
              <div className="rounded-lg border border-white/[0.08] bg-white/[0.02] p-3 text-[12px] text-[#98938a]">
                No jewellery jobs available yet.
              </div>
            ) : (
              <>
                <select
                  className="atelier-input text-[12px] font-medium"
                  value={activeJob?.id || ''}
                  onChange={(e) => setSelectedJobId(e.target.value)}
                  aria-label="Select karigar job card"
                >
                  {jobs.map((j) => (
                    <option key={j.id} value={j.id}>
                      {j.job_code} — {j.design_name}
                    </option>
                  ))}
                </select>

                {activeJob && (
                  <div className="grid grid-cols-2 gap-3 border-y border-white/[0.08] py-3 text-[12px]">
                    <div>
                      <div className="eyebrow">ISSUED</div>
                      <div className="tabular-nums mt-1 font-medium text-[#f5f3ee]">
                        {formatGrams(Number(activeJob.issued_gold_g))}
                      </div>
                    </div>
                    <div>
                      <div className="eyebrow">RETURNED</div>
                      <div className="tabular-nums mt-1 font-medium text-[#e7cc78]">
                        {activeJob.returned_piece_g != null
                          ? formatGrams(Number(activeJob.returned_piece_g))
                          : 'Awaiting Data'}
                      </div>
                    </div>
                  </div>
                )}
              </>
            )}

            {activeCad && (
              <div className="space-y-1.5 rounded-lg border border-white/[0.08] bg-white/[0.02] p-3 text-[11px] text-[#c7c2b9]">
                {activeCad.status === 'QUEUED' || activeCad.status === 'PROCESSING' ? (
                  <div className="text-[#e7cc78]">Extracting geometry &amp; dimensions ({activeCad.status})...</div>
                ) : activeCad.status === 'FAILED' ? (
                  <div className="text-[#f4a5b4]">Processing failed — dimensions unavailable.</div>
                ) : (
                  (() => {
                    const dims = activeCad.metadata?.dimensions_mm ?? measuredFallback?.dimensions_mm;
                    const hasDims = dims?.x != null && dims?.y != null && dims?.z != null;
                    const vCount = activeCad.metadata?.vertex_count ?? measuredFallback?.vertex_count;
                    const tCount = activeCad.metadata?.triangle_count ?? measuredFallback?.triangle_count;
                    const unitLabel = activeCad.metadata?.unit_system || 'mm';
                    return (
                      <>
                        <div className="flex justify-between">
                          <span className="text-[#8f8a81]">Dimensions (mm · {unitLabel})</span>
                          <span className="mono">
                            {hasDims ? `${dims!.x} × ${dims!.y} × ${dims!.z}` : 'Unavailable'}
                          </span>
                        </div>
                        <div className="flex justify-between">
                          <span className="text-[#8f8a81]">Vertices / Triangles</span>
                          <span className="mono">
                            {vCount != null ? vCount.toLocaleString() : '—'} /{' '}
                            {tCount != null ? tCount.toLocaleString() : '—'}
                          </span>
                        </div>
                        {activeCad.metadata?.surface_area_mm2 != null && (
                          <div className="flex justify-between">
                            <span className="text-[#8f8a81]">Surface Area</span>
                            <span className="mono">{activeCad.metadata.surface_area_mm2} mm²</span>
                          </div>
                        )}
                        <div className="flex justify-between gap-2">
                          <span className="text-[#8f8a81]">Volume</span>
                          <span className="mono text-right text-[#e7cc78]">
                            {activeCad.metadata?.volume_cm3 != null
                              ? `${activeCad.metadata.volume_cm3} cm³ (${activeCad.metadata.volume_method || 'EXACT'})`
                              : activeCad.metadata?.estimated_volume_cm3 != null
                                ? `~${activeCad.metadata.estimated_volume_cm3} cm³ (ESTIMATED)`
                                : activeCad.metadata
                                  ? 'Open Mesh (Uncertified)'
                                  : 'Awaiting Data'}
                          </span>
                        </div>
                      </>
                    );
                  })()
                )}
              </div>
            )}

            <div>
              <div className="mb-1.5 flex items-center justify-between text-[11px]">
                <span className="text-[#98938a]">Shape Tolerance</span>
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

            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="eyebrow mb-1 block">ALLOY</label>
                <select
                  className="atelier-input py-1.5 text-[11px]"
                  value={alloyCode}
                  onChange={(e) => setAlloyCode(e.target.value)}
                >
                  <option value="22K">22K Gold (17.70)</option>
                  <option value="24K">24K Gold (19.32)</option>
                  <option value="18K">18K Gold (15.58)</option>
                  <option value="14K">14K Gold (13.07)</option>
                  <option value="SILVER_925">925 Silver (10.36)</option>
                  <option value="PLATINUM_950">950 Pt (20.10)</option>
                </select>
              </div>
              <div>
                <label className="eyebrow mb-1 block">MEASURED MASS (G)</label>
                <input
                  type="number"
                  step="0.001"
                  placeholder="Optional"
                  className="atelier-input py-1.5 text-[11px]"
                  value={measuredMassG}
                  onChange={(e) => setMeasuredMassG(e.target.value)}
                />
              </div>
            </div>
          </div>

          <div className="atelier-surface space-y-3 p-5">
            <div className="flex items-center justify-between gap-2 border-b border-white/[0.08] pb-3">
              <div className="flex items-center gap-2">
                <Lock size={14} className="text-[#e7cc78]" />
                <span className="font-editorial text-[20px] font-medium text-[#f5f3ee]">Three-Lock Check</span>
              </div>
              {canUpload && (
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => {
                    setSetupError(null);
                    setShowInspectionSetup(true);
                  }}
                >
                  <Settings2 size={12} /> Configure Inspection
                </Button>
              )}
            </div>

            {[shapeLock, volumeLock, metalLock].map((lock) => (
              <div
                key={lock.lock_name}
                className="space-y-1 rounded-lg border border-white/[0.07] bg-white/[0.02] px-3 py-2.5"
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="text-[12px] font-medium text-[#f5f3ee]">{lock.lock_name}</div>
                  <Pill tone={lockTone(lock.status)}>{lock.status.replace(/_/g, ' ')}</Pill>
                </div>
                <div className="text-[11px] text-[#c7c2b9]">{lock.measured_value}</div>
                <div className="text-[10px] text-[#98938a]">Expected: {lock.expected_value}</div>
                <div className="text-[10px] text-[#8f8a81]">{lock.explanation}</div>
              </div>
            ))}

            {compareError && (
              <div className="flex items-center justify-between gap-2 rounded-lg border border-[#d65c74]/40 bg-[#441320]/60 px-3 py-2 text-[11px] text-[#f4a5b4]">
                <span>{compareError}</span>
                {activeCad?.status === 'READY' && (
                  <button
                    type="button"
                    onClick={() => compareMutation.mutate(false)}
                    className="shrink-0 underline hover:text-white"
                  >
                    Retry
                  </button>
                )}
              </div>
            )}

            {canUpload && (
              <Button
                className="w-full"
                disabled={!activeCad || activeCad.status !== 'READY' || compareMutation.isPending}
                onClick={() => {
                  setCompareError(null);
                  compareMutation.mutate(false);
                }}
              >
                <Scale size={14} />{' '}
                {compareMutation.isPending ? 'Computing Three-Lock...' : 'Run Three-Lock Check'}
              </Button>
            )}

            {latestInspection?.deviation && (
              <div className="rounded-lg border border-[#3d9c72]/35 bg-[#123325]/50 p-3 text-[11px] text-[#7be0b1] space-y-1">
                <div className="flex items-center gap-1.5 font-medium">
                  <CheckCircle2 size={13} /> {latestInspection.deviation.alignment_method}
                </div>
                <div className="text-[10px] opacity-85">
                  Max {latestInspection.deviation.max_deviation_mm} mm · RMS{' '}
                  {latestInspection.deviation.rms_deviation_mm} mm · Mean{' '}
                  {latestInspection.deviation.mean_abs_deviation_mm} mm
                </div>
              </div>
            )}
          </div>
        </div>
      </div>

      {showInspectionSetup && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm"
          role="dialog"
          aria-modal="true"
          aria-label="Three-Lock Inspection Setup"
        >
          <div className="atelier-surface max-h-[90vh] w-full max-w-3xl overflow-y-auto border border-[#d4af37]/30 p-6 shadow-2xl space-y-5">
            <div className="flex items-start justify-between gap-4 border-b border-white/[0.08] pb-4">
              <div>
                <div className="eyebrow text-[#e7cc78]">THREE-LOCK VERIFICATION SETUP</div>
                <h2 className="font-editorial text-[26px] font-medium text-[#f5f3ee]">
                  Inspection Setup
                </h2>
                <p className="mt-1 text-[12px] text-[#98938a]">
                  Configure Shape Lock, Volume Lock, and Metal Lock evidence. Missing inputs remain Awaiting Data.
                </p>
              </div>
              <button
                type="button"
                onClick={() => setShowInspectionSetup(false)}
                className="rounded-lg border border-white/10 p-1.5 text-[#98938a] hover:text-[#f5f3ee]"
                aria-label="Close Inspection Setup"
              >
                <X size={16} />
              </button>
            </div>

            {setupError && (
              <div className="rounded-lg border border-[#b5485d]/45 bg-[#32121a]/70 px-3.5 py-2.5 text-[12px] text-[#f4a5b4]">
                {setupError}
              </div>
            )}

            {/* 1. Shape Lock Configuration */}
            <div className="space-y-3 rounded-xl border border-white/[0.08] bg-white/[0.02] p-4">
              <div className="flex items-center justify-between gap-2">
                <div className="text-[13px] font-medium text-[#f5f3ee]">1. Shape Lock Configuration</div>
                <Pill tone={activeCad && activeAsMade ? 'forest' : 'neutral'}>
                  {activeCad && activeAsMade ? 'Models Linked' : 'Awaiting Models'}
                </Pill>
              </div>
              <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                <div className="space-y-1.5 rounded-lg border border-white/[0.07] bg-black/30 p-3">
                  <div className="eyebrow">APPROVED CAD MASTER</div>
                  <div className="text-[12px] text-[#e7cc78] truncate">
                    {activeCad ? `${activeCad.original_filename} (${activeCad.status})` : 'No CAD Master uploaded'}
                  </div>
                  <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-md border border-white/15 px-2.5 py-1 text-[11px] text-[#f5f3ee] hover:border-[#d4af37]/50">
                    <Upload size={12} /> Upload CAD Master
                    <input
                      type="file"
                      accept=".stl,.obj,.glb,.gltf,.step,.stp,.iges,.igs,.3dm"
                      className="hidden"
                      onChange={(e) => {
                        const f = e.target.files?.[0];
                        if (f) void handleFileUpload(f, 'CAD_MASTER');
                        e.target.value = '';
                      }}
                    />
                  </label>
                </div>

                <div className="space-y-1.5 rounded-lg border border-white/[0.07] bg-black/30 p-3">
                  <div className="eyebrow">AS-MADE CAD / STL SCAN</div>
                  <div className="text-[12px] text-[#e7cc78] truncate">
                    {activeAsMade
                      ? `${activeAsMade.original_filename} (${activeAsMade.status})`
                      : 'No As-Made scan uploaded'}
                  </div>
                  <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-md border border-white/15 px-2.5 py-1 text-[11px] text-[#f5f3ee] hover:border-[#d4af37]/50">
                    <Upload size={12} /> Upload As-Made Scan
                    <input
                      type="file"
                      accept=".stl,.obj,.glb,.gltf,.step,.stp,.iges,.igs,.3dm"
                      className="hidden"
                      onChange={(e) => {
                        const f = e.target.files?.[0];
                        if (f) void handleFileUpload(f, 'AS_MADE');
                        e.target.value = '';
                      }}
                    />
                  </label>
                </div>
              </div>
              {activeCad &&
                activeAsMade &&
                activeCad.metadata?.file_sha256 &&
                activeAsMade.metadata?.file_sha256 &&
                activeCad.metadata.file_sha256 === activeAsMade.metadata.file_sha256 && (
                  <div className="rounded-lg border border-[#d4af37]/40 bg-[#d4af37]/10 px-3 py-2 text-[11px] text-[#f4e2a8]">
                    Both models have the exact same file hash (identical geometry). Comparing them will validly show 0.0000 mm deviation — upload an independent As-Made scan for manufacturing verification.
                  </div>
                )}
              <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
                <label className="text-[11px] text-[#98938a]">
                  Dimensional Tolerance (±mm)
                </label>
                <div className="flex items-center gap-2">
                  <input
                    type="number"
                    min="0.05"
                    max="5.0"
                    step="0.05"
                    value={toleranceMm}
                    onChange={(e) => setToleranceMm(Math.max(0.05, Number(e.target.value) || 0.35))}
                    className="atelier-input w-24 py-1 text-[12px]"
                  />
                  <span className="mono text-[11px] text-[#e7cc78]">mm</span>
                </div>
              </div>
            </div>

            {/* 2. Volume Lock Configuration */}
            <div className="space-y-3 rounded-xl border border-white/[0.08] bg-white/[0.02] p-4">
              <div className="flex items-center justify-between gap-2">
                <div className="text-[13px] font-medium text-[#f5f3ee]">2. Volume Lock Configuration</div>
                <Pill tone={activeCad?.metadata?.mesh_valid === false ? 'oxblood' : activeCad?.metadata?.volume_cm3 != null ? 'forest' : 'neutral'}>
                  {activeCad?.metadata?.mesh_valid === false
                    ? 'Non-Watertight Mesh'
                    : activeCad?.metadata?.volume_cm3 != null
                      ? 'Watertight Mesh'
                      : 'Awaiting Mesh'}
                </Pill>
              </div>
              <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
                <div className="rounded-lg border border-white/[0.07] bg-black/30 p-3">
                  <div className="eyebrow">ACTUAL CALCULATED VOLUME</div>
                  <div className="mono mt-1 text-[13px] text-[#e7cc78]">
                    {activeCad?.metadata?.volume_cm3 != null
                      ? `${activeCad.metadata.volume_cm3} cm³ (${(activeCad.metadata.volume_cm3 * 1000).toFixed(1)} mm³)`
                      : activeCad?.metadata
                        ? 'Invalid / Open Mesh'
                        : 'Awaiting CAD Master'}
                  </div>
                </div>
                <div>
                  <label className="eyebrow mb-1 block">EXPECTED VOLUME (CM³)</label>
                  <input
                    type="number"
                    step="0.0001"
                    min="0.0001"
                    placeholder="Enter expected cm³"
                    value={expectedVolumeCm3}
                    onChange={(e) => setExpectedVolumeCm3(e.target.value)}
                    className="atelier-input py-1.5 text-[12px]"
                  />
                </div>
                <div>
                  <label className="eyebrow mb-1 block">PERMITTED DEVIATION (%)</label>
                  <input
                    type="number"
                    step="0.5"
                    min="0.5"
                    max="50"
                    value={permittedVolDevPct}
                    onChange={(e) => setPermittedVolDevPct(Math.max(0.5, Number(e.target.value) || 5.0))}
                    className="atelier-input py-1.5 text-[12px]"
                  />
                </div>
              </div>
            </div>

            {/* 3. Metal Lock Configuration */}
            <div className="space-y-3 rounded-xl border border-white/[0.08] bg-white/[0.02] p-4">
              <div className="flex items-center justify-between gap-2">
                <div className="text-[13px] font-medium text-[#f5f3ee]">3. Metal Lock Configuration</div>
                <Pill tone={selectedMaterialCertId || selectedAssayReportId ? 'gold' : 'neutral'}>
                  {selectedMaterialCertId || selectedAssayReportId ? 'Evidence Attached' : 'Awaiting Evidence'}
                </Pill>
              </div>
              <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
                <div>
                  <label className="eyebrow mb-1 block">EXPECTED METAL TYPE</label>
                  <select
                    className="atelier-input py-1.5 text-[12px]"
                    value={expectedMetalType}
                    onChange={(e) => {
                      const next = e.target.value as 'GOLD' | 'SILVER' | 'PLATINUM';
                      setExpectedMetalType(next);
                      if (next === 'SILVER') {
                        setExpectedPurity('925');
                        setAlloyCode('SILVER_925');
                      } else if (next === 'PLATINUM') {
                        setExpectedPurity('950');
                        setAlloyCode('PLATINUM_950');
                      } else {
                        setExpectedPurity('22K');
                        setAlloyCode('22K');
                      }
                    }}
                  >
                    <option value="GOLD">Gold</option>
                    <option value="SILVER">Silver</option>
                    <option value="PLATINUM">Platinum</option>
                  </select>
                </div>
                <div>
                  <label className="eyebrow mb-1 block">EXPECTED PURITY</label>
                  <input
                    type="text"
                    placeholder="e.g. 22K, 916, 925, 950"
                    value={expectedPurity}
                    onChange={(e) => setExpectedPurity(e.target.value)}
                    className="atelier-input py-1.5 text-[12px]"
                  />
                </div>
                <div>
                  <label className="eyebrow mb-1 block">MEASURED MASS (G)</label>
                  <input
                    type="number"
                    step="0.001"
                    min="0.001"
                    placeholder="Measured weight in g"
                    value={measuredMassG}
                    onChange={(e) => setMeasuredMassG(e.target.value)}
                    className="atelier-input py-1.5 text-[12px]"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                {(['MATERIAL_CERTIFICATE', 'ASSAY_REPORT'] as const).map((kind) => {
                  const docs = (documentsQuery.data?.items || []).filter((d) => d.document_kind === kind);
                  const selectedId = kind === 'MATERIAL_CERTIFICATE' ? selectedMaterialCertId : selectedAssayReportId;
                  const activeDoc = docs.find((d) => d.id === selectedId) || docs[0];
                  return (
                    <div key={kind} className="space-y-1.5 rounded-lg border border-white/[0.07] bg-black/30 p-3">
                      <div className="flex items-center justify-between">
                        <span className="eyebrow">
                          {kind === 'MATERIAL_CERTIFICATE' ? 'MATERIAL CERTIFICATE' : 'ASSAY REPORT'}
                        </span>
                        {activeDoc && (
                          <span className="flex items-center gap-1 text-[10px] text-[#7be0b1]">
                            <FileCheck2 size={11} /> {activeDoc.verification_status}
                          </span>
                        )}
                      </div>
                      <div className="text-[11px] text-[#c7c2b9] truncate">
                        {activeDoc ? activeDoc.original_filename : 'No document uploaded (PDF, PNG, JPG)'}
                      </div>
                      <div className="flex flex-wrap items-center gap-2">
                        <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-md border border-white/15 px-2.5 py-1 text-[11px] text-[#f5f3ee] hover:border-[#d4af37]/50">
                          <Upload size={12} />{' '}
                          {docUploadingKind === kind
                            ? 'Uploading...'
                            : activeDoc
                              ? 'Replace'
                              : kind === 'MATERIAL_CERTIFICATE'
                                ? 'Upload Material Certificate'
                                : 'Upload Assay Report'}
                          <input
                            type="file"
                            accept=".pdf,.png,.jpg,.jpeg"
                            className="hidden"
                            disabled={docUploadingKind !== null}
                            onChange={(e) => {
                              const f = e.target.files?.[0];
                              if (f) void handleEvidenceUpload(f, kind);
                              e.target.value = '';
                            }}
                          />
                        </label>
                        {activeDoc && (
                          <button
                            type="button"
                            onClick={() => void handleEvidenceRemove(activeDoc.id, kind)}
                            className="inline-flex items-center gap-1 rounded-md border border-[#d65c74]/40 px-2 py-1 text-[11px] text-[#f4a5b4] hover:bg-[#441320]/60"
                          >
                            <X size={11} /> Remove
                          </button>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
              <p className="text-[11px] text-[#98938a]">
                CAD geometry or entered metal type alone cannot verify physical composition. Metal Lock requires uploaded certificate/assay evidence and measured mass.
              </p>
            </div>

            <div className="flex flex-wrap items-center justify-end gap-3 border-t border-white/[0.08] pt-4">
              <Button variant="ghost" onClick={() => setShowInspectionSetup(false)}>
                Cancel
              </Button>
              <Button
                disabled={!activeCad || activeCad.status !== 'READY' || compareMutation.isPending || docUploadingKind !== null}
                onClick={() => compareMutation.mutate(true)}
              >
                <Scale size={14} />{' '}
                {compareMutation.isPending ? 'Running Inspection...' : 'Run Inspection'}
              </Button>
            </div>
          </div>
        </div>
      )}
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
