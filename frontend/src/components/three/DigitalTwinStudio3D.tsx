'use client';

import { Component, Suspense, useEffect, useMemo, useRef, useState } from 'react';
import { Canvas, ThreeEvent, useFrame, useThree } from '@react-three/fiber';
import { ContactShadows, Grid, OrbitControls } from '@react-three/drei';
import type { OrbitControls as OrbitControlsImpl } from 'three-stdlib';
import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { Maximize2, Minimize2, RotateCcw, ScanSearch } from 'lucide-react';
import { PalaceEnvironment } from './PalaceEnvironment';

export type TwinViewMode = '3d' | 'heatmap' | 'overlay' | 'side_by_side' | 'cad' | 'as_made';
export type PresentationMaterial = 'gold' | 'silver' | 'platinum' | 'neutral';
export type MeshRenderStyle = 'solid' | 'wireframe' | 'solid_wireframe';

const MATERIAL_PRESETS: Record<
  PresentationMaterial,
  { color: string; metalness: number; roughness: number; clearcoat: number; envMapIntensity: number }
> = {
  gold: { color: '#e2b646', metalness: 0.94, roughness: 0.16, clearcoat: 0.45, envMapIntensity: 1.55 },
  silver: { color: '#dce1e7', metalness: 0.96, roughness: 0.14, clearcoat: 0.4, envMapIntensity: 1.5 },
  platinum: { color: '#c8ced6', metalness: 0.92, roughness: 0.2, clearcoat: 0.35, envMapIntensity: 1.4 },
  neutral: { color: '#a8a29e', metalness: 0.25, roughness: 0.45, clearcoat: 0.1, envMapIntensity: 1.0 },
};

export interface ClientGeometryStats {
  dimensions_mm: { x: number; y: number; z: number };
  vertex_count: number;
  triangle_count: number;
}

interface DigitalTwinStudio3DProps {
  cadUrl: string | null;
  asMadeUrl: string | null;
  heatmapUrl: string | null;
  viewMode: TwinViewMode;
  materialPreset: PresentationMaterial;
  renderStyle: MeshRenderStyle;
  autoSpin: boolean;
  selectedComponent: string | null;
  onSelectComponent: (name: string | null) => void;
  onGeometryMeasured?: (stats: ClientGeometryStats | null) => void;
  toleranceMm?: number;
  emptyMessage?: string;
}

class CanvasErrorBoundary extends Component<
  { children: React.ReactNode },
  { hasError: boolean; message: string }
> {
  constructor(props: { children: React.ReactNode }) {
    super(props);
    this.state = { hasError: false, message: '' };
  }
  static getDerivedStateFromError(error: Error) {
    return { hasError: true, message: error.message || '3D render error' };
  }
  render() {
    if (this.state.hasError) {
      return (
        <div className="flex h-full w-full items-center justify-center p-6 text-center text-[12px] text-[#f4a5b4]">
          Unable to render 3D model: {this.state.message}
        </div>
      );
    }
    return this.props.children;
  }
}

function useLoadedGltfScene(
  url: string | null,
  onMeasured?: (stats: ClientGeometryStats | null) => void
) {
  const [scene, setScene] = useState<THREE.Group | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!url) {
      setScene(null);
      setLoading(false);
      setError(null);
      onMeasured?.(null);
      return;
    }
    let cancelled = false;
    setLoading(true);
    setError(null);
    const loader = new GLTFLoader();
    loader.load(
      url,
      (gltf) => {
        if (cancelled) return;
        const root = gltf.scene.clone(true);
        // Compute raw bounding box & bounding sphere BEFORE display normalization
        const box = new THREE.Box3().setFromObject(root);
        const rawSize = new THREE.Vector3();
        box.getSize(rawSize);
        const sphere = box.getBoundingSphere(new THREE.Sphere());
        const radius = Math.max(sphere.radius, 1e-4);
        const targetRadius = 1.35;
        const scale = targetRadius / radius;

        let vCount = 0;
        let tCount = 0;
        root.traverse((obj) => {
          if ((obj as THREE.Mesh).isMesh) {
            const mesh = obj as THREE.Mesh;
            if (mesh.geometry) {
              if (!mesh.geometry.attributes.normal) {
                mesh.geometry.computeVertexNormals();
              }
              const pos = mesh.geometry.attributes.position;
              if (pos) vCount += pos.count;
              tCount += mesh.geometry.index
                ? Math.floor(mesh.geometry.index.count / 3)
                : pos
                  ? Math.floor(pos.count / 3)
                  : 0;
            }
          }
        });

        onMeasured?.({
          dimensions_mm: {
            x: Number(rawSize.x.toFixed(3)),
            y: Number(rawSize.y.toFixed(3)),
            z: Number(rawSize.z.toFixed(3)),
          },
          vertex_count: vCount,
          triangle_count: tCount,
        });

        root.position.copy(sphere.center).multiplyScalar(-scale);
        root.scale.setScalar(scale);
        setScene(root);
        setLoading(false);
      },
      undefined,
      (err) => {
        if (cancelled) return;
        onMeasured?.(null);
        setError(err instanceof Error ? err.message : 'Failed to load converted GLB.');
        setLoading(false);
      }
    );
    return () => {
      cancelled = true;
    };
  }, [url, onMeasured]);

  return { scene, loading, error };
}

function StyledModel({
  scene,
  mode,
  materialPreset,
  renderStyle,
  selectedComponent,
  onSelectComponent,
}: {
  scene: THREE.Group;
  mode: 'cad' | 'as_made' | 'overlay_cad' | 'overlay_scan' | 'heatmap';
  materialPreset: PresentationMaterial;
  renderStyle: MeshRenderStyle;
  selectedComponent: string | null;
  onSelectComponent: (name: string | null) => void;
}) {
  const preset = MATERIAL_PRESETS[materialPreset];
  const isWireOnly = renderStyle === 'wireframe';
  const showCyanOverlay = renderStyle === 'solid_wireframe';

  const { solidGroup, wireGroup } = useMemo(() => {
    const sGroup = scene.clone(true);
    const wGroup = showCyanOverlay ? scene.clone(true) : null;

    sGroup.traverse((obj) => {
      if ((obj as THREE.Mesh).isMesh) {
        const mesh = obj as THREE.Mesh;
        mesh.castShadow = true;
        mesh.receiveShadow = true;
        const isSelected = Boolean(selectedComponent && mesh.name === selectedComponent);

        if (mode === 'heatmap' && mesh.geometry?.attributes?.color) {
          mesh.material = new THREE.MeshStandardMaterial({
            vertexColors: true,
            metalness: 0.15,
            roughness: 0.45,
            wireframe: isWireOnly,
            side: THREE.DoubleSide,
          });
        } else if (mode === 'overlay_cad') {
          mesh.material = new THREE.MeshPhysicalMaterial({
            color: '#70c2ff',
            metalness: 0.25,
            roughness: 0.3,
            transparent: true,
            opacity: 0.38,
          });
        } else if (mode === 'overlay_scan') {
          mesh.material = new THREE.MeshStandardMaterial({
            color: '#22d3ee',
            metalness: 0.4,
            roughness: 0.3,
            wireframe: true,
          });
        } else if (isWireOnly) {
          mesh.material = new THREE.MeshBasicMaterial({
            color: '#22d3ee',
            wireframe: true,
          });
        } else {
          mesh.material = new THREE.MeshPhysicalMaterial({
            color: isSelected ? '#fff3c4' : preset.color,
            metalness: preset.metalness,
            roughness: mode === 'as_made' ? Math.min(0.35, preset.roughness + 0.08) : preset.roughness,
            clearcoat: preset.clearcoat,
            clearcoatRoughness: 0.12,
            envMapIntensity: preset.envMapIntensity,
          });
        }
      }
    });

    if (wGroup) {
      wGroup.traverse((obj) => {
        if ((obj as THREE.Mesh).isMesh) {
          const mesh = obj as THREE.Mesh;
          mesh.material = new THREE.MeshBasicMaterial({
            color: '#22d3ee',
            wireframe: true,
            transparent: true,
            opacity: 0.55,
            depthTest: true,
          });
        }
      });
    }

    return { solidGroup: sGroup, wireGroup: wGroup };
  }, [scene, mode, preset, isWireOnly, showCyanOverlay, selectedComponent]);

  useEffect(() => {
    return () => {
      solidGroup.traverse((obj) => {
        if ((obj as THREE.Mesh).isMesh) {
          const m = (obj as THREE.Mesh).material;
          if (Array.isArray(m)) m.forEach((mat) => mat.dispose());
          else m?.dispose();
        }
      });
      wireGroup?.traverse((obj) => {
        if ((obj as THREE.Mesh).isMesh) {
          const m = (obj as THREE.Mesh).material;
          if (Array.isArray(m)) m.forEach((mat) => mat.dispose());
          else m?.dispose();
        }
      });
    };
  }, [solidGroup, wireGroup]);

  const handleClick = (e: ThreeEvent<MouseEvent>) => {
    e.stopPropagation();
    if (e.object?.name) {
      onSelectComponent(e.object.name === selectedComponent ? null : e.object.name);
    }
  };

  return (
    <group onClick={handleClick}>
      <primitive object={solidGroup} />
      {wireGroup && <primitive object={wireGroup} />}
    </group>
  );
}

function SceneStage({
  cadScene,
  asMadeScene,
  heatmapScene,
  viewMode,
  materialPreset,
  renderStyle,
  autoSpin,
  selectedComponent,
  onSelectComponent,
  controlsRef,
  resetSignal,
}: {
  cadScene: THREE.Group | null;
  asMadeScene: THREE.Group | null;
  heatmapScene: THREE.Group | null;
  viewMode: TwinViewMode;
  materialPreset: PresentationMaterial;
  renderStyle: MeshRenderStyle;
  autoSpin: boolean;
  selectedComponent: string | null;
  onSelectComponent: (name: string | null) => void;
  controlsRef: React.RefObject<OrbitControlsImpl | null>;
  resetSignal: number;
}) {
  const groupRef = useRef<THREE.Group>(null);
  const pausedUntilRef = useRef<number>(0);
  const { camera, size } = useThree();

  // Fit camera distance from normalized bounding radius (1.35) and viewport aspect/fov
  useEffect(() => {
    const persp = camera as THREE.PerspectiveCamera;
    const fovRad = ((persp.fov || 38) * Math.PI) / 180;
    const aspect = size.width / Math.max(size.height, 1);
    const radius = 1.35;
    const distV = radius / Math.sin(fovRad / 2);
    const dist = aspect < 1 ? distV / aspect : distV;
    camera.position.set(0, radius * 0.65, dist * 0.88);
    camera.lookAt(0, 0, 0);
    if (controlsRef.current) {
      controlsRef.current.target.set(0, 0, 0);
      controlsRef.current.update();
    }
  }, [resetSignal, camera, controlsRef, size.width, size.height, cadScene, asMadeScene, heatmapScene]);

  useFrame((_, delta) => {
    if (groupRef.current && autoSpin && Date.now() > pausedUntilRef.current) {
      groupRef.current.rotation.y += delta * 0.32;
    }
  });

  return (
    <>
      <color attach="background" args={['#09090c']} />
      <PalaceEnvironment mood="studio" />
      <ambientLight intensity={0.45} />
      <directionalLight position={[4, 6, 5]} intensity={2.0} color="#fff4dc" castShadow />
      <directionalLight position={[-4, 3, -3]} intensity={1.0} color="#d4af37" />
      <pointLight position={[0, -2, 3]} intensity={0.6} color="#ffffff" />

      <group ref={groupRef}>
        {(viewMode === '3d' || viewMode === 'cad') && cadScene && (
          <StyledModel
            scene={cadScene}
            mode="cad"
            materialPreset={materialPreset}
            renderStyle={renderStyle}
            selectedComponent={selectedComponent}
            onSelectComponent={onSelectComponent}
          />
        )}
        {viewMode === 'as_made' && asMadeScene && (
          <StyledModel
            scene={asMadeScene}
            mode="as_made"
            materialPreset={materialPreset}
            renderStyle={renderStyle}
            selectedComponent={selectedComponent}
            onSelectComponent={onSelectComponent}
          />
        )}
        {viewMode === 'overlay' && cadScene && (
          <StyledModel
            scene={cadScene}
            mode="overlay_cad"
            materialPreset={materialPreset}
            renderStyle="solid"
            selectedComponent={selectedComponent}
            onSelectComponent={onSelectComponent}
          />
        )}
        {viewMode === 'overlay' && (asMadeScene || cadScene) && (
          <StyledModel
            scene={(asMadeScene || cadScene)!}
            mode="overlay_scan"
            materialPreset={materialPreset}
            renderStyle="wireframe"
            selectedComponent={selectedComponent}
            onSelectComponent={onSelectComponent}
          />
        )}
        {viewMode === 'side_by_side' && cadScene && (
          <group position={[-1.65, 0, 0]} scale={0.78}>
            <StyledModel
              scene={cadScene}
              mode="cad"
              materialPreset={materialPreset}
              renderStyle={renderStyle}
              selectedComponent={selectedComponent}
              onSelectComponent={onSelectComponent}
            />
          </group>
        )}
        {viewMode === 'side_by_side' && asMadeScene && (
          <group position={[1.65, 0, 0]} scale={0.78}>
            <StyledModel
              scene={asMadeScene}
              mode="as_made"
              materialPreset={materialPreset}
              renderStyle={renderStyle}
              selectedComponent={selectedComponent}
              onSelectComponent={onSelectComponent}
            />
          </group>
        )}
        {viewMode === 'heatmap' && heatmapScene && (
          <StyledModel
            scene={heatmapScene}
            mode="heatmap"
            materialPreset={materialPreset}
            renderStyle={renderStyle}
            selectedComponent={selectedComponent}
            onSelectComponent={onSelectComponent}
          />
        )}
      </group>

      <Grid
        position={[0, -1.55, 0]}
        args={[12, 12]}
        cellSize={0.45}
        cellThickness={0.5}
        cellColor="#262420"
        sectionSize={1.8}
        sectionThickness={0.8}
        sectionColor="#4e4124"
        fadeDistance={10}
      />
      <ContactShadows position={[0, -1.53, 0]} opacity={0.55} scale={6} blur={2.2} far={3} color="#000000" />
      <OrbitControls
        ref={controlsRef as React.RefObject<OrbitControlsImpl>}
        enableDamping
        dampingFactor={0.07}
        minDistance={1.2}
        maxDistance={12}
        onStart={() => {
          pausedUntilRef.current = Date.now() + 3000;
        }}
      />
    </>
  );
}

export default function DigitalTwinStudio3D(props: DigitalTwinStudio3DProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const controlsRef = useRef<OrbitControlsImpl | null>(null);
  const [resetSignal, setResetSignal] = useState(0);
  const [isFullscreen, setIsFullscreen] = useState(false);

  const cad = useLoadedGltfScene(props.cadUrl, props.onGeometryMeasured);
  const asMade = useLoadedGltfScene(props.asMadeUrl);
  const heatmap = useLoadedGltfScene(props.heatmapUrl);

  const toggleFullscreen = async () => {
    if (!containerRef.current) return;
    if (!document.fullscreenElement) {
      await containerRef.current.requestFullscreen().catch(() => {});
      setIsFullscreen(true);
    } else {
      await document.exitFullscreen().catch(() => {});
      setIsFullscreen(false);
    }
  };

  const activeLoading =
    ((props.viewMode === '3d' || props.viewMode === 'cad' || props.viewMode === 'overlay') && cad.loading) ||
    (props.viewMode === 'side_by_side' && (cad.loading || asMade.loading)) ||
    (props.viewMode === 'as_made' && asMade.loading) ||
    (props.viewMode === 'heatmap' && heatmap.loading);

  const activeError =
    ((props.viewMode === '3d' || props.viewMode === 'cad') && cad.error) ||
    (props.viewMode === 'side_by_side' && (cad.error || asMade.error)) ||
    (props.viewMode === 'as_made' && asMade.error) ||
    (props.viewMode === 'heatmap' && heatmap.error) ||
    null;

  const hasRenderableForMode =
    ((props.viewMode === '3d' || props.viewMode === 'cad') && Boolean(cad.scene)) ||
    (props.viewMode === 'as_made' && Boolean(asMade.scene)) ||
    (props.viewMode === 'side_by_side' && Boolean(cad.scene || asMade.scene)) ||
    (props.viewMode === 'overlay' && Boolean(cad.scene || asMade.scene)) ||
    (props.viewMode === 'heatmap' && Boolean(heatmap.scene));

  return (
    <div
      ref={containerRef}
      className="relative h-[460px] w-full overflow-hidden rounded-2xl border border-white/[0.1] bg-[#09090c] md:h-[560px]"
    >
      <CanvasErrorBoundary>
        <Canvas shadows dpr={[1, 2]} camera={{ position: [0, 0.9, 3.6], fov: 38 }}>
          <Suspense fallback={null}>
            <SceneStage
              cadScene={cad.scene}
              asMadeScene={asMade.scene}
              heatmapScene={heatmap.scene}
              viewMode={props.viewMode}
              materialPreset={props.materialPreset}
              renderStyle={props.renderStyle}
              autoSpin={props.autoSpin}
              selectedComponent={props.selectedComponent}
              onSelectComponent={props.onSelectComponent}
              controlsRef={controlsRef}
              resetSignal={resetSignal}
            />
          </Suspense>
        </Canvas>
      </CanvasErrorBoundary>

      <div className="pointer-events-none absolute inset-x-4 top-4 flex items-center justify-between">
        <div className="pointer-events-auto flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => setResetSignal((n) => n + 1)}
            className="inline-flex items-center gap-1 rounded-full border border-white/[0.14] bg-black/75 px-3 py-1 font-mono text-[10px] text-[#e7cc78] backdrop-blur-md hover:border-[#d4af37]/60"
            title="Reset camera & fit model"
          >
            <RotateCcw size={11} /> Reset
          </button>
          <button
            type="button"
            onClick={() => setResetSignal((n) => n + 1)}
            className="inline-flex items-center gap-1 rounded-full border border-white/[0.14] bg-black/75 px-3 py-1 font-mono text-[10px] text-[#d8d4cc] backdrop-blur-md hover:border-[#d4af37]/60"
            title="Fit model to viewport"
          >
            <ScanSearch size={11} /> Fit
          </button>
          <button
            type="button"
            onClick={() => void toggleFullscreen()}
            className="inline-flex items-center gap-1 rounded-full border border-white/[0.14] bg-black/75 px-3 py-1 font-mono text-[10px] text-[#d8d4cc] backdrop-blur-md hover:border-[#d4af37]/60"
            title="Toggle fullscreen"
          >
            {isFullscreen ? <Minimize2 size={11} /> : <Maximize2 size={11} />}
          </button>
        </div>

        <span className="rounded-full border border-white/[0.12] bg-black/75 px-3 py-1 font-mono text-[10px] tracking-wider text-[#e7cc78] backdrop-blur-md">
          {props.viewMode.toUpperCase()} · {props.materialPreset.toUpperCase()}
        </span>
      </div>

      {activeLoading && (
        <div className="pointer-events-none absolute inset-0 flex items-center justify-center bg-black/50 backdrop-blur-xs">
          <span className="font-mono text-[11px] uppercase tracking-widest text-[#e7cc78]">
            Loading Converted 3D Model...
          </span>
        </div>
      )}

      {!activeLoading && activeError && (
        <div className="pointer-events-none absolute inset-0 flex items-center justify-center bg-black/60 p-6 text-center">
          <span className="text-[12px] text-[#f4a5b4]">{activeError}</span>
        </div>
      )}

      {!activeLoading && !activeError && !hasRenderableForMode && (
        <div className="pointer-events-none absolute inset-0 flex items-center justify-center p-6 text-center">
          <div className="rounded-xl border border-white/[0.1] bg-black/70 px-5 py-4 text-[12px] text-[#c7c2b9] backdrop-blur-md">
            {props.emptyMessage || 'Upload your first CAD model to begin.'}
          </div>
        </div>
      )}

      {props.viewMode === 'heatmap' && hasRenderableForMode && (() => {
        const tol = props.toleranceMm ?? 0.35;
        return (
          <div className="pointer-events-none absolute bottom-4 left-4 flex flex-wrap items-center gap-3 rounded-xl border border-white/[0.12] bg-black/80 px-3.5 py-2 text-[10px] text-[#e6e2da] backdrop-blur-md">
            <span className="flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-full bg-[#228b5e]" /> 0–{(tol * 0.5).toFixed(2)} mm
            </span>
            <span className="flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-full bg-[#bed24b]" /> {(tol * 0.5).toFixed(2)}–{tol.toFixed(2)} mm
            </span>
            <span className="flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-full bg-[#f97316]" /> {tol.toFixed(2)}–{(tol * 1.5).toFixed(2)} mm
            </span>
            <span className="flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-full bg-[#dc2626]" /> &gt; {(tol * 1.5).toFixed(2)} mm
            </span>
          </div>
        );
      })()}

      {props.viewMode === 'side_by_side' && hasRenderableForMode && (
        <div className="pointer-events-none absolute bottom-4 left-4 right-4 flex justify-between px-4 font-mono text-[10px] tracking-wider">
          <span className="rounded-full border border-white/[0.12] bg-black/75 px-3 py-1 text-[#e7cc78] backdrop-blur-md">
            LEFT · CAD MASTER
          </span>
          <span className="rounded-full border border-white/[0.12] bg-black/75 px-3 py-1 text-[#67e8f9] backdrop-blur-md">
            RIGHT · AS-MADE SCAN
          </span>
        </div>
      )}

      {props.selectedComponent && (
        <div className="pointer-events-none absolute bottom-4 right-4 rounded-full border border-[#d4af37]/40 bg-black/80 px-3 py-1 font-mono text-[10px] text-[#e7cc78]">
          Component: {props.selectedComponent}
        </div>
      )}
    </div>
  );
}
