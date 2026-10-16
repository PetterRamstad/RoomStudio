import * as THREE from "three";
export type Item = { id: string; name: string; x: number; z: number; w: number; d: number; color: string };

export type RoomSceneOptions = {
  items: Item[];
  width: number;
  depth: number;
  includeGrid?: boolean;
};

/** Builds deterministic room geometry without depending on a renderer or React lifecycle. */
export function buildRoomScene({ items, width, depth, includeGrid = false }: RoomSceneOptions): THREE.Scene {
  const scene = new THREE.Scene();
  scene.background = new THREE.Color("#e9e7e0");

  const floor = new THREE.Mesh(
    new THREE.PlaneGeometry(width, depth),
    new THREE.MeshStandardMaterial({ color: "#d4c8b5", roughness: 0.9 }),
  );
  floor.name = "Room_Floor";
  floor.rotation.x = -Math.PI / 2;
  floor.position.set(width / 2, 0, depth / 2);
  floor.receiveShadow = true;
  scene.add(floor);

  if (includeGrid) {
    const grid = new THREE.GridHelper(
      Math.max(width, depth),
      Math.max(2, Math.round(Math.max(width, depth) * 2)),
      "#aaa296",
      "#c2b9aa",
    );
    grid.name = "Editor_Grid";
    grid.position.set(width / 2, 0.012, depth / 2);
    scene.add(grid);
  }

  const wallHeight = 2.6;
  const wallThickness = 0.12;
  const wallMaterial = new THREE.MeshStandardMaterial({
    color: "#f8f5ee",
    roughness: 0.95,
    side: THREE.DoubleSide,
  });
  [
    { name: "Wall_Back", x: width / 2, z: 0, w: width, d: wallThickness },
    { name: "Wall_Front", x: width / 2, z: depth, w: width, d: wallThickness },
    { name: "Wall_Left", x: 0, z: depth / 2, w: wallThickness, d: depth },
    { name: "Wall_Right", x: width, z: depth / 2, w: wallThickness, d: depth },
  ].forEach((wall) => {
    const mesh = new THREE.Mesh(
      new THREE.BoxGeometry(wall.w, wallHeight, wall.d),
      wallMaterial,
    );
    mesh.name = wall.name;
    mesh.position.set(wall.x, wallHeight / 2, wall.z);
    mesh.castShadow = true;
    mesh.receiveShadow = true;
    scene.add(mesh);
  });

  scene.add(buildFurnitureGroup(items));

  return scene;
}


export function buildFurnitureGroup(items: Item[]): THREE.Group {
  const furnitureRoot = new THREE.Group();
  furnitureRoot.name = "RoomStudio_Furniture";
  items.forEach((item) => {
    const furniture = new THREE.Group();
    furniture.name = `Furniture_${safeObjectName(item.name)}`;
    furniture.userData = {
      roomStudioId: item.id,
      roomStudioName: item.name,
      roomStudioWidth: item.w,
      roomStudioDepth: item.d,
      roomStudioX: item.x,
      roomStudioZ: item.z,
      roomStudioColor: item.color,
    };
    furnitureRoot.add(furniture);

    const material = new THREE.MeshStandardMaterial({ color: item.color, roughness: 0.68 });
    const body = new THREE.Mesh(new THREE.BoxGeometry(item.w, 0.72, item.d), material);
    body.name = "Body";
    body.position.set(item.w / 2, 0.38, item.d / 2);
    body.castShadow = true;
    body.receiveShadow = true;
    furniture.add(body);

    if (/sofa|bed/i.test(item.name)) {
      const back = new THREE.Mesh(
        new THREE.BoxGeometry(item.w, 0.42, 0.14),
        material,
      );
      back.name = "Backrest";
      back.position.set(item.w / 2, 0.86, item.d - 0.07);
      back.castShadow = true;
      furniture.add(back);
    }

    if (/table|desk/i.test(item.name)) {
      for (const dx of [0.12, item.w - 0.12]) {
        for (const dz of [0.12, item.d - 0.12]) {
          const leg = new THREE.Mesh(
            new THREE.BoxGeometry(0.08, 0.38, 0.08),
            new THREE.MeshStandardMaterial({ color: "#6f6253" }),
          );
          leg.name = "Leg";
          leg.position.set(dx, 0.19, dz);
          leg.castShadow = true;
          furniture.add(leg);
        }
      }
    }
    furniture.position.set(item.x, 0, item.z);
  });
  return furnitureRoot;
}

export function addRoomLighting(scene: THREE.Scene, width: number, depth: number): void {
  scene.add(new THREE.HemisphereLight("#ffffff", "#8e887d", 2));
  const sun = new THREE.DirectionalLight("#fff4df", 2.4);
  sun.name = "Preview_KeyLight";
  sun.position.set(width, 10, depth / 2);
  sun.castShadow = true;
  scene.add(sun);
}

export function safeObjectName(value: string): string {
  return value.trim().replace(/[^a-zA-Z0-9_-]+/g, "_").replace(/^_+|_+$/g, "") || "Object";
}
