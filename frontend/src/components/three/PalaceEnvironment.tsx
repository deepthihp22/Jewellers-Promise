'use client';

import { Environment, Lightformer } from '@react-three/drei';

/**
 * Clean offline studio lighting environment using procedural Lightformers
 * for realistic metallic and gemstone specular reflections.
 */
export function PalaceEnvironment({ mood = 'studio' }: { mood?: 'palace' | 'studio' }) {
  const warm = mood === 'palace' ? 3.2 : 2.6;

  return (
    <Environment resolution={256}>
      <Lightformer
        form="ring"
        intensity={warm}
        color="#fff3d6"
        scale={6}
        position={[0, 5, 0]}
        rotation={[Math.PI / 2, 0, 0]}
      />
      <Lightformer
        form="rect"
        intensity={3.0}
        color="#ffffff"
        scale={[2.5, 6, 1]}
        position={[-5, 2, 3]}
        target={[0, 0, 0]}
      />
      <Lightformer
        form="rect"
        intensity={2.2}
        color="#f3d89b"
        scale={[3, 5, 1]}
        position={[5, 1.5, -2]}
        target={[0, 0, 0]}
      />
      <Lightformer
        form="circle"
        intensity={1.5}
        color="#ffffff"
        scale={4}
        position={[0, 1.5, 5]}
        target={[0, 0, 0]}
      />
      <Lightformer
        form="rect"
        intensity={1.6}
        color="#cfe0ff"
        scale={[6, 2, 1]}
        position={[0, 3, -5]}
        target={[0, 0, 0]}
      />
    </Environment>
  );
}
