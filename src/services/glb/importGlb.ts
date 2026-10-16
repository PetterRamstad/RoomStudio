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

export function validateGlbContainer(buffer: ArrayBuffer): void {
  if (buffer.byteLength < 20) throw new Error("The file is too small to be a valid GLB.");
  const view = new DataView(buffer);
  if (view.getUint32(0, true) !== 0x46546c67) throw new Error("The selected file does not have a valid GLB header.");
  if (view.getUint32(4, true) !== 2) throw new Error("Unsupported GLB container version.");
  if (view.getUint32(8, true) !== buffer.byteLength) throw new Error("The GLB declared length does not match the file size.");

  const jsonChunkType = 0x4e4f534a;
  let offset = 12;
  let chunkIndex = 0;
  let jsonDocument: Record<string, unknown> | null = null;
  while (offset < buffer.byteLength) {
    if (buffer.byteLength - offset < 8) throw new Error("The GLB contains a truncated chunk header.");
    const chunkLength = view.getUint32(offset, true);
    const chunkType = view.getUint32(offset + 4, true);
    const chunkStart = offset + 8;
    const chunkEnd = chunkStart + chunkLength;
    if (chunkLength % 4 !== 0 || chunkEnd > buffer.byteLength) {
      throw new Error("The GLB contains an invalid or truncated chunk.");
    }
    if (chunkIndex === 0 && chunkType !== jsonChunkType) {
      throw new Error("The GLB must start with a JSON chunk.");
    }
    if (chunkType === jsonChunkType) {
      if (jsonDocument) throw new Error("The GLB contains more than one JSON chunk.");
      try {
        jsonDocument = JSON.parse(new TextDecoder().decode(new Uint8Array(buffer, chunkStart, chunkLength))) as Record<string, unknown>;
      } catch {
        throw new Error("The GLB JSON chunk is malformed.");
      }
    }
    offset = chunkEnd;
    chunkIndex += 1;
  }
  if (offset !== buffer.byteLength || !jsonDocument) {
    throw new Error("The GLB is missing a complete JSON chunk.");
  }

  const asset = jsonDocument.asset as { version?: unknown } | undefined;
  if (asset?.version !== "2.0") throw new Error("The GLB JSON does not declare glTF version 2.0.");
  for (const collectionName of ["buffers", "images"] as const) {
    const collection = jsonDocument[collectionName];
    if (!Array.isArray(collection)) continue;
    for (const entry of collection) {
      if (!entry || typeof entry !== "object" || !("uri" in entry)) continue;
      const uri = (entry as { uri?: unknown }).uri;
      if (typeof uri !== "string" || !uri.startsWith("data:")) {
        throw new Error("External GLB resources are not supported. Choose a self-contained binary .glb file.");
      }
    }
  }
}

export async function parseGlbFile(file: File): Promise<{ scene: THREE.Group; diagnostics: GlbDiagnostics }> {
  validateGlbFile(file);
  const buffer = await file.arrayBuffer();
  validateGlbContainer(buffer);

  const loader = new GLTFLoader();
  const gltf = await loader.parseAsync(buffer, "");
  const scene = gltf.scene;
  if (!scene || !scene.children.length) throw new Error("The GLB contains no visible scene objects.");
  scene.updateMatrixWorld(true);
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
  const bounds = new THREE.Box3().setFromObject(scene);
  if (bounds.isEmpty()) {
    disposeImportedScene(scene);
    throw new Error("The imported scene has no measurable geometry.");
  }
  const size = bounds.getSize(new THREE.Vector3());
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
