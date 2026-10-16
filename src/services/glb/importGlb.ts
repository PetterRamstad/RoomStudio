import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";

export const MAX_GLB_FILE_BYTES = 25 * 1024 * 1024;

export type GlbDiagnostics = {
  meshCount: number;
  objectCount: number;
  materialCount: number;
  names: string[];
  bounds: { width: number; height: number; depth: number };
};

export function validateGlbFile(file: File): void {
  if (!file.name.toLowerCase().endsWith(".glb")) {
    throw new Error("Choose a binary .glb file. .gltf and other formats are not supported in this experiment.");
  }
  if (file.size === 0) throw new Error("The selected file is empty.");
  if (file.size > MAX_GLB_FILE_BYTES) {
    throw new Error(`The file exceeds the ${Math.round(MAX_GLB_FILE_BYTES / 1024 / 1024)} MB experimental limit.`);
  }
}

export async function parseGlbFile(file: File): Promise<{ scene: THREE.Group; diagnostics: GlbDiagnostics }> {
  validateGlbFile(file);
  const buffer = await file.arrayBuffer();
  if (buffer.byteLength < 12) throw new Error("The file is too small to be a valid GLB.");
  const view = new DataView(buffer);
  if (view.getUint32(0, true) !== 0x46546c67) throw new Error("The selected file does not have a valid GLB header.");
  if (view.getUint32(4, true) !== 2) throw new Error("Unsupported GLB container version.");
  if (view.getUint32(8, true) !== buffer.byteLength) throw new Error("The GLB declared length does not match the file size.");

  const loader = new GLTFLoader();
  const gltf = await loader.parseAsync(buffer, "");
  const scene = gltf.scene;
  if (!scene || !scene.children.length) throw new Error("The GLB contains no visible scene objects.");
  scene.updateMatrixWorld(true);
  const bounds = new THREE.Box3().setFromObject(scene);
  if (bounds.isEmpty()) throw new Error("The imported scene has no measurable geometry.");
  const size = bounds.getSize(new THREE.Vector3());
  let meshCount = 0;
  let objectCount = 0;
  const materials = new Set<THREE.Material>();
  const names: string[] = [];
  scene.traverse((object) => {
    objectCount += 1;
    if (object.name && names.length < 30) names.push(object.name);
    if ((object as THREE.Mesh).isMesh) {
      meshCount += 1;
      const assigned = (object as THREE.Mesh).material;
      (Array.isArray(assigned) ? assigned : assigned ? [assigned] : []).forEach((material) => materials.add(material));
    }
  });
  if (meshCount === 0) {
    disposeImportedScene(scene);
    throw new Error("The GLB contains no meshes to preview.");
  }
  return {
    scene,
    diagnostics: {
      meshCount,
      objectCount,
      materialCount: materials.size,
      names,
      bounds: { width: size.x, height: size.y, depth: size.z },
    },
  };
}

export function disposeImportedScene(root: THREE.Object3D): void {
  const geometries = new Set<THREE.BufferGeometry>();
  const materials = new Set<THREE.Material>();
  const textures = new Set<THREE.Texture>();
  root.traverse((object) => {
    const mesh = object as THREE.Mesh;
    if (mesh.geometry) geometries.add(mesh.geometry);
    const assigned = mesh.material;
    (Array.isArray(assigned) ? assigned : assigned ? [assigned] : []).forEach((material) => {
      materials.add(material);
      Object.values(material).forEach((value) => {
        if (value instanceof THREE.Texture) textures.add(value);
      });
    });
  });
  textures.forEach((texture) => texture.dispose());
  geometries.forEach((geometry) => geometry.dispose());
  materials.forEach((material) => material.dispose());
}
