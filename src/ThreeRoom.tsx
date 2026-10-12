import { useEffect, useRef } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";

export type Item = { id: string; name: string; x: number; z: number; w: number; d: number; color: string };
type Props = { items: Item[]; width: number; depth: number };

function disposeObjectResources(root: THREE.Object3D) {
  const geometries = new Set<THREE.BufferGeometry>();
  const materials = new Set<THREE.Material>();
  root.traverse((object) => {
    // Include meshes and other renderables such as GridHelper/LineSegments.
    const renderable = object as THREE.Object3D & {
      geometry?: THREE.BufferGeometry;
      material?: THREE.Material | THREE.Material[];
    };
    if (renderable.geometry instanceof THREE.BufferGeometry) {
      geometries.add(renderable.geometry);
    }
    const assigned = renderable.material;
    const list = Array.isArray(assigned) ? assigned : assigned ? [assigned] : [];
    list.forEach((material) => {
      if (material instanceof THREE.Material) materials.add(material);
    });
  });
  geometries.forEach((geometry) => geometry.dispose());
  materials.forEach((material) => material.dispose());
}

export default function ThreeRoom({ items, width, depth }: Props) {
  const host = useRef<HTMLDivElement>(null);
  const state = useRef<{ renderer: THREE.WebGLRenderer; scene: THREE.Scene; camera: THREE.PerspectiveCamera; controls: OrbitControls; group: THREE.Group } | null>(null);

  useEffect(() => {
    const element = host.current;
    if (!element) return;
    let renderer: THREE.WebGLRenderer;
    try {
      const scene = new THREE.Scene();
      scene.background = new THREE.Color("#e9e7e0");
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
      const controls = new OrbitControls(camera, renderer.domElement);
      controls.target.set(width / 2, 0.7, depth / 2);
      controls.enableDamping = true;
      scene.add(new THREE.HemisphereLight("#ffffff", "#8e887d", 2));
      const sun = new THREE.DirectionalLight("#fff4df", 2.4);
      sun.position.set(width, 10, depth / 2);
      sun.castShadow = true;
      scene.add(sun);
      const floor = new THREE.Mesh(new THREE.PlaneGeometry(width, depth), new THREE.MeshStandardMaterial({ color: "#d4c8b5", roughness: 0.9 }));
      floor.rotation.x = -Math.PI / 2;
      floor.position.set(width / 2, 0, depth / 2);
      floor.receiveShadow = true;
      scene.add(floor);
      const grid = new THREE.GridHelper(Math.max(width, depth), Math.max(2, Math.round(Math.max(width, depth) * 2)), "#aaa296", "#c2b9aa");
      grid.position.set(width / 2, 0.012, depth / 2);
      scene.add(grid);
      const wallMat = new THREE.MeshStandardMaterial({ color: "#f8f5ee", roughness: 0.95, side: THREE.DoubleSide });
      const wallHeight = 2.6, t = 0.12;
      [
        { x: width / 2, z: 0, w: width, h: wallHeight, d: t },
        { x: width / 2, z: depth, w: width, h: wallHeight, d: t },
        { x: 0, z: depth / 2, w: t, h: wallHeight, d: depth },
        { x: width, z: depth / 2, w: t, h: wallHeight, d: depth }
      ].forEach(a => {
        const mesh = new THREE.Mesh(new THREE.BoxGeometry(a.w, a.h, a.d), wallMat);
        mesh.position.set(a.x, a.h / 2, a.z);
        mesh.castShadow = true; mesh.receiveShadow = true; scene.add(mesh);
      });
      const group = new THREE.Group();
      scene.add(group);
      state.current = { renderer, scene, camera, controls, group };
      const resize = () => {
        if (!host.current || !state.current) return;
        const w = host.current.clientWidth, h = host.current.clientHeight;
        renderer.setSize(Math.max(w, 1), Math.max(h, 1), false);
        camera.aspect = Math.max(w, 1) / Math.max(h, 1);
        camera.updateProjectionMatrix();
      };
      resize();
      const observer = new ResizeObserver(resize);
      observer.observe(element);
      let frame = 0;
      const animate = () => { frame = requestAnimationFrame(animate); controls.update(); renderer.render(scene, camera); };
      animate();
      return () => {
        cancelAnimationFrame(frame); observer.disconnect(); controls.dispose(); renderer.dispose();
        if (renderer.domElement.parentElement === element) element.removeChild(renderer.domElement);
        state.current = null;
        disposeObjectResources(scene);
      };
    } catch (error) {
      console.error("Could not initialize the 3D renderer. Check WebGL support.", error);
      element.innerHTML = '<div class="three-hint">3D rendering could not start. Enable hardware acceleration or use the floor plan view.</div>';
      return;
    }
  }, [width, depth]);

  useEffect(() => {
    const current = state.current;
    if (!current) return;
    // Group.clear() only detaches meshes; dispose GPU resources first to avoid leaks on edits.
    disposeObjectResources(current.group);
    current.group.clear();
    items.forEach(item => {
      const material = new THREE.MeshStandardMaterial({ color: item.color, roughness: 0.68 });
      const body = new THREE.Mesh(new THREE.BoxGeometry(item.w, 0.72, item.d), material);
      body.position.set(item.x + item.w / 2, 0.38, item.z + item.d / 2);
      body.castShadow = true; body.receiveShadow = true; current.group.add(body);
      if (/sofa|bed/i.test(item.name)) {
        const back = new THREE.Mesh(new THREE.BoxGeometry(item.w, 0.42, 0.14), material);
        back.position.set(item.x + item.w / 2, 0.86, item.z + item.d - 0.07);
        back.castShadow = true; current.group.add(back);
      }
      if (/table|desk/i.test(item.name)) {
        for (const dx of [0.12, item.w - 0.12]) for (const dz of [0.12, item.d - 0.12]) {
          const leg = new THREE.Mesh(new THREE.BoxGeometry(0.08, 0.38, 0.08), new THREE.MeshStandardMaterial({ color: "#6f6253" }));
          leg.position.set(item.x + dx, 0.19, item.z + dz); leg.castShadow = true; current.group.add(leg);
        }
      }
    });
  }, [items, width, depth]);

  return <div className="three-room" ref={host}><div className="three-hint">Drag to orbit · Scroll to zoom</div></div>;
}
