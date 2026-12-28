import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { addRoomLighting, buildFurnitureGroup, buildRoomShell, disposeObjectResources, WALL_HEIGHT } from "../../services/glb/roomScene";
import { snapPosition, type Item, type Room } from "./layout";

type Props = {
  items: Item[];
  room: Room;
  selected: string;
  /** Change this number to bring the camera back to its starting view. */
  viewReset: number;
  onSelect: (id: string) => void;
  onMove: (id: string, position: { x: number; z: number }, gesture: string) => void;
};

type Stage = {
  scene: THREE.Scene; camera: THREE.PerspectiveCamera; controls: OrbitControls;
  requestRender: () => void; frameRoom: () => void;
};

const TAPE = "#f2b705";

/** Marks the selected piece with a strip of tape on the floor around it. */
function buildTape(item: Item): THREE.Group {
  const tape = new THREE.Group();
  tape.name = "Selection_Tape";
  const material = new THREE.MeshBasicMaterial({ color: TAPE, toneMapped: false });
  const strip = 0.045, gap = 0.05;
  const w = item.w + 2 * (gap + strip), d = item.d + 2 * (gap + strip);
  const cx = item.x + item.w / 2, cz = item.z + item.d / 2;
  const add = (sw: number, sd: number, x: number, z: number) => {
    const mesh = new THREE.Mesh(new THREE.BoxGeometry(sw, 0.012, sd), material);
    mesh.position.set(x, 0.022, z);
    tape.add(mesh);
  };
  for (const side of [-1, 1]) {
    add(w, strip, cx, cz + side * (d - strip) / 2);
    add(strip, d - 2 * strip, cx + side * (w - strip) / 2, cz);
  }
  return tape;
}

/** Floorboards at real scale: 20 cm wide, running along the room. */
function boardTexture(room: Room): THREE.CanvasTexture {
  const scale = Math.min(128, 1920 / Math.max(room.width, room.depth));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(room.width * scale);
  canvas.height = Math.round(room.depth * scale);
  const context = canvas.getContext("2d");
  if (context) {
    const shades = ["#dcc9a9", "#d6c1a0", "#e0cfb1", "#d9c5a5", "#d3bd9a"];
    for (let row = 0; row * 0.2 < room.depth; row += 1) {
      for (let x = -((row * 0.77) % 1.8), i = 0; x < room.width; x += 1.8, i += 1) {
        context.fillStyle = shades[(row * 3 + i * 2) % shades.length];
        context.fillRect(x * scale, row * 0.2 * scale, 1.8 * scale, 0.2 * scale);
        context.fillStyle = "#a98f6b66";
        context.fillRect(x * scale, row * 0.2 * scale, 1.8 * scale, 1.2);
        context.fillRect(x * scale, row * 0.2 * scale, 1.2, 0.2 * scale);
      }
    }
  }
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.anisotropy = 8;
  return texture;
}

export default function ThreeRoom({ items, room, selected, viewReset, onSelect, onMove }: Props) {
  const host = useRef<HTMLDivElement>(null);
  const stage = useRef<Stage | null>(null);
  const latest = useRef({ items, room, onSelect, onMove });
  latest.current = { items, room, onSelect, onMove };
  const [error, setError] = useState("");

  useEffect(() => {
    const element = host.current;
    if (!element) return;
    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({ antialias: true });
    } catch {
      setError("This browser could not start the 3D view. The floor plan has all the same editing tools.");
      return;
    }
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    renderer.toneMapping = THREE.NeutralToneMapping;
    const canvas = renderer.domElement;
    canvas.setAttribute("role", "img");
    canvas.setAttribute("aria-label", "3D view of the room. Use the floor plan or the furniture list to edit with a keyboard.");
    element.appendChild(canvas);

    const scene = new THREE.Scene();
    scene.background = new THREE.Color("#dbe3df");
    const camera = new THREE.PerspectiveCamera(35, 1, 0.1, 200);
    const controls = new OrbitControls(camera, canvas);
    controls.enableDamping = true;
    controls.maxPolarAngle = Math.PI / 2 - 0.05;
    controls.minDistance = 1.5;
    controls.maxDistance = 70;

    let frame = 0;
    let movedByPerson = false;
    // Draws only when something changed, so an idle planner does not keep the graphics card busy.
    const draw = () => {
      frame = 0;
      const stillMoving = controls.update();
      const { width, depth } = latest.current.room;
      const hide: Record<string, boolean> = {
        Wall_Back: camera.position.z < 0, Wall_Front: camera.position.z > depth,
        Wall_Left: camera.position.x < 0, Wall_Right: camera.position.x > width,
      };
      scene.getObjectByName("RoomStudio_Shell")?.children.forEach((child) => { child.visible = !hide[child.name]; });
      renderer.render(scene, camera);
      if (stillMoving) requestRender();
    };
    const requestRender = () => { if (!frame) frame = requestAnimationFrame(draw); };

    const frameRoom = () => {
      const { width, depth } = latest.current.room;
      const radius = Math.hypot(width, depth, WALL_HEIGHT) / 2;
      const vertical = THREE.MathUtils.degToRad(camera.fov / 2);
      const horizontal = Math.atan(Math.tan(vertical) * camera.aspect);
      const distance = (radius / Math.sin(Math.min(vertical, horizontal))) * 1.02;
      controls.target.set(width / 2, 0.95, depth / 2);
      camera.position.copy(controls.target).addScaledVector(new THREE.Vector3(0.62, 0.85, 1).normalize(), distance);
      movedByPerson = false;
      requestRender();
    };
    const resize = () => {
      if (!element.clientWidth || !element.clientHeight) return;
      renderer.setSize(element.clientWidth, element.clientHeight, false);
      camera.aspect = element.clientWidth / element.clientHeight;
      camera.updateProjectionMatrix();
      if (movedByPerson) requestRender();
      else frameRoom();
    };

    const raycaster = new THREE.Raycaster();
    const floor = new THREE.Plane(new THREE.Vector3(0, 1, 0), 0);
    const aim = (event: PointerEvent) => {
      const rect = canvas.getBoundingClientRect();
      raycaster.setFromCamera(new THREE.Vector2(
        ((event.clientX - rect.left) / rect.width) * 2 - 1,
        -((event.clientY - rect.top) / rect.height) * 2 + 1,
      ), camera);
    };
    const itemUnderPointer = () => {
      const furniture = scene.getObjectByName("RoomStudio_Furniture");
      let object: THREE.Object3D | null = furniture ? raycaster.intersectObject(furniture, true)[0]?.object ?? null : null;
      while (object && !object.userData.roomStudioId) object = object.parent;
      return latest.current.items.find((item) => item.id === object?.userData.roomStudioId);
    };

    let drag: { id: string; pointer: number; plane: THREE.Plane; dx: number; dz: number; gesture: string } | null = null;
    const hit = new THREE.Vector3();
    const down = (event: PointerEvent) => {
      if (event.button !== 0 || drag) return;
      aim(event);
      const item = itemUnderPointer();
      if (!item) return;
      latest.current.onSelect(item.id);
      if (!raycaster.ray.intersectPlane(floor, hit)) return;
      // Runs before OrbitControls, which would otherwise turn the camera during the drag.
      event.stopImmediatePropagation();
      drag = { id: item.id, pointer: event.pointerId, plane: floor, dx: hit.x - item.x, dz: hit.z - item.z, gesture: `drag-${Date.now()}` };
      canvas.setPointerCapture(event.pointerId);
      canvas.style.cursor = "grabbing";
    };
    const move = (event: PointerEvent) => {
      aim(event);
      if (!drag) {
        if (!event.buttons) canvas.style.cursor = itemUnderPointer() ? "grab" : "";
        return;
      }
      if (event.pointerId !== drag.pointer || !raycaster.ray.intersectPlane(drag.plane, hit)) return;
      const { items: current, room: size } = latest.current;
      const item = current.find((candidate) => candidate.id === drag?.id);
      if (item) latest.current.onMove(item.id, snapPosition(item, size, hit.x - drag.dx, hit.z - drag.dz), drag.gesture);
    };
    const up = (event: PointerEvent) => {
      if (drag?.pointer !== event.pointerId) return;
      drag = null;
      canvas.style.cursor = "";
    };
    // Listening on the host in the capture phase puts these ahead of OrbitControls' own listeners.
    element.addEventListener("pointerdown", down, true);
    element.addEventListener("pointermove", move);
    element.addEventListener("pointerup", up);
    element.addEventListener("pointercancel", up);
    controls.addEventListener("change", requestRender);
    controls.addEventListener("start", () => { movedByPerson = true; });

    stage.current = { scene, camera, controls, requestRender, frameRoom };
    const observer = new ResizeObserver(resize);
    observer.observe(element);
    resize();

    return () => {
      cancelAnimationFrame(frame);
      observer.disconnect();
      element.removeEventListener("pointerdown", down, true);
      element.removeEventListener("pointermove", move);
      element.removeEventListener("pointerup", up);
      element.removeEventListener("pointercancel", up);
      controls.dispose();
      disposeObjectResources(scene);
      renderer.dispose();
      canvas.remove();
      stage.current = null;
    };
  }, []);

  useEffect(() => {
    const current = stage.current;
    if (!current) return;
    const { scene } = current;
    const shell = buildRoomShell(room.width, room.depth);
    const floor = shell.getObjectByName("Room_Floor") as THREE.Mesh<THREE.PlaneGeometry, THREE.MeshStandardMaterial>;
    floor.material.color.set("#ffffff");
    floor.material.map = boardTexture(room);
    scene.add(shell);
    const before = new Set(scene.children);
    addRoomLighting(scene, room.width, room.depth);
    const lights = scene.children.filter((child) => !before.has(child));
    current.frameRoom();
    return () => {
      scene.remove(shell, ...lights);
      disposeObjectResources(shell);
      lights.forEach((light) => { if (light instanceof THREE.DirectionalLight) light.dispose(); });
    };
  }, [room.width, room.depth]);

  useEffect(() => {
    const current = stage.current;
    if (!current) return;
    const furniture = buildFurnitureGroup(items);
    const item = items.find((candidate) => candidate.id === selected);
    const tape = item ? buildTape(item) : null;
    current.scene.add(furniture);
    if (tape) current.scene.add(tape);
    current.requestRender();
    return () => {
      current.scene.remove(furniture);
      disposeObjectResources(furniture);
      if (tape) {
        current.scene.remove(tape);
        disposeObjectResources(tape);
      }
    };
  }, [items, selected]);

  useEffect(() => { if (viewReset) stage.current?.frameRoom(); }, [viewReset]);

  return <div className="three-room" ref={host}>
    {error && <p className="stage-error" role="alert">{error}</p>}
  </div>;
}
