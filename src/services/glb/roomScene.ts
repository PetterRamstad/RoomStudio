import * as THREE from "three";
import { kindOf, type Item } from "../../features/planner/layout";

export type { Item } from "../../features/planner/layout";
export type RoomSceneOptions = { items: Item[]; width: number; depth: number };

export const WALL_HEIGHT = 2.6;
const WALL_THICKNESS = 0.1;

/** Builds deterministic room geometry without depending on a renderer or React lifecycle. */
export function buildRoomScene({ items, width, depth }: RoomSceneOptions): THREE.Scene {
  const scene = new THREE.Scene();
  scene.add(buildRoomShell(width, depth));
  scene.add(buildFurnitureGroup(items));
  return scene;
}

/** Floor and four walls. The walls stand outside the floor, so furniture can sit flush against them. */
export function buildRoomShell(width: number, depth: number): THREE.Group {
  const shell = new THREE.Group();
  shell.name = "RoomStudio_Shell";
  const floor = new THREE.Mesh(
    new THREE.PlaneGeometry(width, depth),
    new THREE.MeshStandardMaterial({ color: "#d9c7a8", roughness: 0.85 }),
  );
  floor.name = "Room_Floor";
  floor.rotation.x = -Math.PI / 2;
  floor.position.set(width / 2, 0, depth / 2);
  floor.receiveShadow = true;
  shell.add(floor);

  const material = new THREE.MeshStandardMaterial({ color: "#f4f6f4", roughness: 0.95 });
  const t = WALL_THICKNESS;
  [
    { name: "Wall_Back", x: width / 2, z: -t / 2, w: width + 2 * t, d: t },
    { name: "Wall_Front", x: width / 2, z: depth + t / 2, w: width + 2 * t, d: t },
    { name: "Wall_Left", x: -t / 2, z: depth / 2, w: t, d: depth },
    { name: "Wall_Right", x: width + t / 2, z: depth / 2, w: t, d: depth },
  ].forEach((wall) => {
    const mesh = new THREE.Mesh(new THREE.BoxGeometry(wall.w, WALL_HEIGHT, wall.d), material);
    mesh.name = wall.name;
    mesh.position.set(wall.x, WALL_HEIGHT / 2, wall.z);
    mesh.receiveShadow = true;
    shell.add(mesh);
  });
  return shell;
}

export function buildFurnitureGroup(items: Item[]): THREE.Group {
  const root = new THREE.Group();
  root.name = "RoomStudio_Furniture";
  items.forEach((item) => {
    const facing = item.facing ?? 0;
    const turned = facing % 2 === 1;
    const furniture = buildFurniture(item, turned ? item.d : item.w, turned ? item.w : item.d);
    furniture.name = `Furniture_${safeObjectName(item.name)}`;
    furniture.userData = {
      roomStudioId: item.id,
      roomStudioName: item.name,
      roomStudioWidth: item.w,
      roomStudioDepth: item.d,
      roomStudioX: item.x,
      roomStudioZ: item.z,
      roomStudioColor: item.color,
      roomStudioFacing: facing,
    };
    furniture.position.set(item.x + item.w / 2, 0, item.z + item.d / 2);
    furniture.rotation.y = -facing * (Math.PI / 2);
    root.add(furniture);
  });
  return root;
}

/** One piece, centred on the origin with its front towards +z. w and d are its unrotated footprint. */
function buildFurniture(item: Item, w: number, d: number): THREE.Group {
  const group = new THREE.Group();
  const base = new THREE.Color(item.color);
  const main = new THREE.MeshStandardMaterial({ color: base, roughness: 0.75 });
  const soft = new THREE.MeshStandardMaterial({ color: base.clone().lerp(new THREE.Color("#ffffff"), 0.18), roughness: 0.9 });
  const dark = new THREE.MeshStandardMaterial({ color: "#5b4a3a", roughness: 0.7 });
  const white = new THREE.MeshStandardMaterial({ color: "#f3f1ea", roughness: 0.9 });

  const add = (name: string, geometry: THREE.BufferGeometry, material: THREE.Material, x: number, y: number, z: number) => {
    const mesh = new THREE.Mesh(geometry, material);
    mesh.name = name;
    mesh.position.set(x, y, z);
    mesh.castShadow = mesh.receiveShadow = true;
    group.add(mesh);
  };
  const box = (name: string, bw: number, bh: number, bd: number, x: number, y: number, z: number, material: THREE.Material = main) =>
    add(name, new THREE.BoxGeometry(Math.max(bw, 0.01), bh, Math.max(bd, 0.01)), material, x, y, z);
  const legs = (height: number, size: number) => {
    const inset = size / 2 + 0.03;
    for (const x of [-w / 2 + inset, w / 2 - inset]) for (const z of [-d / 2 + inset, d / 2 - inset]) {
      box("Leg", size, height, size, x, height / 2, z, dark);
    }
  };

  switch (kindOf(item)) {
    case "sofa":
    case "armchair": {
      const arm = Math.min(0.16, w * 0.18);
      const back = Math.min(0.2, d * 0.28);
      const seatWidth = w - 2 * arm;
      box("Body", w, 0.26, d, 0, 0.21, 0);
      box("Backrest", w, 0.48, back, 0, 0.56, -d / 2 + back / 2);
      for (const side of [-1, 1]) box("Armrest", arm, 0.26, d - back, side * (w / 2 - arm / 2), 0.47, back / 2);
      const seats = Math.max(1, Math.round(seatWidth / 0.8));
      for (let i = 0; i < seats; i += 1) {
        const size = seatWidth / seats;
        box("Cushion", size - 0.02, 0.13, d - back - 0.02, -seatWidth / 2 + size * (i + 0.5), 0.4, back / 2, soft);
      }
      break;
    }
    case "chair":
      box("Body", w, 0.05, d, 0, 0.45, 0);
      box("Backrest", w, 0.4, 0.04, 0, 0.68, -d / 2 + 0.02);
      legs(0.43, 0.04);
      break;
    case "table": {
      // Small tables are coffee tables, larger ones are for dining.
      const height = Math.max(w, d) <= 1.2 ? 0.42 : 0.74;
      box("Body", w, 0.05, d, 0, height, 0);
      legs(height - 0.025, 0.06);
      break;
    }
    case "desk":
      box("Body", w, 0.04, d, 0, 0.74, 0);
      box("Drawers", Math.min(0.4, w * 0.35), 0.5, d - 0.06, w / 2 - Math.min(0.4, w * 0.35) / 2 - 0.03, 0.47, 0, soft);
      legs(0.72, 0.05);
      break;
    case "bed": {
      box("Body", w, 0.28, d, 0, 0.18, 0, dark);
      box("Headboard", w, 0.95, 0.06, 0, 0.475, -d / 2 + 0.03, dark);
      box("Mattress", w - 0.06, 0.2, d - 0.1, 0, 0.42, 0.02, white);
      box("Duvet", w - 0.03, 0.08, d * 0.62, 0, 0.53, d * 0.18);
      const pillows = w > 1.2 ? 2 : 1;
      for (let i = 0; i < pillows; i += 1) {
        box("Pillow", (w - 0.2) / pillows - 0.06, 0.1, 0.36, (i - (pillows - 1) / 2) * ((w - 0.1) / pillows), 0.57, -d / 2 + 0.32, white);
      }
      break;
    }
    case "wardrobe": {
      box("Body", w, 2.05, d, 0, 1.025, 0);
      const doors = Math.max(1, Math.round(w / 0.6));
      for (let i = 0; i < doors; i += 1) {
        const size = w / doors;
        box("Door", size - 0.015, 1.96, 0.02, -w / 2 + size * (i + 0.5), 1.04, d / 2 + 0.005, soft);
      }
      break;
    }
    case "shelf":
      box("Body", w, 1.8, 0.02, 0, 0.9, -d / 2 + 0.01);
      for (const side of [-1, 1]) box("Side", 0.03, 1.8, d, side * (w / 2 - 0.015), 0.9, 0);
      for (let i = 0; i <= 5; i += 1) box("Shelf", w, 0.03, d, 0, 0.015 + i * 0.354, 0);
      break;
    case "rug":
      box("Body", w, 0.015, d, 0, 0.0085, 0);
      break;
    case "plant": {
      const r = Math.min(w, d) / 2;
      add("Pot", new THREE.CylinderGeometry(r * 0.72, r * 0.55, 0.32, 20), white, 0, 0.16, 0);
      add("Body", new THREE.IcosahedronGeometry(r * 1.0, 1), main, 0, 0.32 + r * 0.95, 0);
      add("Foliage", new THREE.IcosahedronGeometry(r * 0.72, 1), soft, r * 0.22, 0.32 + r * 2.1, -r * 0.1);
      break;
    }
    case "lamp": {
      const r = Math.min(w, d) / 2;
      add("Foot", new THREE.CylinderGeometry(r * 0.75, r * 0.75, 0.03, 24), dark, 0, 0.015, 0);
      add("Pole", new THREE.CylinderGeometry(0.012, 0.012, 1.35, 10), dark, 0, 0.7, 0);
      add("Body", new THREE.CylinderGeometry(r * 0.7, r, 0.28, 24), main, 0, 1.45, 0);
      break;
    }
    default:
      box("Body", w, 0.72, d, 0, 0.36, 0);
  }
  // Materials this piece did not use are never attached to the scene, so release them here.
  const used = new Set<THREE.Material>();
  group.traverse((object) => { if (object instanceof THREE.Mesh) used.add(object.material as THREE.Material); });
  [main, soft, dark, white].forEach((material) => { if (!used.has(material)) material.dispose(); });
  return group;
}

export function addRoomLighting(scene: THREE.Scene, width: number, depth: number): void {
  scene.add(new THREE.HemisphereLight("#ffffff", "#c9c2b4", 2.1));
  const reach = Math.hypot(width, depth, WALL_HEIGHT);
  const sun = new THREE.DirectionalLight("#fff6e6", 2.2);
  sun.name = "Preview_KeyLight";
  sun.position.set(width / 2 + reach * 0.55, reach * 1.3, depth / 2 + reach * 0.8);
  sun.target.position.set(width / 2, 0, depth / 2);
  sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048);
  sun.shadow.normalBias = 0.02;
  sun.shadow.radius = 5;
  Object.assign(sun.shadow.camera, { left: -reach, right: reach, top: reach, bottom: -reach, near: 0.1, far: reach * 4 });
  scene.add(sun, sun.target);
}

export function disposeObjectResources(root: THREE.Object3D): void {
  const geometries = new Set<THREE.BufferGeometry>();
  const materials = new Set<THREE.Material>();
  root.traverse((object) => {
    const renderable = object as THREE.Object3D & {
      geometry?: THREE.BufferGeometry;
      material?: THREE.Material | THREE.Material[];
    };
    if (renderable.geometry) geometries.add(renderable.geometry);
    const assigned = renderable.material;
    (Array.isArray(assigned) ? assigned : assigned ? [assigned] : []).forEach((material) => materials.add(material));
  });
  geometries.forEach((geometry) => geometry.dispose());
  materials.forEach((material) => {
    if (material instanceof THREE.MeshStandardMaterial) material.map?.dispose();
    material.dispose();
  });
}

export function safeObjectName(value: string): string {
  return value.trim().replace(/[^a-zA-Z0-9_-]+/g, "_").replace(/^_+|_+$/g, "") || "Object";
}
