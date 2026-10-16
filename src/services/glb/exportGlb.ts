import * as THREE from "three";
import { GLTFExporter } from "three/examples/jsm/exporters/GLTFExporter.js";
import { addRoomLighting, buildRoomScene } from "./roomScene";
import type { Item } from "../../ThreeRoom";

export type GlbExportInput = { items: Item[]; width: number; depth: number };

export async function exportRoomToGlb(input: GlbExportInput): Promise<Blob> {
  const scene = buildRoomScene({ ...input, includeGrid: false });
  addRoomLighting(scene, input.width, input.depth);
  scene.name = "RoomStudio_Scene";
  try {
    const exporter = new GLTFExporter();
    const output = await exporter.parseAsync(scene, {
      binary: true,
      onlyVisible: true,
      trs: false,
    });
    if (!(output instanceof ArrayBuffer)) {
      throw new Error("GLB export did not produce binary data.");
    }
    if (output.byteLength < 20) {
      throw new Error("The exported GLB is unexpectedly small.");
    }
    return new Blob([output], { type: "model/gltf-binary" });
  } finally {
    disposeScene(scene);
  }
}

function disposeScene(scene: THREE.Scene): void {
  const geometries = new Set<THREE.BufferGeometry>();
  const materials = new Set<THREE.Material>();
  scene.traverse((object) => {
    const candidate = object as THREE.Object3D & {
      geometry?: THREE.BufferGeometry;
      material?: THREE.Material | THREE.Material[];
    };
    if (candidate.geometry) geometries.add(candidate.geometry);
    const assigned = candidate.material;
    (Array.isArray(assigned) ? assigned : assigned ? [assigned] : []).forEach((material) => materials.add(material));
  });
  geometries.forEach((geometry) => geometry.dispose());
  materials.forEach((material) => material.dispose());
}
