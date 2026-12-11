'use client';

import { Suspense, useRef } from 'react';
import { Canvas, useFrame } from '@react-three/fiber';
import { ContactShadows, Float, OrbitControls } from '@react-three/drei';
import * as THREE from 'three';
import { PalaceEnvironment } from './PalaceEnvironment';

const KARAT_COLORS: Record<string, string> = {
  '24K': '#edc045',
  '22K': '#ddb140',
  '18K': '#d7b56d',
  '14K': '#c9ad78',
  '9K': '#bfa982',
};

function CategoryMesh({ category, color }: { category: string; color: string }) {
  const lower = category.toLowerCase();
  const ref = useRef<THREE.Group>(null);

  useFrame((_, delta) => {
    if (ref.current) ref.current.rotation.y += delta * 0.42;
  });

  return (
    <Float speed={1.2} rotationIntensity={0.1} floatIntensity={0.22}>
      <group ref={ref}>
        {lower.includes('bangle') || lower.includes('kada') ? (
          <group rotation={[Math.PI * 0.34, 0.2, 0]}>
            <mesh>
              <torusGeometry args={[0.78, 0.16, 36, 96]} />
              <meshPhysicalMaterial color={color} metalness={0.97} roughness={0.12} clearcoat={0.3} />
            </mesh>
          </group>
        ) : lower.includes('necklace') || lower.includes('haram') ? (
          <group rotation={[0.15, 0, 0]}>
            <mesh rotation={[0, 0, Math.PI * 1.12]}>
              <torusGeometry args={[0.78, 0.06, 24, 72, Math.PI * 0.76]} />
              <meshPhysicalMaterial color={color} metalness={0.97} roughness={0.13} />
            </mesh>
            <mesh position={[0, -0.74, 0.05]}>
              <octahedronGeometry args={[0.2, 1]} />
              <meshPhysicalMaterial color={color} metalness={0.97} roughness={0.12} />
            </mesh>
          </group>
        ) : lower.includes('pendant') ? (
          <group>
            <mesh>
              <torusGeometry args={[0.62, 0.065, 28, 84]} />
              <meshPhysicalMaterial color={color} metalness={0.97} roughness={0.12} />
            </mesh>
            <mesh>
              <octahedronGeometry args={[0.28, 0]} />
              <meshPhysicalMaterial
                color="#f7fbff"
                metalness={0.05}
                roughness={0.04}
                transmission={0.62}
                ior={2.2}
                thickness={1}
                clearcoat={1}
              />
            </mesh>
          </group>
        ) : (
          <group rotation={[Math.PI * 0.28, 0, 0]}>
            <mesh>
              <torusGeometry args={[0.72, 0.13, 36, 96]} />
              <meshPhysicalMaterial color={color} metalness={0.97} roughness={0.12} clearcoat={0.35} />
            </mesh>
            <mesh position={[0, 0.82, 0]}>
              <octahedronGeometry args={[0.24, 1]} />
              <meshPhysicalMaterial
                color="#f7fbff"
                metalness={0.05}
                roughness={0.04}
                transmission={0.65}
                ior={2.3}
                thickness={1}
                clearcoat={1}
              />
            </mesh>
          </group>
        )}
      </group>
    </Float>
  );
}

export default function OrnamentShowcase3D({
  category = 'Necklace',
  karat = '22K',
  heightClass = 'h-[200px]',
  caption,
}: {
  category?: string;
  karat?: string;
  heightClass?: string;
  caption?: string;
}) {
  const goldColor = KARAT_COLORS[karat] || KARAT_COLORS['22K'];

  return (
    <div className={`relative w-full overflow-hidden rounded-xl border border-white/[0.09] bg-[#0b0b0e] ${heightClass}`}>
      <Canvas camera={{ position: [0, 0.2, 3.1], fov: 38 }} dpr={[1, 1.5]}>
        <ambientLight intensity={0.45} />
        <spotLight position={[3, 4, 4]} intensity={70} angle={0.4} penumbra={1} color="#fff7e8" />
        <Suspense fallback={null}>
          <PalaceEnvironment mood="studio" />
          <CategoryMesh category={category} color={goldColor} />
          <ContactShadows position={[0, -0.92, 0]} opacity={0.45} scale={3} blur={2.2} />
        </Suspense>
        <OrbitControls enableZoom={false} enablePan={false} />
      </Canvas>
      {caption && (
        <div className="pointer-events-none absolute bottom-2.5 left-3 right-3 flex items-center justify-between text-[10px]">
          <span className="rounded-full border border-white/[0.1] bg-black/60 px-2.5 py-0.5 font-mono text-[#e7cc78]">
            {caption}
          </span>
          <span className="font-mono text-[#8f8a81]">360°</span>
        </div>
      )}
    </div>
  );
}
