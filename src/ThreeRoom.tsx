import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import type { Item } from "./ThreeRoom";
import { addRoomLighting, buildFurnitureGroup, buildRoomScene } from "./services/glb/roomScene";

export type { Item } from "./ThreeRoom";
type Props = { items: Item[]; width: number; depth: number };

function disposeObjectResources(root: THREE.Object3D) {
  const geometries = new Set<THREE.BufferGeometry>();
  const materials = new Set<THREE.Material>();
  root.traverse((object) => {
    const renderable = object as THREE.Object3D & {
      geometry?: THREE.BufferGeometry;
      material?: THREE.Material | THREE.Material[];
    };
    if (renderable.geometry instanceof THREE.BufferGeometry) geometries.add(renderable.geometry);
    const assigned = renderable.material;
    (Array.isArray(assigned) ? assigned : assigned ? [assigned] : []).forEach((material) => {
      if (material instanceof THREE.Material) materials.add(material);
    });
  });
  geometries.forEach((geometry) => geometry.dispose());
  materials.forEach((material) => material.dispose());
}

export default function ThreeRoom({ items, width, depth }: Props) {
  const host = useRef<HTMLDivElement>(null);
  const state = useRef<{ renderer: THREE.WebGLRenderer; scene: THREE.Scene; camera: THREE.PerspectiveCamera; controls: OrbitControls } | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    const element = host.current;
    if (!element) return;
    let renderer: THREE.WebGLRenderer | null = null;
    let controls: OrbitControls | null = null;
    let observer: ResizeObserver | null = null;
    let frame = 0;
    let scene: THREE.Scene | null = null;
    try {
      scene = buildRoomScene({ items: [], width, depth, includeGrid: true });
      scene.fog = new THREE.Fog("#e9e7e0", 15, 35);
      const camera = new THREE.PerspectiveCamera(45, 1, 0.1, 100);
      camera.position.set(width * 0.95, Math.max(width, depth) * 1.4, depth * 1.15);
      renderer = new THREE.WebGLRenderer({ antialias: true });
      renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
      renderer.shadowMap.enabled = true;
      renderer.shadowMap.type = THREE.PCFSoftShadowMap;
      renderer.outputColorSpace = THREE.SRGBColorSpace;
      renderer.toneMapping = THREE.ACESFilmicToneMapping;
      element.appendChild(renderer.domElement);
      controls = new OrbitControls(camera, renderer.domElement);
      controls.target.set(width / 2, 0.7, depth / 2);
      controls.enableDamping = true;
      addRoomLighting(scene, width, depth);
      state.current = { renderer, scene, camera, controls };
      const resize = () => {
        if (!element || !renderer) return;
        const w = Math.max(element.clientWidth, 1);
        const h = Math.max(element.clientHeight, 1);
        renderer.setSize(w, h, false);
        camera.aspect = w / h;
        camera.updateProjectionMatrix();
      };
      observer = new ResizeObserver(resize);
      observer.observe(element);
      resize();
      const animate = () => {
        frame = requestAnimationFrame(animate);
        controls?.update();
        if (scene && renderer) renderer.render(scene, camera);
      };
      animate();
      setError("");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "3D rendering could not start. Check WebGL support.");
    }

    return () => {
      cancelAnimationFrame(frame);
      observer?.disconnect();
      controls?.dispose();
      renderer?.dispose();
      if (renderer?.domElement.parentElement === element) element.removeChild(renderer.domElement);
      state.current = null;
      if (scene) disposeObjectResources(scene);
    };
  }, [width, depth]);

  useEffect(() => {
    const current = state.current;
    if (!current) return;
    const previous = current.scene.getObjectByName("RoomStudio_Furniture");
    if (previous) {
      current.scene.remove(previous);
      disposeObjectResources(previous);
    }
    current.scene.add(buildFurnitureGroup(items));
  }, [items, width, depth]);

  return <div className="three-room" ref={host}>
    <div className="three-hint">Drag to orbit · Scroll to zoom</div>
    {error && <div className="three-hint" role="alert">{error}</div>}
  </div>;
}
