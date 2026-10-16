import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { disposeImportedScene } from "../../services/glb/importGlb";

type Props = { scene: THREE.Group | null };

export default function GlbSceneViewer({ scene }: Props) {
  const hostRef = useRef<HTMLDivElement>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    const host = hostRef.current;
    if (!host || !scene) return;
    let renderer: THREE.WebGLRenderer | null = null;
    let controls: OrbitControls | null = null;
    let observer: ResizeObserver | null = null;
    let frame = 0;
    let ownedScene: THREE.Scene | null = null;
    try {
      ownedScene = new THREE.Scene();
      ownedScene.background = new THREE.Color("#e9e7e0");
      const camera = new THREE.PerspectiveCamera(45, 1, 0.01, 10000);
      renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false });
      renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
      renderer.outputColorSpace = THREE.SRGBColorSpace;
      renderer.toneMapping = THREE.ACESFilmicToneMapping;
      renderer.toneMappingExposure = 1;
      host.appendChild(renderer.domElement);
      controls = new OrbitControls(camera, renderer.domElement);
      controls.enableDamping = true;
      controls.dampingFactor = 0.07;
      controls.screenSpacePanning = true;
      ownedScene.add(new THREE.HemisphereLight("#ffffff", "#827c72", 2.2));
      const key = new THREE.DirectionalLight("#fff4df", 2.4);
      key.position.set(5, 8, 6);
      ownedScene.add(key);
      ownedScene.add(scene);
      scene.updateMatrixWorld(true);
      const bounds = new THREE.Box3().setFromObject(scene);
      const size = bounds.getSize(new THREE.Vector3());
      const center = bounds.getCenter(new THREE.Vector3());
      const maxDim = Math.max(size.x, size.y, size.z, 0.5);
      controls.target.copy(center);
      camera.near = Math.max(maxDim / 10000, 0.001);
      camera.far = Math.max(maxDim * 100, 100);
      camera.position.set(center.x + maxDim * 1.6, center.y + maxDim * 1.15, center.z + maxDim * 1.8);
      camera.updateProjectionMatrix();
      controls.minDistance = maxDim * 0.05;
      controls.maxDistance = maxDim * 30;
      controls.update();
      const resize = () => {
        if (!host || !renderer) return;
        const width = Math.max(host.clientWidth, 1);
        const height = Math.max(host.clientHeight, 1);
        renderer.setSize(width, height, false);
        camera.aspect = width / height;
        camera.updateProjectionMatrix();
      };
      observer = new ResizeObserver(resize);
      observer.observe(host);
      resize();
      const animate = () => {
        frame = requestAnimationFrame(animate);
        controls?.update();
        if (ownedScene && renderer) renderer.render(ownedScene, camera);
      };
      animate();
      setError("");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not initialize the GLB viewer. Check WebGL support.");
    }
    return () => {
      cancelAnimationFrame(frame);
      observer?.disconnect();
      controls?.dispose();
      if (ownedScene) ownedScene.remove(scene);
      renderer?.dispose();
      if (renderer?.domElement.parentElement === host) host.removeChild(renderer.domElement);
      // The parsed scene belongs to the panel, which disposes it when replaced.
    };
  }, [scene]);

  return <div className="glb-viewer-shell">
    <div className="glb-viewer-canvas" ref={hostRef} aria-label="Imported GLB scene viewer" />
    <div className="glb-viewer-hint">Drag to orbit · Scroll to zoom</div>
    {error && <div className="glb-viewer-error" role="alert">{error}</div>}
    {!scene && <div className="glb-viewer-empty"><strong>Imported scene preview</strong><span>Export a room or choose a GLB file to inspect it here.</span></div>}
  </div>;
}
