import * as THREE from "three";
import { GLTFExporter } from "three/examples/jsm/exporters/GLTFExporter.js";
import { addRoomLighting, buildRoomScene, disposeObjectResources } from "./roomScene";
import type { Item } from "./roomScene";

export type GlbExportInput = { items: Item[]; width: number; depth: number };

export async function exportRoomToGlb(input: GlbExportInput): Promise<Blob> {
  const scene = buildRoomScene(input);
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
    disposeObjectResources(scene);
  }
}
