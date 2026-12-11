'use client';

import { Suspense, useMemo, useRef, useState } from 'react';
import { Canvas, useFrame } from '@react-three/fiber';
import { ContactShadows, Float, OrbitControls, Sparkles } from '@react-three/drei';
import * as THREE from 'three';
import { RotateCw } from 'lucide-react';
import { PalaceEnvironment } from './PalaceEnvironment';

export type ModernPieceId = 'ring' | 'cuff' | 'pendant';
export type MetalFinishId = '22k' | 'rose' | 'platinum';

const PIECES: { id: ModernPieceId; label: string; spec: string }[] = [
  { id: 'ring', label: 'Solitaire Ring', spec: '22K · 8.40 g · Brilliant Cut' },
  { id: 'cuff', label: 'Architectural Cuff', spec: '22K · 29.80 g · Sculpted Band' },
  { id: 'pendant', label: 'Halo Medallion', spec: '24K · 18.60 g · Heritage Coin' },
];

const METALS: { id: MetalFinishId; label: string; color: string; swatch: string }[] = [
  { id: '22k', label: '22K Gold', color: '#e2b646', swatch: 'bg-[#e2b646]' },
  { id: 'rose', label: '18K Rose', color: '#dfa48a', swatch: 'bg-[#dfa48a]' },
  { id: 'platinum', label: 'Platinum', color: '#e3e6eb', swatch: 'bg-[#e3e6eb]' },
];

function MinimalPedestal() {
  return (
    <group position={[0, -1.25, 0]}>
      <mesh receiveShadow>
        <cylinderGeometry args={[1.38, 1.46, 0.08, 64]} />
        <meshStandardMaterial color="#141418" roughness={0.35} metalness={0.4} />
      </mesh>
      <mesh position={[0, 0.045, 0]} rotation={[Math.PI / 2, 0, 0]}>
        <torusGeometry args={[1.37, 0.012, 16, 80]} />
        <meshStandardMaterial color="#d4af37" metalness={0.94} roughness={0.18} />
      </mesh>
      {/* Subtle Architectural Halo Behind Piece */}
      <mesh position={[0, 1.45, -1.1]}>
        <torusGeometry args={[1.65, 0.015, 16, 96]} />
        <meshStandardMaterial color="#d4af37" metalness={0.9} roughness={0.22} transparent opacity={0.45} />
      </mesh>
    </group>
  );
}

function SolitaireRingMesh({ metalColor }: { metalColor: string }) {
  const accentStones = useMemo(() => {
    return Array.from({ length: 12 }, (_, i) => {
      const a = ((i - 5.5) / 14) * Math.PI * 0.9 + Math.PI / 2;
      return [Math.cos(a) * 0.96, Math.sin(a) * 0.96, 0] as [number, number, number];
    });
  }, []);

  return (
    <group rotation={[0.25, 0.35, 0]}>
      {/* Main Knife-Edge Band */}
      <mesh castShadow>
        <torusGeometry args={[0.88, 0.125, 40, 120]} />
        <meshPhysicalMaterial
          color={metalColor}
          metalness={0.97}
          roughness={0.1}
          clearcoat={0.35}
          clearcoatRoughness={0.08}
        />
      </mesh>

      {/* Cathedral Prong Setting */}
      {[0, Math.PI / 2, Math.PI, (Math.PI * 3) / 2].map((a, idx) => (
        <mesh
          key={idx}
          position={[Math.cos(a) * 0.19, 1.04, Math.sin(a) * 0.19]}
          rotation={[Math.sin(a) * 0.18, 0, -Math.cos(a) * 0.18]}
        >
          <cylinderGeometry args={[0.025, 0.04, 0.36, 12]} />
          <meshStandardMaterial color={metalColor} metalness={0.97} roughness={0.12} />
        </mesh>
      ))}

      {/* Center Faceted Solitaire Diamond */}
      <mesh position={[0, 1.16, 0]} castShadow>
        <octahedronGeometry args={[0.31, 1]} />
        <meshPhysicalMaterial
          color="#f7fbff"
          metalness={0.05}
          roughness={0.03}
          transmission={0.68}
          ior={2.4}
          thickness={1.4}
          clearcoat={1}
        />
      </mesh>

      {/* Pavé Micro Stones */}
      {accentStones.map((p, idx) => (
        <mesh key={idx} position={p}>
          <sphereGeometry args={[0.028, 10, 10]} />
          <meshPhysicalMaterial color="#ffffff" metalness={0.1} roughness={0.05} clearcoat={1} />
        </mesh>
      ))}
    </group>
  );
}

function ArchitecturalCuffMesh({ metalColor }: { metalColor: string }) {
  const dots = useMemo(() => {
    return Array.from({ length: 16 }, (_, i) => {
      const a = (i / 15) * Math.PI * 1.45 - Math.PI * 0.72;
      return [Math.cos(a) * 0.96, Math.sin(a) * 0.96, 0] as [number, number, number];
    });
  }, []);

  return (
    <group rotation={[Math.PI * 0.38, 0.25, 0]}>
      {/* Open Sculpted Split Cuff */}
      <mesh castShadow rotation={[0, 0, -Math.PI * 0.78]}>
        <torusGeometry args={[0.88, 0.18, 40, 120, Math.PI * 1.56]} />
        <meshPhysicalMaterial
          color={metalColor}
          metalness={0.97}
          roughness={0.12}
          clearcoat={0.3}
          clearcoatRoughness={0.1}
        />
      </mesh>
      {/* Inner Chamfered Line */}
      <mesh rotation={[0, 0, -Math.PI * 0.76]}>
        <torusGeometry args={[0.92, 0.03, 16, 96, Math.PI * 1.52]} />
        <meshStandardMaterial color="#f5e3a4" metalness={0.98} roughness={0.1} />
      </mesh>
      {dots.map((p, idx) => (
        <mesh key={idx} position={p}>
          <sphereGeometry args={[0.032, 12, 12]} />
          <meshPhysicalMaterial color="#ffffff" metalness={0.15} roughness={0.06} clearcoat={1} />
        </mesh>
      ))}
    </group>
  );
}

function HaloPendantMesh({ metalColor }: { metalColor: string }) {
  return (
    <group rotation={[0.15, 0, 0]}>
      {/* Bail Ring */}
      <mesh position={[0, 1.05, 0]}>
        <torusGeometry args={[0.14, 0.035, 18, 48]} />
        <meshStandardMaterial color={metalColor} metalness={0.97} roughness={0.12} />
      </mesh>
      {/* Outer Geometric Halo */}
      <mesh castShadow>
        <torusGeometry args={[0.78, 0.065, 32, 96]} />
        <meshPhysicalMaterial color={metalColor} metalness={0.97} roughness={0.12} clearcoat={0.3} />
      </mesh>
      {/* Inner Beveled Medallion */}
      <mesh rotation={[Math.PI / 2, 0, 0]} castShadow>
        <cylinderGeometry args={[0.48, 0.48, 0.08, 48]} />
        <meshPhysicalMaterial color={metalColor} metalness={0.97} roughness={0.14} />
      </mesh>
      {/* Center Emerald-Cut Gem */}
      <mesh position={[0, 0, 0.06]}>
        <octahedronGeometry args={[0.24, 0]} />
        <meshPhysicalMaterial
          color="#f7fbff"
          metalness={0.05}
          roughness={0.04}
          transmission={0.62}
          ior={2.2}
          thickness={1.1}
          clearcoat={1}
        />
      </mesh>
    </group>
  );
}

function ShowcasePiece({
  piece,
  metalColor,
  autoRotate,
}: {
  piece: ModernPieceId;
  metalColor: string;
  autoRotate: boolean;
}) {
  const ref = useRef<THREE.Group>(null);
  useFrame((state, delta) => {
    if (!ref.current) return;
    if (autoRotate) ref.current.rotation.y += delta * 0.38;
    ref.current.position.y = Math.sin(state.clock.elapsedTime * 1.15) * 0.05;
  });

  return (
    <Float speed={1.2} rotationIntensity={0.1} floatIntensity={0.22}>
      <group ref={ref}>
        {piece === 'ring' && <SolitaireRingMesh metalColor={metalColor} />}
        {piece === 'cuff' && <ArchitecturalCuffMesh metalColor={metalColor} />}
        {piece === 'pendant' && <HaloPendantMesh metalColor={metalColor} />}
      </group>
    </Float>
  );
}

export default function MysuruPalaceHero3D() {
  const [selectedPiece, setSelectedPiece] = useState<ModernPieceId>('ring');
  const [metalFinish, setMetalFinish] = useState<MetalFinishId>('22k');
  const [autoRotate, setAutoRotate] = useState(true);

  const activePiece = PIECES.find((p) => p.id === selectedPiece) || PIECES[0];
  const activeMetal = METALS.find((m) => m.id === metalFinish) || METALS[0];

  return (
    <div className="relative h-[410px] w-full overflow-hidden rounded-2xl border border-white/[0.09] bg-[#0b0b0e] md:h-[450px]">
      {/* Minimal Top-Right Controls */}
      <div className="pointer-events-none absolute inset-x-0 top-0 z-10 flex items-center justify-between p-4">
        <span className="font-mono text-[10px] uppercase tracking-[0.16em] text-[#98938a]">
          INTERACTIVE 3D STUDIO
        </span>
        <div className="pointer-events-auto flex items-center gap-2">
          <div className="flex items-center gap-1 rounded-full border border-white/[0.1] bg-black/50 p-1 backdrop-blur-md">
            {METALS.map((m) => (
              <button
                key={m.id}
                type="button"
                onClick={() => setMetalFinish(m.id)}
                className={`flex items-center gap-1.5 rounded-full px-2 py-1 text-[10px] transition ${
                  metalFinish === m.id ? 'bg-white/[0.12] text-white' : 'text-[#98938a] hover:text-white'
                }`}
                title={m.label}
              >
                <span className={`h-2 w-2 rounded-full ${m.swatch}`} />
                <span className="hidden sm:inline">{m.label}</span>
              </button>
            ))}
          </div>
          <button
            type="button"
            onClick={() => setAutoRotate((v) => !v)}
            className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-1.5 text-[10px] backdrop-blur-md transition ${
              autoRotate
                ? 'border-[#d4af37]/45 bg-[#d4af37]/15 text-[#e7cc78]'
                : 'border-white/[0.1] bg-black/50 text-[#98938a]'
            }`}
          >
            <RotateCw size={11} />
          </button>
        </div>
      </div>

      {/* Three.js Stage */}
      <Canvas shadows camera={{ position: [0, 0.35, 4.3], fov: 38 }} dpr={[1, 1.75]}>
        <color attach="background" args={['#0b0b0e']} />
        <ambientLight intensity={0.45} />
        <spotLight position={[4, 5, 4]} angle={0.35} penumbra={1} intensity={75} color="#fff7e8" castShadow />
        <pointLight position={[-3.5, 1.5, 2]} intensity={14} color="#e7cc78" />

        <Suspense fallback={null}>
          <PalaceEnvironment mood="studio" />
          <MinimalPedestal />
          <ShowcasePiece piece={selectedPiece} metalColor={activeMetal.color} autoRotate={autoRotate} />
          <Sparkles count={22} scale={[3.8, 2.8, 2.8]} size={1.4} speed={0.25} color="#f5e0a0" opacity={0.35} />
          <ContactShadows position={[0, -1.16, 0]} opacity={0.5} scale={4.5} blur={2.4} far={3} />
        </Suspense>

        <OrbitControls
          enablePan={false}
          minDistance={2.6}
          maxDistance={6.2}
          minPolarAngle={Math.PI * 0.22}
          maxPolarAngle={Math.PI * 0.56}
        />
      </Canvas>

      {/* Clean Bottom Selector Bar */}
      <div className="pointer-events-none absolute inset-x-0 bottom-0 z-10 flex flex-wrap items-end justify-between gap-3 bg-gradient-to-t from-[#09090b] via-[#09090b]/80 to-transparent p-4 pt-8">
        <div>
          <div className="font-editorial text-xl font-medium text-[#f5f3ee]">{activePiece.label}</div>
          <div className="mono text-[10px] text-[#98938a]">{activePiece.spec} · Drag to orbit</div>
        </div>
        <div className="pointer-events-auto flex gap-1.5">
          {PIECES.map((p) => (
            <button
              key={p.id}
              type="button"
              onClick={() => setSelectedPiece(p.id)}
              className={`rounded-lg border px-2.5 py-1.5 text-[11px] font-medium transition ${
                p.id === selectedPiece
                  ? 'border-[#d4af37]/60 bg-[#d4af37]/15 text-[#f4e2a8]'
                  : 'border-white/[0.1] bg-black/50 text-[#98938a] hover:text-white'
              }`}
            >
              {p.label.split(' ')[0]}
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}
