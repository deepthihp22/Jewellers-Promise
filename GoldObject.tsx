'use client';
import { Canvas, useFrame } from '@react-three/fiber';
import { Environment, Float, MeshDistortMaterial, ContactShadows } from '@react-three/drei';
import { useRef } from 'react';
import * as THREE from 'three';
function Ring(){const ref=useRef<THREE.Mesh>(null!);useFrame((state,delta)=>{ref.current.rotation.y+=delta*.18;ref.current.rotation.x=Math.sin(state.clock.elapsedTime*.35)*.08});return <Float speed={1.15} rotationIntensity={.22} floatIntensity={.45}><mesh ref={ref} castShadow><torusGeometry args={[1.02,.25,48,120]}/><MeshDistortMaterial color="#c89a50" metalness={.88} roughness={.19} distort={.08} speed={1.4}/></mesh><mesh position={[0,1.03,0]} castShadow><octahedronGeometry args={[.38,2]}/><meshPhysicalMaterial color="#f2dfb5" metalness={.18} roughness={.08} transmission={.35} thickness={1.2} clearcoat={1}/></mesh></Float>}
export default function GoldObject(){return <div className="w-full h-full"><Canvas camera={{position:[0,0,4.4],fov:42}} dpr={[1,1.5]}><ambientLight intensity={1.1}/><spotLight position={[4,5,5]} intensity={65} angle={.35} penumbra={1}/><pointLight position={[-4,-2,-3]} intensity={18} color="#b8a7d7"/><Ring/><Environment preset="studio"/><ContactShadows position={[0,-1.7,0]} opacity={.3} blur={2.5} scale={5}/></Canvas></div>}
