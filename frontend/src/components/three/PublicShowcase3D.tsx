'use client';

import { Suspense, useRef, useState } from 'react';
import { Canvas, useFrame } from '@react-three/fiber';
import { ContactShadows, Float, OrbitControls } from '@react-three/drei';
import * as THREE from 'three';
import { RotateCw } from 'lucide-react';
import { PalaceEnvironment } from './PalaceEnvironment';

export type ShowcasePieceId = 'gold_ring' | 'diamond_ring' | 'interlocking' | 'pendant' | 'bracelet';

const SHOWCASE_PIECES: { id: ShowcasePieceId; title: string; subtitle: string }[] = [
  { id: 'gold_ring', title: 'Gold Ring', subtitle: '22K Sculpted Band · Auto-Revolving' },
  { id: 'diamond_ring', title: 'Diamond Ring', subtitle: 'Platinum Solitaire · Faceted Crown' },
  { id: 'interlocking', title: 'Interlocking Rings', subtitle: 'Dual 22K & 18K Rose Bands' },
  { id: 'pendant', title: 'Heritage Pendant', subtitle: '24K Halo & Crystal Core' },
  { id: 'bracelet', title: 'Architectural Bracelet', subtitle: '22K Open Cuff · Studio Finish' },
];

function ShowcaseGeometry({ piece, autoSpin }: { piece: ShowcasePieceId; autoSpin: boolean }) {
  const ref = useRef<THREE.Group>(null);
  const pausedUntilRef = useRef<number>(0);

  useFrame((_, delta) => {
    if (ref.current && autoSpin && Date.now() > pausedUntilRef.current) {
      ref.current.rotation.y += delta * 0.42;
    }
  });

  return (
    <Float speed={1.1} rotationIntensity={0.08} floatIntensity={0.18}>
      <group ref={ref}>
        {piece === 'gold_ring' && (
          <group rotation={[Math.PI * 0.28, 0.3, 0]}>
            <mesh castShadow>
              <torusGeometry args={[0.85, 0.16, 48, 128]} />
              <meshPhysicalMaterial color="#e2b646" metalness={0.96} roughness={0.12} clearcoat={0.4} />
            </mesh>
            <mesh rotation={[Math.PI * 0.5, 0, 0]} position={[0, 0, 0]}>
              <torusGeometry args={[0.85, 0.025, 16, 96]} />
              <meshPhysicalMaterial color="#f5d97e" metalness={0.98} roughness={0.08} />
            </mesh>
          </group>
        )}

        {piece === 'diamond_ring' && (
          <group rotation={[0.26, 0.35, 0]}>
            <mesh castShadow>
              <torusGeometry args={[0.84, 0.11, 40, 120]} />
              <meshPhysicalMaterial color="#e3e6eb" metalness={0.95} roughness={0.12} clearcoat={0.35} />
            </mesh>
            {[0, Math.PI / 2, Math.PI, (Math.PI * 3) / 2].map((a, idx) => (
              <mesh
                key={idx}
                position={[Math.cos(a) * 0.18, 0.98, Math.sin(a) * 0.18]}
                rotation={[Math.sin(a) * 0.18, 0, -Math.cos(a) * 0.18]}
              >
                <cylinderGeometry args={[0.024, 0.038, 0.34, 12]} />
                <meshStandardMaterial color="#e3e6eb" metalness={0.96} roughness={0.12} />
              </mesh>
            ))}
            <mesh position={[0, 1.12, 0]} castShadow>
              <octahedronGeometry args={[0.31, 1]} />
              <meshPhysicalMaterial
                color="#f7fbff"
                metalness={0.05}
                roughness={0.03}
                transmission={0.72}
                ior={2.4}
                thickness={1.4}
                clearcoat={1}
              />
            </mesh>
          </group>
        )}

        {piece === 'interlocking' && (
          <group>
            <mesh rotation={[0.6, 0.3, 0]} position={[-0.25, 0, 0]} castShadow>
              <torusGeometry args={[0.68, 0.11, 40, 120]} />
              <meshPhysicalMaterial color="#e2b646" metalness={0.96} roughness={0.12} clearcoat={0.35} />
            </mesh>
            <mesh rotation={[-0.6, -0.3, Math.PI * 0.45]} position={[0.25, 0, 0]} castShadow>
              <torusGeometry args={[0.68, 0.11, 40, 120]} />
              <meshPhysicalMaterial color="#dfa48a" metalness={0.96} roughness={0.14} clearcoat={0.35} />
            </mesh>
          </group>
        )}

        {piece === 'pendant' && (
          <group>
            <mesh castShadow>
              <torusGeometry args={[0.72, 0.08, 36, 120]} />
              <meshPhysicalMaterial color="#edc045" metalness={0.96} roughness={0.12} clearcoat={0.4} />
            </mesh>
            <mesh position={[0, 0.86, 0]}>
              <torusGeometry args={[0.14, 0.03, 20, 48]} />
              <meshPhysicalMaterial color="#edc045" metalness={0.96} roughness={0.12} />
            </mesh>
            <mesh castShadow>
              <octahedronGeometry args={[0.34, 0]} />
              <meshPhysicalMaterial
                color="#fff8e8"
                metalness={0.06}
                roughness={0.04}
                transmission={0.65}
                ior={2.2}
                thickness={1.2}
                clearcoat={1}
              />
            </mesh>
          </group>
        )}

        {piece === 'bracelet' && (
          <group rotation={[Math.PI * 0.36, 0.22, 0]}>
            <mesh castShadow rotation={[0, 0, -Math.PI * 0.78]}>
              <torusGeometry args={[0.9, 0.18, 44, 128, Math.PI * 1.56]} />
              <meshPhysicalMaterial color="#e2b646" metalness={0.96} roughness={0.12} clearcoat={0.35} />
            </mesh>
          </group>
        )}
      </group>
    </Float>
  );
}

export default function PublicShowcase3D() {
  const [activePiece, setActivePiece] = useState<ShowcasePieceId>('diamond_ring');
  const [autoSpin, setAutoSpin] = useState(true);
  const current = SHOWCASE_PIECES.find((p) => p.id === activePiece) || SHOWCASE_PIECES[0];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-2">
          {SHOWCASE_PIECES.map((p) => (
            <button
              key={p.id}
              type="button"
              onClick={() => setActivePiece(p.id)}
              className={`rounded-full border px-4 py-1.5 text-[12px] font-medium transition ${
                activePiece === p.id
                  ? 'border-[#d4af37]/70 bg-[#d4af37]/15 text-[#f4e2a8]'
                  : 'border-white/[0.1] bg-white/[0.02] text-[#98938a] hover:text-white'
              }`}
            >
              {p.title}
            </button>
          ))}
        </div>

        <button
          type="button"
          onClick={() => setAutoSpin((v) => !v)}
          className={`inline-flex items-center gap-1.5 rounded-full border px-3.5 py-1.5 text-[11px] font-medium ${
            autoSpin ? 'border-[#d4af37]/60 bg-[#d4af37]/15 text-[#f4e2a8]' : 'border-white/[0.1] text-[#98938a]'
          }`}
        >
          <RotateCw size={12} /> {autoSpin ? 'Spinning' : 'Paused'}
        </button>
      </div>

      <div className="relative h-[420px] w-full overflow-hidden rounded-2xl border border-white/[0.1] bg-[#0b0b0e] md:h-[480px]">
        <Canvas shadows dpr={[1, 2]} camera={{ position: [0, 0.5, 3.3], fov: 38 }}>
          <color attach="background" args={['#09090c']} />
          <ambientLight intensity={0.45} />
          <spotLight position={[3, 4, 4]} intensity={75} angle={0.4} penumbra={1} color="#fff7e8" castShadow />
          <Suspense fallback={null}>
            <PalaceEnvironment mood="studio" />
            <ShowcaseGeometry piece={activePiece} autoSpin={autoSpin} />
            <ContactShadows position={[0, -1.05, 0]} opacity={0.5} scale={4} blur={2.4} />
          </Suspense>
          <OrbitControls enableZoom={true} enablePan={false} minDistance={1.9} maxDistance={6.5} />
        </Canvas>

        <div className="pointer-events-none absolute bottom-4 left-4 right-4 flex flex-wrap items-center justify-between gap-2">
          <div className="rounded-xl border border-white/[0.12] bg-black/75 px-4 py-2 backdrop-blur-md">
            <div className="font-editorial text-[18px] font-medium text-[#f5f3ee]">{current.title}</div>
            <div className="mono text-[10px] text-[#e7cc78]">{current.subtitle}</div>
          </div>
          <span className="rounded-full border border-white/[0.12] bg-black/75 px-3 py-1 font-mono text-[10px] text-[#98938a] backdrop-blur-md">
            DRAG TO ROTATE · SCROLL TO ZOOM
          </span>
        </div>
      </div>
    </div>
  );
}
