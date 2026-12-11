'use client';

import { Suspense, useMemo, useRef } from 'react';
import { Canvas, useFrame } from '@react-three/fiber';
import { ContactShadows, Grid, OrbitControls } from '@react-three/drei';
import * as THREE from 'three';
import { PalaceEnvironment } from './PalaceEnvironment';

export type TwinViewMode = 'overlay' | 'heatmap' | 'cad' | 'as_made';

interface DigitalTwinStudio3DProps {
  designType: 'pendant' | 'jhumka' | 'kada';
  viewMode: TwinViewMode;
  wireframe: boolean;
  autoSpin: boolean;
  deviationAmplitudeMm: number;
  toleranceMm: number;
}

/**
 * Generates a vertex-colored geometry for CAD vs As-Made deviation heatmap.
 * Colors follow CLAUDE.md Rule 7 semantics:
 *   Emerald (#2d7a58) = within tolerance
 *   Amber (#d4882a) = near tolerance boundary
 *   Crimson (#b83247) = exceeds tolerance
 */
function buildDeformedGeometry(
  designType: 'pendant' | 'jhumka' | 'kada',
  deviationAmp: number,
  toleranceMm: number,
  isAsMade: boolean
) {
  let geo: THREE.BufferGeometry;
  if (designType === 'kada') {
    geo = new THREE.TorusGeometry(0.95, 0.24, 48, 120);
  } else if (designType === 'jhumka') {
    geo = new THREE.ConeGeometry(0.85, 1.35, 64, 32, true);
  } else {
    geo = new THREE.TorusKnotGeometry(0.68, 0.19, 160, 28, 2, 3);
  }

  const pos = geo.attributes.position;
  const colors = new Float32Array(pos.count * 3);
  const emerald = new THREE.Color('#2d7a58');
  const amber = new THREE.Color('#d4882a');
  const crimson = new THREE.Color('#b83247');
  const tmpColor = new THREE.Color();

  for (let i = 0; i < pos.count; i++) {
    const x = pos.getX(i);
    const y = pos.getY(i);
    const z = pos.getZ(i);

    // Deterministic spatial deviation field simulating hand-crafted variance
    const wave =
      Math.sin(x * 3.4 + y * 2.1) * Math.cos(z * 2.8) * 0.65 +
      Math.sin(y * 5.2 - z * 1.9) * 0.35;
    const localDevMm = Math.abs(wave) * deviationAmp;

    if (isAsMade) {
      const factor = 1 + wave * (deviationAmp * 0.045);
      pos.setXYZ(i, x * factor, y * factor, z * factor);
    }

    const ratio = toleranceMm > 0 ? localDevMm / toleranceMm : 0;
    if (ratio <= 0.72) {
      tmpColor.copy(emerald);
    } else if (ratio <= 1.15) {
      tmpColor.copy(emerald).lerp(amber, (ratio - 0.72) / 0.43);
    } else {
      tmpColor.copy(amber).lerp(crimson, Math.min(1, (ratio - 1.15) / 0.85));
    }
    colors[i * 3] = tmpColor.r;
    colors[i * 3 + 1] = tmpColor.g;
    colors[i * 3 + 2] = tmpColor.b;
  }

  geo.setAttribute('color', new THREE.BufferAttribute(colors, 3));
  geo.computeVertexNormals();
  return geo;
}

function TwinComparisonMeshes({
  designType,
  viewMode,
  wireframe,
  autoSpin,
  deviationAmplitudeMm,
  toleranceMm,
}: DigitalTwinStudio3DProps) {
  const groupRef = useRef<THREE.Group>(null);

  const cadGeo = useMemo(
    () => buildDeformedGeometry(designType, 0, toleranceMm, false),
    [designType, toleranceMm]
  );
  const asMadeGeo = useMemo(
    () => buildDeformedGeometry(designType, deviationAmplitudeMm, toleranceMm, true),
    [designType, deviationAmplitudeMm, toleranceMm]
  );

  useFrame((_, delta) => {
    if (groupRef.current && autoSpin) {
      groupRef.current.rotation.y += delta * 0.35;
    }
  });

  const baseRotation: [number, number, number] =
    designType === 'kada' ? [Math.PI * 0.35, 0, 0] : [0.1, 0, 0];

  return (
    <group ref={groupRef} rotation={baseRotation}>
      {/* CAD Master Geometry */}
      {(viewMode === 'cad' || viewMode === 'overlay') && (
        <mesh geometry={cadGeo}>
          <meshPhysicalMaterial
            color={viewMode === 'overlay' ? '#70c2ff' : '#d4af37'}
            metalness={viewMode === 'overlay' ? 0.25 : 0.94}
            roughness={viewMode === 'overlay' ? 0.3 : 0.16}
            transparent={viewMode === 'overlay'}
            opacity={viewMode === 'overlay' ? 0.32 : 1}
            wireframe={wireframe || viewMode === 'overlay'}
            side={THREE.DoubleSide}
          />
        </mesh>
      )}

      {/* As-Made Scan / Deviation Heatmap Geometry */}
      {(viewMode === 'as_made' || viewMode === 'overlay' || viewMode === 'heatmap') && (
        <mesh geometry={asMadeGeo} castShadow>
          {viewMode === 'heatmap' ? (
            <meshStandardMaterial
              vertexColors
              roughness={0.32}
              metalness={0.22}
              wireframe={wireframe}
              side={THREE.DoubleSide}
            />
          ) : (
            <meshPhysicalMaterial
              color="#e4b743"
              metalness={0.95}
              roughness={0.16}
              clearcoat={0.25}
              wireframe={wireframe}
              side={THREE.DoubleSide}
            />
          )}
        </mesh>
      )}
    </group>
  );
}

export default function DigitalTwinStudio3D(props: DigitalTwinStudio3DProps) {
  return (
    <div className="relative h-[430px] w-full overflow-hidden rounded-2xl border border-white/[0.09] bg-[#0b0b0e] md:h-[500px]">
      <Canvas shadows camera={{ position: [0, 0.7, 3.6], fov: 40 }} dpr={[1, 1.75]}>
        <color attach="background" args={['#0b0b0e']} />
        <ambientLight intensity={0.5} color="#fff7e8" />
        <spotLight position={[4, 5, 4]} intensity={78} angle={0.4} penumbra={1} castShadow />
        <pointLight position={[-4, 1, -2]} intensity={14} color="#d4af37" />

        <Suspense fallback={null}>
          <PalaceEnvironment mood="studio" />
          <TwinComparisonMeshes {...props} />
          <Grid
            position={[0, -1.25, 0]}
            args={[10, 10]}
            cellSize={0.35}
            cellThickness={0.5}
            cellColor="#26262c"
            sectionSize={1.4}
            sectionThickness={1}
            sectionColor="#6b5a30"
            fadeDistance={8}
          />
          <ContactShadows position={[0, -1.24, 0]} opacity={0.55} scale={5} blur={2.4} />
        </Suspense>

        <OrbitControls enablePan={false} minDistance={2.2} maxDistance={6.5} />
      </Canvas>

      {/* Heatmap Legend HUD */}
      <div className="pointer-events-none absolute bottom-3 left-3 right-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-3 rounded-lg border border-white/[0.1] bg-black/75 px-3 py-1.5 text-[10px] backdrop-blur-md">
          <span className="flex items-center gap-1.5 text-[#7be0b1]">
            <i className="h-2 w-2 rounded-full bg-[#2d7a58]" /> Within Tolerance (&le; {props.toleranceMm.toFixed(2)} mm)
          </span>
          <span className="flex items-center gap-1.5 text-[#f0ba6d]">
            <i className="h-2 w-2 rounded-full bg-[#d4882a]" /> Review Band
          </span>
          <span className="flex items-center gap-1.5 text-[#f4a5b4]">
            <i className="h-2 w-2 rounded-full bg-[#b83247]" /> Deviation Flag
          </span>
        </div>
        <span className="rounded-lg border border-white/[0.1] bg-black/75 px-2.5 py-1 font-mono text-[10px] text-[#e7cc78]">
          {props.viewMode.toUpperCase()} · SIMULATED DEMO
        </span>
      </div>
    </div>
  );
}
