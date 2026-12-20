import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import type { Sponsor } from '@/lib/match';
import { HAIRS as HAIR_COLOURS, SKINS, lookKey, type Look } from '@/lib/looks';
import { moltenAt } from '@/lib/molten';
import { FLOOR, addHall, at, painted, underRoof } from '@/scene3d/hall';
import { turnedTo } from '@/scene3d/turn';
import { vrPanel, type VrAction, type VrPanelState } from '@/scene3d/vrPanel';

export type { VrAction, VrPanelState };

/** A point of the scene in court metres: x along the court (net at 0), y across it (towards the
 * camera positive), h above the floor. */
export interface Point3 {
  x: number;
  y: number;
  h: number;
}

/** How a figure stands: how low (0 to 1), how far it leans forward, its legs' swing, in radians, and its arms, right first:
 * up from hanging down, towards the other arm, their length against their rest and the elbow's bend. */
export interface FigurePose {
  crouch: number;
  lean: number;
  stride: number;
  arms: { pitch: number; roll: number; stretch: number; bend?: number }[];
}

/** A figure's mood, as a cartoon draws it: angry, its face red under a frown, a vein throbbing over its head; sorry, a drop
 * of sweat running down beside it. */
export type Mood = 'angry' | 'sorry';

/** What the scene shows at a moment. Colours are CSS colours. */
export interface SceneState {
  /** `tip` names the player under the pointer, shown above them; `taped`: adhesive tape on their feet; `look` their hair and
   * skin; `faces` where they turn, else to the ball; `mood` a cartoon's, drawn on them (`Mood`). */
  players: {
    key: number;
    x: number;
    y: number;
    jump: number;
    team: 1 | 2;
    label: string;
    tip?: string;
    pose?: FigurePose;
    taped?: boolean;
    look?: Look;
    faces?: { x: number; y: number };
    mood?: Mood;
  }[];
  ball: Point3 | null;
  trail: Point3[];
  rings: { x: number; y: number; f: number }[];
  landings: { x: number; y: number; f: number }[];
  /** The hall's scoreboard: the teams, team 1 first, their points and the set; null before the first rally. */
  board: { teams: [string, string]; score: [number, number]; set: string } | null;
  /** The TV director's camera, null for the view turned with the pointer. */
  camera?: { eye: Point3; target: Point3; fov: number } | null;
  /** The player the camera looks out of, not drawn. */
  hidden?: number | null;
  /** Spots on the floor, each a disc of its `color` in a ring. */
  marks?: { x: number; y: number; color: string }[];
  /** The numbers over the figures under the director's camera too (the game's rules). */
  badges?: boolean;
  /** The first referee's gesture; none, as last given. */
  referee?: FigurePose;
  colors: { team: [string, string]; teamText: [string, string]; floor: string; foreground: string; primary: string };
}

export interface Scene {
  update: (state: SceneState) => void;
  /** The key of the player at a point of the page, if any. */
  pick: (clientX: number, clientY: number) => number | null;
  /** The floor's point at a point of the page, in court metres; null above the horizon. */
  floorAt: (clientX: number, clientY: number) => { x: number; y: number } | null;
  /** Opens the view in the headset; resolves once it shows there. */
  enterVr: () => Promise<void>;
  /** Back from the headset to the page. */
  leaveVr: () => void;
  /** What the video's panel on the left hand shows. */
  panel: (state: VrPanelState) => void;
  dispose: () => void;
}

/** What the page hears from the headset: its session starting (null when it ends), the trigger pressed away from the
 * panel, a press on the panel. */
export interface SceneEvents {
  onSession?: (session: XRSession | null) => void;
  onSelect?: () => void;
  onControl?: (action: VrAction) => void;
}

// The camera's direction, from the stand behind the camera's sideline, a little to the left so the
// net shows in perspective, and the point it looks at; the pointer turns it around that point.
const EYE = new THREE.Vector3(-3.5, 7.5, 15.5);
const TARGET = new THREE.Vector3(0.5, 0.6, 0);
// A figure's ankles, knees, hips, shoulders, neck and eyes, and how far a full crouch lowers its pelvis.
const ANKLE = 0.08;
const KNEE = 0.3;
const HIP = 0.5;
const SHOULDER = 1.08;
const NECK = 1.18;
const EYES = 1.39;
const CROUCH_M = 0.25;
// Its arm's two bones, the elbow's bend when a pose gives none; the back leg's knee folding as it swings, running; how far
// its head tilts up and down.
const UPPER_ARM = 0.24;
const FOREARM = 0.2;
const REST_BEND = 0.2;
const RUN_KICK = 0.9;
const HEAD_UP = 0.6;
const HEAD_DOWN = 0.35;
const FOV = 40;
const NEAR = 0.5;
const FAR = 90;
// A camera at a player's eyes sees the ball closer.
const DIRECTED_NEAR = 0.15;
// In the TV view the ball is its real size.
const TV_BALL = 0.55;
// What the first view holds whatever the view's shape: the court with half a metre behind its end lines,
// the net posts, inside FIT of the view's half width and height.
const FRAMED = [-9.5, 9.5].flatMap((x) => [-5, 5].map((y) => new THREE.Vector3(x, 0, y))).concat([-5, 5].map((y) => new THREE.Vector3(0, 2.6, y)));
const FIT = 0.96;
const NET_TOP = 2.35;
// The trail spans the ball's last TRAIL_S (the page's trail3dAt); it shows from SLOW m/s and is
// full from FAST: a set flies at 5-8 m/s, a serve or an attack at 12-25.
const TRAIL_S = 0.35;
const SLOW = 4;
const FAST = 14;
// Twice the real ball's radius, to follow it at a glance as on the top view. It turns at SPIN of a rolling ball's speed,
// not across a jump of SPIN_MAX_M or more.
const BALL_R = 0.21;
const SPIN = 0.6;
const SPIN_MAX_M = 2;
// The lights: the hemisphere's, the room's around the figures; the figures' cloth and skin, matte to a little sheen.
const HEMISPHERE = 2.2;
const ROOM = 0.5;
const CLOTH = 0.8;
const SKIN_SHEEN = 0.6;
// In VR the viewer starts 3.5 m behind the near sideline, in line with the net, facing it, their eyes at the figures'
// whatever their height. They move as in Half-Life: Alyx: the left stick pushed forward throws an arc of dots from the left
// hand at ARC_SPEED m/s, released it blinks them where the arc lands on the floor, WALL_GAP from the walls (the view fades out
// and in over FADE_S each way); the right stick pushed aside turns them by SNAP. A stick past PUSH is pushed, under REST
// released.
const VR_START = at(0, 8, 0);
const ARC_SPEED = 9;
const ARC_POINTS = 80;
const ARC_STEP_S = 0.02;
const WALL_GAP = 0.4;
const FADE_S = 0.1;
const VEIL_M = 1;
const SNAP = Math.PI / 4;
const PUSH = 0.6;
const REST = 0.3;
// The video's panel above the left hand, tilted towards the eyes; the right hand's ray reaches it from up to RAY_M.
const PANEL_AT = new THREE.Vector3(0, 0.07, 0.02);
const PANEL_TILT = -0.7;
const RAY_M = 3;
// How long a headset has to send its first frame.
const FIRST_FRAME_MS = 5000;

/** A number painted on a sprite, facing the camera. */
function badge(text: string, background: string, color: string): THREE.Sprite {
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = 128;
  const g = canvas.getContext('2d')!;
  g.fillStyle = background;
  g.beginPath();
  g.arc(64, 64, 60, 0, Math.PI * 2);
  g.fill();
  g.fillStyle = color;
  g.font = 'bold 64px system-ui, sans-serif';
  g.textAlign = 'center';
  g.textBaseline = 'middle';
  g.fillText(text, 64, 68, 104);
  const sprite = new THREE.Sprite(new THREE.SpriteMaterial({ map: new THREE.CanvasTexture(canvas), depthTest: false }));
  sprite.scale.set(0.55, 0.55, 1);
  sprite.renderOrder = 2;
  return sprite;
}

// A mood's marks: the frown's slant, the flush's red, the sign's size over the head, its throb and the drop's fall.
const FROWN = 0.5;
const FLUSH = 0xe53935;
const SIGN_M = 0.5;
const THROB_HZ = 3;
const DROP_HZ = 0.8;

// The hovered player's name: its height on screen in pixels.
const TIP_PX = 26;

// Without a look, the figures' skin: made up; their hair black, as when the picture does not show it (likeness.guess).
const SKIN = SKINS[1];

/** Paints the hall's scoreboard on `canvas`: each team's name over its points, the set between them;
 * dashes without a score. */
function paintScoreboard(canvas: HTMLCanvasElement, board: SceneState['board']) {
  const g = canvas.getContext('2d')!;
  g.fillStyle = '#1d2a4a';
  g.fillRect(0, 0, 600, 280);
  g.textAlign = 'center';
  g.textBaseline = 'middle';
  g.fillStyle = '#ffffff';
  g.font = 'bold 40px system-ui, sans-serif';
  (board?.teams ?? ['', '']).forEach((name, k) => g.fillText(name.toUpperCase(), 120 + 360 * k, 52, 220));
  g.fillStyle = '#ff3b30';
  g.font = 'bold 120px ui-monospace, monospace';
  (board?.score ?? ['--', '--']).forEach((points, k) => g.fillText(String(points), 120 + 360 * k, 176));
  g.fillStyle = '#ffc531';
  g.font = 'bold 44px ui-monospace, monospace';
  g.fillText((board?.set ?? '').toUpperCase(), 300, 140, 120);
}

/** A net's mesh: 10 cm squares of dark cord, see-through between. */
const netMesh = () => {
  const texture = painted(32, 32, (g) => {
    g.strokeStyle = 'rgba(20, 20, 20, 0.85)';
    g.lineWidth = 3;
    g.strokeRect(0, 0, 32, 32);
  });
  texture.wrapS = texture.wrapT = THREE.RepeatWrapping;
  texture.repeat.set(95, 9);
  return texture;
};

/** An antenna's red and white stripes, 10 cm each. */
const stripes = () => {
  const texture = painted(4, 32, (g) => {
    g.fillStyle = '#ffffff';
    g.fillRect(0, 0, 4, 32);
    g.fillStyle = '#d32f2f';
    g.fillRect(0, 0, 4, 16);
  });
  texture.wrapS = texture.wrapT = THREE.RepeatWrapping;
  texture.repeat.set(1, 9);
  return texture;
};

/** The ball's skin, a Molten match ball's (`moltenAt`): the panels twisting around the sphere's poles. */
function ballSkin(): THREE.CanvasTexture {
  const [w, h] = [512, 256];
  return painted(w, h, (g) => {
    const image = g.createImageData(w, h);
    for (let j = 0; j < h; j++) {
      for (let i = 0; i < w; i++) {
        // The point of the sphere this pixel wraps (three.js's sphere uv).
        const [phi, theta] = [((i + 0.5) / w) * 2 * Math.PI, ((j + 0.5) / h) * Math.PI];
        const k = 4 * (j * w + i);
        moltenAt(-Math.cos(phi) * Math.sin(theta), Math.sin(phi) * Math.sin(theta), Math.cos(theta), 0.02).forEach((v, c) => (image.data[k + c] = v));
        image.data[k + 3] = 255;
      }
    }
    g.putImageData(image, 0, 0);
  });
}

/** A soft round shadow, darkest at its centre. */
function blob(): THREE.CanvasTexture {
  return painted(64, 64, (g) => {
    const fade = g.createRadialGradient(32, 32, 0, 32, 32, 32);
    fade.addColorStop(0, 'rgba(0, 0, 0, 0.42)');
    fade.addColorStop(0.5, 'rgba(0, 0, 0, 0.22)');
    fade.addColorStop(1, 'rgba(0, 0, 0, 0)');
    g.fillStyle = fade;
    g.fillRect(0, 0, 64, 64);
  });
}

/** A mood's sign over a head: a cartoon's red vein, a blue drop of sweat. */
function moodSign(mood: Mood): THREE.SpriteMaterial {
  const map = painted(128, 128, (g) => {
    // White around each, to show on any floor.
    g.lineCap = 'round';
    g.strokeStyle = '#ffffff';
    if (mood === 'angry') {
      // Four corners bulging towards the middle.
      const vein = new Path2D('M50 16 Q50 50 16 50 M78 16 Q78 50 112 50 M50 112 Q50 78 16 78 M78 112 Q78 78 112 78');
      g.lineWidth = 28;
      g.stroke(vein);
      g.lineWidth = 16;
      g.strokeStyle = '#e5202e';
      g.stroke(vein);
    } else {
      const drop = new Path2D('M64 14 C64 14 30 62 30 82 A34 34 0 0 0 98 82 C98 62 64 14 64 14 Z');
      g.lineWidth = 12;
      g.stroke(drop);
      g.fillStyle = '#38a8f0';
      g.fill(drop);
      g.fillStyle = '#d6efff';
      g.beginPath();
      g.ellipse(50, 84, 7, 13, 0.3, 0, Math.PI * 2);
      g.fill();
    }
  });
  return new THREE.SpriteMaterial({ map, depthTest: false });
}

/** A jersey number painted on a transparent square, for the front and back of a shirt. */
function shirtNumber(text: string, color: string): THREE.MeshBasicMaterial {
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = 128;
  const g = canvas.getContext('2d')!;
  g.fillStyle = color;
  g.font = 'bold 92px system-ui, sans-serif';
  g.textAlign = 'center';
  g.textBaseline = 'middle';
  g.fillText(text, 64, 70, 120);
  return new THREE.MeshBasicMaterial({ map: new THREE.CanvasTexture(canvas), transparent: true });
}

/** Text on a rounded sprite facing the camera, the same size on screen at any distance (scaled by
 * the caller), standing on its position. */
function tag(text: string, background: string, color: string): THREE.Sprite {
  const canvas = document.createElement('canvas');
  const g = canvas.getContext('2d')!;
  const font = '600 44px system-ui, sans-serif';
  g.font = font;
  canvas.width = Math.ceil(g.measureText(text).width) + 48;
  canvas.height = 72;
  g.fillStyle = background;
  g.beginPath();
  g.roundRect(0, 0, canvas.width, canvas.height, 18);
  g.fill();
  g.font = font;
  g.fillStyle = color;
  g.textAlign = 'center';
  g.textBaseline = 'middle';
  g.fillText(text, canvas.width / 2, canvas.height / 2 + 2);
  const sprite = new THREE.Sprite(new THREE.SpriteMaterial({ map: new THREE.CanvasTexture(canvas), depthTest: false, sizeAttenuation: false }));
  sprite.center.set(0.5, 0);
  sprite.userData.aspect = canvas.width / canvas.height;
  sprite.renderOrder = 3;
  return sprite;
}

/** The scene in `element`: a court, its net, the players and the ball, turned with the pointer;
 * it draws only when something changes. */
export function mount(element: HTMLElement, sponsors: Sponsor[] = [], events: SceneEvents = {}): Scene {
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFShadowMap;
  element.append(renderer.domElement);
  const scene = new THREE.Scene();
  // A depth range no wider than the scene: depth stays precise near the floor.
  const camera = new THREE.PerspectiveCamera(FOV, 1, NEAR, FAR);
  // In VR the headset places the camera in `rig`, which the sticks and grips move through the hall; at rest outside it.
  const rig = new THREE.Group();
  rig.add(camera);
  scene.add(rig);
  renderer.xr.enabled = true;
  renderer.xr.setReferenceSpaceType('local-floor');
  const controls = new OrbitControls(camera, renderer.domElement);
  controls.enableDamping = true;
  controls.maxPolarAngle = Math.PI / 2 - 0.05;
  controls.minDistance = 4;
  controls.maxDistance = 40;
  controls.target.copy(TARGET);
  // The nearest distance along EYE's direction framing FRAMED, found by halving.
  const frame3d = () => {
    const direction = new THREE.Vector3().subVectors(EYE, TARGET).normalize();
    let [near, far] = [controls.minDistance, controls.maxDistance];
    for (let k = 0; k < 24; k++) {
      const distance = (near + far) / 2;
      camera.position.copy(TARGET).addScaledVector(direction, distance);
      camera.lookAt(TARGET);
      camera.updateMatrixWorld();
      const fits = FRAMED.every((p) => {
        const q = p.clone().project(camera);
        return Math.abs(q.x) <= FIT && Math.abs(q.y) <= FIT;
      });
      [near, far] = fits ? [near, distance] : [distance, far];
    }
    camera.position.copy(TARGET).addScaledVector(direction, far);
    controls.update();
  };
  // Until the pointer turns the view, each new shape of it frames the court again.
  let turned = false;

  scene.add(new THREE.HemisphereLight(0xffffff, 0x888888, HEMISPHERE));
  // A soft room's light all round, on the figures, the ball and the net: rounder than the lights alone. Not the hall's, whose
  // floor it would wash out.
  const pmrem = new THREE.PMREMGenerator(renderer);
  const room = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
  pmrem.dispose();
  // The hall's lights, high above: the players, the referee and the net cast soft shadows on the floor.
  const sun = new THREE.DirectionalLight(0xffffff, 1.3);
  sun.position.set(-4, 16, 6);
  sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048);
  Object.assign(sun.shadow.camera, { left: -16, right: 16, top: 12, bottom: -12, near: 1, far: 40 });
  sun.shadow.normalBias = 0.02;
  sun.shadow.radius = 4;
  scene.add(sun);
  const castShadows = (object: THREE.Object3D) => object.traverse((o) => (o.castShadow = o instanceof THREE.Mesh));

  const solid = (color: THREE.ColorRepresentation = 0xffffff, roughness = CLOTH) => new THREE.MeshStandardMaterial({ color, roughness, envMap: room, envMapIntensity: ROOM });
  // The lines, black in this gym, over the floor: the boundary, the centre line and the attack lines, 5 cm wide.
  const lines = new THREE.Group();
  const line = new THREE.MeshBasicMaterial({ color: 0x17140c, depthWrite: false });
  const strip = (x: number, y: number, w: number, d: number) => {
    const mesh = new THREE.Mesh(new THREE.PlaneGeometry(w, d), line);
    mesh.rotation.x = -Math.PI / 2;
    mesh.renderOrder = -1;
    mesh.position.copy(at(x, y, 0));
    lines.add(mesh);
  };
  strip(0, -4.5, 18.05, 0.05);
  strip(0, 4.5, 18.05, 0.05);
  for (const x of [-9, -3, 0, 3, 9]) {
    strip(x, 0, 0.05, 9);
  }
  scene.add(lines);
  // The net: two posts in white pads, a see-through mesh, a white band on top.
  const post = solid(0x555555);
  const pad = solid(0xf1ede3);
  for (const y of [-5, 5]) {
    const mesh = new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.05, NET_TOP + 0.2, 12), post);
    mesh.position.copy(at(0, y, (NET_TOP + 0.2) / 2));
    const padding = new THREE.Mesh(new THREE.CylinderGeometry(0.12, 0.12, 1.9, 16), pad);
    padding.position.copy(at(0, y, 0.95));
    castShadows(mesh);
    castShadows(padding);
    scene.add(mesh, padding);
  }
  const net = new THREE.Mesh(new THREE.PlaneGeometry(9.5, 0.9), new THREE.MeshBasicMaterial({ map: netMesh(), transparent: true, side: THREE.DoubleSide, depthWrite: false }));
  net.rotation.y = Math.PI / 2;
  net.position.copy(at(0, 0, NET_TOP - 0.5));
  scene.add(net);
  // White bands along its top and bottom; an antenna over each sideline.
  for (const [h, high] of [
    [NET_TOP - 0.035, 0.07],
    [NET_TOP - 0.98, 0.05],
  ]) {
    const band = new THREE.Mesh(new THREE.BoxGeometry(0.02, high, 9.6), solid());
    band.position.copy(at(0, 0, h));
    castShadows(band);
    scene.add(band);
  }
  const antenna = new THREE.MeshLambertMaterial({ map: stripes() });
  for (const y of [-4.5, 4.5]) {
    const rod = new THREE.Mesh(new THREE.CylinderGeometry(0.015, 0.015, 1.8, 8), antenna);
    rod.position.copy(at(0, y, NET_TOP - 0.1));
    scene.add(rod);
  }

  // The scoreboard, repainted when the score changes.
  const boardTexture = painted(600, 280, (g) => paintScoreboard(g.canvas, null));
  let shown = '';
  const hall = addHall(scene, sponsors, boardTexture, renderer.capabilities.getMaxAnisotropy(), () => request());

  // Players: chibi figures about 1.65 m tall facing +z, shirt and shorts in their team's colours, a
  // soft shadow and their number above them; made as they first show.
  const shadow = new THREE.MeshBasicMaterial({ map: blob(), transparent: true, depthWrite: false });
  const disc = new THREE.CircleGeometry(1, 24);
  const bodies = new Map<number, { group: THREE.Group; shadow: THREE.Mesh; label: string; team: number; taped: boolean; look: string }>();
  const teamMaterials = [solid(), solid()];
  const shortsMaterials = [solid(), solid()];
  // The skins and hairs worn, one material per colour.
  const colours = new Map<string, THREE.Material>();
  const coloured = (color: string | number) => {
    const id = String(color);
    if (!colours.has(id)) {
      colours.set(id, solid(color, SKIN_SHEEN));
    }
    return colours.get(id)!;
  };
  const white = solid(0xf2f2f2);
  const pads = solid(0x222222);
  const tape = solid(0x8f959c);
  const eye = solid(0x1c1410);
  type Limbs = {
    torso: THREE.Group;
    head: THREE.Group;
    legs: { hip: THREE.Group; knee: THREE.Group; ankle: THREE.Group }[];
    arms: { shoulder: THREE.Group; upper: THREE.Mesh; elbow: THREE.Group; forearm: THREE.Mesh; hand: THREE.Mesh }[];
  };
  const limbsOf = (group: THREE.Object3D) => group.userData.limbs as Limbs;
  // A figure's face: its head in its skin or flushed, its frown; its mood's sign once it had one.
  type Face = { skull: THREE.Mesh; brows: THREE.Mesh[]; skin: THREE.Material; flushed: THREE.Material; sign?: THREE.Sprite };
  const signs = new Map<Mood, THREE.SpriteMaterial>();
  // The figures' shapes, shared by all of them.
  const shapes = {
    shoe: new THREE.BoxGeometry(0.12, 0.08, 0.23),
    sock: new THREE.CylinderGeometry(0.06, 0.055, 0.22, 10),
    tapeBand: new THREE.BoxGeometry(0.136, 0.09, 0.05),
    tapeAnkle: new THREE.CylinderGeometry(0.067, 0.065, 0.06, 10),
    tapeEnd: new THREE.BoxGeometry(0.05, 0.006, 0.17),
    thigh: new THREE.CylinderGeometry(0.066, 0.06, 0.22, 10),
    kneePad: new THREE.CylinderGeometry(0.075, 0.075, 0.1, 10),
    sleeve: new THREE.CapsuleGeometry(0.075, 0.1, 4, 10),
    upperArm: new THREE.CapsuleGeometry(0.056, UPPER_ARM - 0.06, 4, 10),
    forearm: new THREE.CapsuleGeometry(0.05, FOREARM - 0.06, 4, 10),
    hand: new THREE.SphereGeometry(0.058, 12, 8),
    eye: new THREE.SphereGeometry(0.03, 10, 8),
    brow: new THREE.BoxGeometry(0.12, 0.035, 0.03),
    shorts: new THREE.CylinderGeometry(0.21, 0.22, 0.2, 18),
    chest: new THREE.CylinderGeometry(0.24, 0.2, 0.42, 18),
    shoulders: new THREE.SphereGeometry(0.24, 18, 10),
    neck: new THREE.CylinderGeometry(0.06, 0.06, 0.1, 10),
    head: new THREE.SphereGeometry(0.25, 24, 18),
    hair: new THREE.SphereGeometry(0.265, 24, 14, 0, Math.PI * 2, 0, Math.PI * 0.55),
    // Over the ears to the nape; a long bob, to mid-neck; a ponytail.
    hairMid: new THREE.SphereGeometry(0.272, 24, 16, 0, Math.PI * 2, 0, Math.PI * 0.64),
    hairBack: new THREE.CylinderGeometry(0.262, 0.21, 0.28, 18, 1, true, Math.PI / 2, Math.PI),
    bun: new THREE.SphereGeometry(0.095, 12, 10),
    tail: new THREE.CapsuleGeometry(0.075, 0.3, 4, 10),
    number: new THREE.PlaneGeometry(0.22, 0.22),
  };
  // The shirt numbers and badges, one per team and label, shared by the figures showing them.
  const marks = new Map<string, { numbers: THREE.MeshBasicMaterial; badge: THREE.Sprite }>();
  /** A figure in `shirt` and `shorts` with `look`'s hair and skin, else short black hair and a made-up skin, jointed at the
   * hips, knees, ankles, shoulders, elbows and neck (`limbsOf`, its right side first). */
  const figure = (shirt: THREE.Material, shorts: THREE.Material, taped = false, look?: Look) => {
    const tone = look?.skin ? SKINS[look.skin - 1] : SKIN;
    const skin = coloured(tone);
    // A woman's: narrower shoulders and waist, wider hips, a little smaller.
    const woman = look?.figure === 'woman';
    const [shoulders, waist, hips] = woman ? [0.8, 0.85, 1.08] : [1, 1, 1];
    const bald = look?.hair === 'bald';
    const hair = coloured(HAIR_COLOURS[look?.hair && look.hair !== 'bald' ? look.hair : 'black']);
    const group = new THREE.Group();
    const part = (parent: THREE.Object3D, geometry: THREE.BufferGeometry, material: THREE.Material, x: number, y: number, z = 0) => {
      const mesh = new THREE.Mesh(geometry, material);
      mesh.position.set(x, y, z);
      parent.add(mesh);
      return mesh;
    };
    const torso = new THREE.Group();
    torso.position.y = HIP;
    group.add(torso);
    // The head tilts on the neck towards the ball.
    const head = new THREE.Group();
    head.position.y = NECK - HIP;
    torso.add(head);
    const legs: Limbs['legs'] = [];
    const arms: Limbs['arms'] = [];
    for (const side of [-1, 1]) {
      // A leg: the thigh from the hip, the shin from the knee, the foot from the ankle, each part at its height standing.
      const hip = new THREE.Group();
      hip.position.set(side * 0.1, HIP, 0);
      group.add(hip);
      const knee = new THREE.Group();
      knee.position.y = KNEE - HIP;
      hip.add(knee);
      const ankle = new THREE.Group();
      ankle.position.y = ANKLE - KNEE;
      knee.add(ankle);
      legs.push({ hip, knee, ankle });
      part(ankle, shapes.shoe, white, 0, 0.04 - ANKLE, 0.03);
      part(knee, shapes.sock, white, 0, 0.19 - KNEE);
      if (taped) {
        // Wound in a hurry, an end trailing behind the heel.
        part(ankle, shapes.tapeBand, tape, 0, 0.04 - ANKLE, 0.09).rotation.y = side * 0.15;
        part(ankle, shapes.tapeBand, tape, 0, 0.04 - ANKLE, -0.03).rotation.y = side * -0.12;
        part(knee, shapes.tapeAnkle, tape, 0, 0.12 - KNEE);
        part(ankle, shapes.tapeEnd, tape, side * 0.02, 0.006 - ANKLE, -0.16).rotation.y = side * 0.25;
      }
      part(hip, shapes.thigh, skin, 0, 0.39 - HIP);
      part(knee, shapes.kneePad, pads, 0, 0.32 - KNEE);
      // An arm: the sleeve on the shoulder, the upper arm a little out from the body, the forearm and hand from the elbow.
      const shoulder = new THREE.Group();
      shoulder.position.set(side * 0.25 * shoulders, SHOULDER - HIP, 0);
      torso.add(shoulder);
      part(shoulder, shapes.sleeve, shirt, side * 0.01, 1.0 - SHOULDER).rotation.z = side * 0.3;
      const out = new THREE.Group();
      out.rotation.z = side * 0.17;
      shoulder.add(out);
      const upper = part(out, shapes.upperArm, skin, 0, -UPPER_ARM / 2);
      const elbow = new THREE.Group();
      elbow.position.y = -UPPER_ARM;
      out.add(elbow);
      const forearm = part(elbow, shapes.forearm, skin, 0, -FOREARM / 2);
      const hand = part(elbow, shapes.hand, skin, 0, -FOREARM);
      arms.push({ shoulder, upper, elbow, forearm, hand });
      part(head, shapes.eye, eye, side * 0.085, EYES - NECK, 0.235);
    }
    part(torso, shapes.shorts, shorts, 0, 0.58 - HIP).scale.set(hips, 1, 0.75);
    part(torso, shapes.chest, shirt, 0, 0.88 - HIP).scale.set(waist, 1, 0.7);
    part(torso, shapes.shoulders, shirt, 0, SHOULDER - HIP).scale.set(shoulders, 0.42, 0.7);
    part(torso, shapes.neck, skin, 0, 1.15 - HIP);
    const skull = part(head, shapes.head, skin, 0, 1.38 - NECK);
    const brows = [-1, 1].map((side) => {
      const brow = part(head, shapes.brow, eye, side * 0.09, EYES - NECK + 0.06, 0.245);
      // Slanted, its outer end wrapped around the head.
      brow.rotation.set(0, side * 0.5, side * FROWN);
      brow.visible = false;
      return brow;
    });
    const flushed = coloured(`#${new THREE.Color(tone).lerp(new THREE.Color(FLUSH), 0.75).getHexString()}`);
    group.userData.face = { skull, brows, skin, flushed } satisfies Face;
    // A cap of hair over the top, tilted back to leave the forehead bare. Never guessed bald (the owner's rule, 16 Nov): only
    // when the Names tab says so.
    // A woman's short hair in a long bob: the card's picture, from the front, does not show hair tied behind.
    const style = woman && (look?.style ?? 'short') === 'short' ? 'long' : (look?.style ?? 'short');
    if (bald) {
      // Nothing over the head.
    } else if (style === 'short') {
      part(head, shapes.hair, hair, 0, 1.4 - NECK).rotation.x = -0.35;
    } else {
      part(head, shapes.hairMid, hair, 0, 1.4 - NECK).rotation.x = style === 'ponytail' ? -0.42 : -0.58;
      if (style === 'long') {
        // Down to the middle of the neck (the owner's pick among five, 16 Nov: a long bob).
        part(head, shapes.hairBack, hair, 0, 1.26 - NECK, -0.02);
      } else if (style === 'ponytail') {
        // Tied high at the back, the tail hanging clear of the head: seen from the side and over the shoulders.
        part(head, shapes.bun, hair, 0, 1.54 - NECK, -0.22);
        part(head, shapes.tail, hair, 0, 1.34 - NECK, -0.36).rotation.x = 0.45;
      }
    }
    group.userData.limbs = { torso, head, legs, arms };
    group.scale.setScalar(woman ? 0.95 : 1);
    return group;
  };
  /** Stands a figure in `pose`: the pelvis lowered by the crouch, the knees bending forward to keep the feet flat on the
   * floor, the back leg's knee folding as it swings when running, the elbows bent. */
  const posed = (group: THREE.Group, pose: FigurePose) => {
    const { torso, legs, arms } = limbsOf(group);
    const pelvis = HIP - CROUCH_M * pose.crouch;
    torso.position.y = pelvis;
    torso.rotation.x = pose.lean;
    // The hip and knee angles bringing the ankle under the hip (two bones, the law of cosines).
    const [thigh, shin, reach] = [HIP - KNEE, KNEE - ANKLE, Math.max(0.05, pelvis - ANKLE)];
    const hipAngle = Math.acos(Math.min(1, (thigh * thigh + reach * reach - shin * shin) / (2 * thigh * reach)));
    const kneeAngle = Math.PI - Math.acos(Math.max(-1, Math.min(1, (thigh * thigh + shin * shin - reach * reach) / (2 * thigh * shin))));
    legs.forEach((leg, k) => {
      const swing = (k ? 1 : -1) * pose.stride;
      const kick = RUN_KICK * Math.max(0, swing);
      leg.hip.position.y = pelvis;
      leg.hip.rotation.x = swing - hipAngle;
      leg.knee.rotation.x = kneeAngle + kick;
      leg.ankle.rotation.x = hipAngle - kneeAngle - swing - kick * 0.5;
    });
    arms.forEach((arm, k) => {
      const { pitch, roll, stretch, bend = REST_BEND } = pose.arms[k];
      arm.shoulder.rotation.x = -pitch;
      arm.shoulder.rotation.z = (k ? -1 : 1) * roll;
      arm.upper.scale.y = stretch;
      arm.upper.position.y = (-UPPER_ARM / 2) * stretch;
      arm.elbow.position.y = -UPPER_ARM * stretch;
      arm.elbow.rotation.x = -bend;
      arm.forearm.scale.y = stretch;
      arm.forearm.position.y = (-FOREARM / 2) * stretch;
      arm.hand.position.y = -FOREARM * stretch;
    });
  };
  /** A figure's `mood` drawn at `seconds`; none, its marks wiped off. */
  const mooded = (group: THREE.Group, mood: Mood | undefined, seconds: number) => {
    const face = group.userData.face as Face;
    face.skull.material = mood === 'angry' ? face.flushed : face.skin;
    face.brows.forEach((brow) => (brow.visible = mood === 'angry'));
    if (face.sign) {
      face.sign.visible = !!mood;
    }
    if (!mood) {
      return;
    }
    if (!signs.has(mood)) {
      signs.set(mood, moodSign(mood));
    }
    if (!face.sign) {
      face.sign = new THREE.Sprite();
      face.sign.renderOrder = 2;
      group.add(face.sign);
    }
    const sign = face.sign;
    sign.material = signs.get(mood)!;
    if (mood === 'angry') {
      // Over the head's right, throbbing.
      sign.center.set(-0.2, 0);
      sign.position.y = 1.5;
      sign.scale.setScalar(SIGN_M * (1 + 0.2 * Math.sin(2 * Math.PI * THROB_HZ * seconds)));
    } else {
      // Down the head's left, again and again.
      sign.center.set(1.9, 1);
      sign.position.y = 1.75 - 0.3 * ((seconds * DROP_HZ) % 1);
      sign.scale.setScalar(SIGN_M * 0.7);
    }
  };
  /** Tilts a figure's head up or down towards the height `rise` above its eyes, `away` from it. */
  const looks = (group: THREE.Group, rise: number, away: number) => {
    const { head, torso } = limbsOf(group);
    head.rotation.x = Math.max(-HEAD_UP, Math.min(HEAD_DOWN, -Math.atan2(rise, Math.max(0.3, away)) - torso.rotation.x));
  };
  // The first referee on a stand behind the far post, facing the court.
  const black = solid(0x202020);
  const stand = new THREE.Mesh(new THREE.BoxGeometry(0.6, 1.0, 0.6), solid(0xa7afb8));
  stand.position.copy(at(0, -5.8, 0.5));
  const referee = figure(black, black);
  referee.position.copy(at(0, -5.8, 1.0));
  castShadows(stand);
  castShadows(referee);
  scene.add(stand, referee);
  const player = (key: number, team: number, label: string, taped: boolean, look: Look | undefined, colors: SceneState['colors']) => {
    const known = bodies.get(key);
    const worn = lookKey(look);
    if (known && known.label === label && known.team === team && known.taped === taped && known.look === worn) {
      return known;
    }
    if (known) {
      scene.remove(known.group, known.shadow);
    }
    const group = figure(teamMaterials[team - 1], shortsMaterials[team - 1], taped, look);
    const id = `${team}:${label}`;
    let mark = marks.get(id);
    if (!mark) {
      mark = { numbers: shirtNumber(label, colors.teamText[team - 1]), badge: badge(label, colors.team[team - 1], colors.teamText[team - 1]) };
      marks.set(id, mark);
    }
    for (const side of [1, -1]) {
      const mesh = new THREE.Mesh(shapes.number, mark.numbers);
      mesh.position.set(0, 0.9 - HIP, side * 0.158);
      mesh.rotation.y = side === 1 ? 0 : Math.PI;
      limbsOf(group).torso.add(mesh);
    }
    // A clone shares its material, so its texture.
    const number = mark.badge.clone();
    number.position.y = 2.0;
    group.add(number);
    group.userData.badge = number;
    group.userData.key = key;
    castShadows(group);
    const ground = new THREE.Mesh(disc, shadow);
    ground.rotation.x = -Math.PI / 2;
    ground.scale.setScalar(0.42);
    scene.add(group, ground);
    const made = { group, shadow: ground, label, team, taped, look: worn };
    bodies.set(key, made);
    return made;
  };

  // A match ball's yellow: it stands out from the floor and both teams.
  const ballMaterial = new THREE.MeshStandardMaterial({ map: ballSkin(), roughness: 0.45, emissive: 0x161616, envMap: room, envMapIntensity: ROOM });
  const ball = new THREE.Mesh(new THREE.SphereGeometry(BALL_R, 32, 20), ballMaterial);
  // Where the ball was last drawn: it rolls over the way it went.
  const rolled = new THREE.Vector3();
  let rolling = false;
  const ballShadow = new THREE.Mesh(disc, shadow);
  ballShadow.rotation.x = -Math.PI / 2;
  ballShadow.scale.setScalar(BALL_R * 1.2);
  const trailMaterial = new THREE.MeshBasicMaterial({ transparent: true, vertexColors: true, depthWrite: false, side: THREE.DoubleSide });
  const trail = new THREE.Mesh(new THREE.BufferGeometry(), trailMaterial);
  ball.castShadow = true;
  scene.add(ball, ballShadow, trail);
  // Rings on the floor: around a player touching the ball, where it lands.
  const rings: THREE.Mesh[] = [];
  const ringMaterial = new THREE.MeshBasicMaterial({ transparent: true, depthWrite: false, side: THREE.DoubleSide });
  const landingMaterial = new THREE.MeshBasicMaterial({ transparent: true, depthWrite: false, side: THREE.DoubleSide });
  const ringGeometry = new THREE.RingGeometry(0.92, 1, 40);
  // The floor's spots: a disc and its ring, one material each.
  const spotMarks: { disc: THREE.Mesh; ring: THREE.Mesh; material: THREE.MeshBasicMaterial }[] = [];
  const MARK_R = 0.32;

  // The hovered player's name, above their number.
  let tip: { text: string; sprite: THREE.Sprite } | null = null;
  const raycaster = new THREE.Raycaster();

  // The controllers, in the rig: their sticks read every frame, the trigger presses the panel's button the right hand points
  // at, else plays and pauses. The panel rides the left hand, the ray the right one.
  const panel = vrPanel();
  panel.mesh.position.copy(PANEL_AT);
  panel.mesh.rotation.x = PANEL_TILT;
  const ray = new THREE.Line(new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(), new THREE.Vector3(0, 0, -1)]), new THREE.LineBasicMaterial({ color: 0xffffff }));
  ray.visible = false;
  let pointed: VrAction | null = null;
  const hands = [0, 1].map((k) => {
    const hand = renderer.xr.getController(k);
    hand.addEventListener('connected', (e) => {
      hand.userData.source = e.data;
      if (e.data.handedness === 'left') {
        hand.add(panel.mesh);
      } else if (e.data.handedness === 'right') {
        hand.add(ray);
      }
    });
    hand.addEventListener('disconnected', () => {
      hand.userData.source = null;
      hand.remove(panel.mesh, ray);
    });
    hand.addEventListener('select', () => {
      if (pointed !== null && ray.parent === hand) {
        events.onControl?.(pointed);
      } else {
        events.onSelect?.();
      }
    });
    // A small ball where the hand is: the controllers are not drawn.
    hand.add(new THREE.Mesh(new THREE.SphereGeometry(0.03, 12, 8), solid(0xdddddd)));
    rig.add(hand);
    return hand;
  });
  const head = new THREE.Vector3();
  const up = new THREE.Vector3(0, 1, 0);
  // The teleport's arc, dots ARC_STEP_S of flight apart, and the ring where it lands: light blue, red where one cannot go.
  const dots = new THREE.InstancedMesh(new THREE.SphereGeometry(0.012, 8, 6), new THREE.MeshBasicMaterial({ depthTest: false, transparent: true }), ARC_POINTS);
  const spot = new THREE.Mesh(new THREE.RingGeometry(0.22, 0.3, 32).rotateX(-Math.PI / 2), new THREE.MeshBasicMaterial({ depthTest: false, transparent: true }));
  for (const mark of [dots, spot]) {
    mark.frustumCulled = false;
    mark.visible = false;
    mark.renderOrder = 5;
    scene.add(mark);
  }
  // Black around the eyes during a blink, VEIL_M away: nearer, the near plane (DIRECTED_NEAR) cut it off the view's sides.
  const veil = new THREE.Mesh(new THREE.SphereGeometry(VEIL_M, 16, 8), new THREE.MeshBasicMaterial({ color: 0x000000, side: THREE.BackSide, transparent: true, depthTest: false }));
  veil.renderOrder = 10;
  veil.visible = false;
  camera.add(veil);
  // The rig's height putting the viewer's eyes at the figures', measured at their first pose; the hand aiming, where its
  // arc lands (null on a wall or near one), the blink under way, whether the right stick turned and is not yet back.
  let lift: number | null = null;
  let aiming: THREE.Object3D | null = null;
  let landing: THREE.Vector3 | null = null;
  let blink: { t: number; to: THREE.Vector3; moved: boolean } | null = null;
  let snapped = false;
  /** Throws the arc from `hand` and finds where it lands, null on a wall or near one. */
  const throwArc = (hand: THREE.Object3D) => {
    hand.updateWorldMatrix(true, false);
    const p = new THREE.Vector3().setFromMatrixPosition(hand.matrixWorld);
    const v = new THREE.Vector3(0, 0, -1).transformDirection(hand.matrixWorld).multiplyScalar(ARC_SPEED);
    const place = new THREE.Matrix4();
    let landed = false;
    let count = 0;
    while (!landed && count < ARC_POINTS) {
      dots.setMatrixAt(count++, place.makeTranslation(p));
      const next = p.clone().addScaledVector(v, ARC_STEP_S);
      v.y -= 9.8 * ARC_STEP_S;
      // A wall stops it.
      if (Math.abs(next.x) > FLOOR.x || next.z < FLOOR.far || next.z > FLOOR.near) {
        break;
      }
      landed = next.y <= 0;
      p.copy(landed ? p.lerp(next, p.y / (p.y - next.y)).setY(0) : next);
    }
    dots.count = count;
    dots.instanceMatrix.needsUpdate = true;
    const inside = Math.abs(p.x) < FLOOR.x - WALL_GAP && p.z > FLOOR.far + WALL_GAP && p.z < FLOOR.near - WALL_GAP;
    landing = landed && inside ? p : null;
    const colour = landing ? 0x7dd3fc : 0xef4444;
    (dots.material as THREE.MeshBasicMaterial).color.set(colour);
    (spot.material as THREE.MeshBasicMaterial).color.set(colour);
    spot.position.copy(p);
    dots.visible = true;
    spot.visible = landed;
  };
  const pointer = new THREE.Raycaster();
  /** Finds what the right hand's ray points at on the panel, lit, the ray drawn up to it. */
  const point = () => {
    const hand = ray.parent;
    pointed = null;
    if (hand && panel.mesh.parent) {
      hand.updateMatrixWorld();
      panel.mesh.updateMatrixWorld();
      pointer.ray.origin.setFromMatrixPosition(hand.matrixWorld);
      pointer.ray.direction.set(0, 0, -1).transformDirection(hand.matrixWorld);
      pointer.far = RAY_M;
      const hit = pointer.intersectObject(panel.mesh, false)[0];
      if (hit?.uv) {
        pointed = panel.at(hit.uv);
        ray.scale.z = hit.distance;
      }
    }
    ray.visible = pointed !== null;
    panel.hover(pointed);
  };
  /** Moves the rig by the sticks over `seconds`: the teleport's arc and blink, the snap turns. */
  const steer = (seconds: number) => {
    rig.position.y = lift ?? 0;
    if (blink) {
      blink.t += seconds;
      if (!blink.moved && blink.t >= FADE_S) {
        // The head lands on the spot, the eyes at their height.
        camera.getWorldPosition(head);
        rig.position.x += blink.to.x - head.x;
        rig.position.z += blink.to.z - head.z;
        blink.moved = true;
      }
      (veil.material as THREE.MeshBasicMaterial).opacity = Math.min(1, blink.t < FADE_S ? blink.t / FADE_S : 2 - blink.t / FADE_S);
      veil.visible = blink.t < 2 * FADE_S;
      if (!veil.visible) {
        blink = null;
      }
    }
    for (const hand of hands) {
      const source = hand.userData.source as XRInputSource | null;
      const axes = source?.gamepad?.axes;
      if (!axes || axes.length < 4) {
        continue;
      }
      const [x, y] = [axes[2], axes[3]];
      if (source!.handedness === 'left') {
        if (!aiming && -y > PUSH) {
          aiming = hand;
        }
        if (aiming === hand && Math.hypot(x, y) < REST) {
          aiming = null;
          dots.visible = spot.visible = false;
          if (landing && !blink) {
            blink = { t: 0, to: landing.clone(), moved: false };
          }
        } else if (aiming === hand) {
          throwArc(hand);
        }
      } else if (!snapped && Math.abs(x) > PUSH) {
        // Around the vertical through the viewer's head, which stays where it is.
        const angle = -Math.sign(x) * SNAP;
        camera.getWorldPosition(head);
        rig.position.sub(head).applyAxisAngle(up, angle).add(head);
        rig.rotation.y += angle;
        snapped = true;
      } else if (Math.abs(x) < REST) {
        snapped = false;
      }
    }
  };
  /** Forgets the moves under way. */
  const still = () => {
    lift = landing = aiming = blink = null;
    snapped = false;
    dots.visible = spot.visible = veil.visible = false;
  };
  // The page's view, put back on leaving VR.
  let before: { position: THREE.Vector3; quaternion: THREE.Quaternion; target: THREE.Vector3; fov: number; near: number; controls: boolean } | null = null;
  let last = 0;
  // Heard at the headset's first frame, while `enterVr` waits for it.
  let firstFrame: (() => void) | null = null;
  renderer.xr.addEventListener('sessionstart', () => {
    before = { position: camera.position.clone(), quaternion: camera.quaternion.clone(), target: controls.target.clone(), fov: camera.fov, near: camera.near, controls: controls.enabled };
    controls.enabled = false;
    rig.position.copy(VR_START);
    rig.rotation.set(0, 0, 0);
    still();
    camera.near = DIRECTED_NEAR;
    camera.updateProjectionMatrix();
    cancelAnimationFrame(frame);
    frame = 0;
    last = 0;
    events.onSession?.(renderer.xr.getSession());
    // Set after three.js stopped the window's loop at the session's start, which this restarts: only the headset's frames
    // (with an XRFrame) draw.
    renderer.setAnimationLoop((time, xrFrame) => {
      if (!xrFrame) {
        return;
      }
      firstFrame?.();
      steer(last ? Math.min(0.1, (time - last) / 1000) : 0);
      point();
      last = time;
      renderer.render(scene, camera);
      // The render put the headset's pose in the camera, in the rig.
      if (lift === null && camera.position.y > 0.5) {
        lift = EYES - camera.position.y;
      }
    });
  });
  renderer.xr.addEventListener('sessionend', () => {
    renderer.setAnimationLoop(null);
    events.onSession?.(null);
    still();
    pointed = null;
    ray.visible = false;
    rig.position.set(0, 0, 0);
    rig.rotation.set(0, 0, 0);
    if (before) {
      camera.position.copy(before.position);
      camera.quaternion.copy(before.quaternion);
      controls.target.copy(before.target);
      controls.enabled = before.controls;
      camera.fov = before.fov;
      camera.near = before.near;
      camera.updateProjectionMatrix();
      before = null;
    }
    request();
  });
  const inVr = () => renderer.xr.isPresenting;

  let frame = 0;
  const draw = () => {
    frame = 0;
    if (!directed) {
      controls.update();
    }
    renderer.render(scene, camera);
    // Damping carries the turn on over the next frames.
    if (moving) {
      request();
    }
  };
  const request = () => {
    // The headset's loop draws every frame.
    if (inVr()) {
      return;
    }
    frame ||= requestAnimationFrame(draw);
  };
  let moving = false;
  // The TV director holds the camera: the view the pointer left comes back after.
  let directed: { position: THREE.Vector3; target: THREE.Vector3 } | null = null;
  controls.addEventListener('start', () => {
    moving = true;
    turned = true;
  });
  controls.addEventListener('end', () => {
    setTimeout(() => (moving = false), 600);
  });
  controls.addEventListener('change', request);
  const resize = () => {
    const { width, height } = element.getBoundingClientRect();
    const size = renderer.getSize(new THREE.Vector2());
    if (Math.round(width) === size.x && Math.round(height) === size.y) {
      return;
    }
    renderer.setSize(width, height, false);
    camera.aspect = width / Math.max(1, height);
    camera.updateProjectionMatrix();
    if (!turned && !directed) {
      frame3d();
    }
    // Resizing clears the canvas: drawn at once, not a frame later, or it shows empty for a frame.
    renderer.render(scene, camera);
  };
  const observer = new ResizeObserver(resize);
  observer.observe(element);
  resize();

  let updated = 0;
  return {
    update(given) {
      // In VR the viewer moves themself: no director's camera, nobody hidden.
      const state = inVr() ? { ...given, camera: null, hidden: null } : given;
      const { colors } = state;
      const now = performance.now();
      const elapsed = (now - updated) / 1000;
      updated = now;
      if (state.camera) {
        directed ??= { position: camera.position.clone(), target: controls.target.clone() };
        controls.enabled = false;
        camera.position.copy(at(state.camera.eye.x, state.camera.eye.y, state.camera.eye.h));
        camera.lookAt(at(state.camera.target.x, state.camera.target.y, state.camera.target.h));
        camera.fov = state.camera.fov;
        camera.near = DIRECTED_NEAR;
        camera.updateProjectionMatrix();
      } else if (directed) {
        camera.position.copy(directed.position);
        controls.target.copy(directed.target);
        directed = null;
        controls.enabled = true;
        camera.fov = FOV;
        camera.near = NEAR;
        camera.updateProjectionMatrix();
        controls.update();
      }
      // The roof's beams from under it only: above the roof (a game's high camera) they would cross the court.
      hall.frame.visible = !!state.camera && underRoof(camera.position);
      teamMaterials.forEach((m, k) => m.color.set(colors.team[k]));
      shortsMaterials.forEach((m, k) => m.color.set(colors.team[k]).multiplyScalar(0.78));
      ringMaterial.color.set(colors.foreground);
      landingMaterial.color.set(colors.primary);
      if (state.referee) {
        posed(referee, state.referee);
      }
      const seen = new Set<number>();
      for (const p of state.players) {
        const body = player(p.key, p.team, p.label, !!p.taped, p.look, colors);
        body.group.position.copy(at(p.x, p.y, p.jump));
        if (p.pose) {
          posed(body.group, p.pose);
        }
        // Facing where they turn, else the ball, else the net.
        const [tx, ty] = p.faces ? [p.faces.x, p.faces.y] : state.ball ? [state.ball.x, state.ball.y] : [0, p.y];
        if (Math.hypot(tx - p.x, ty - p.y) > 0.3) {
          const facing = Math.atan2(tx - p.x, ty - p.y);
          body.group.rotation.y = body.group.visible ? turnedTo(body.group.rotation.y, facing, elapsed) : facing;
        }
        // The eyes on the ball while it flies, else ahead: on whom they turn to.
        const watched = p.faces ? null : state.ball;
        looks(body.group, watched ? watched.h - p.jump - EYES : 0, watched ? Math.hypot(watched.x - p.x, watched.y - p.y) : 1);
        mooded(body.group, p.mood, now / 1000);
        body.shadow.position.copy(at(p.x, p.y, 0.006));
        body.group.visible = p.key !== state.hidden;
        // On TV the shirts and the commentary say who it is: a badge would fill a close-up.
        (body.group.userData.badge as THREE.Sprite).visible = !state.camera || !!state.badges;
        body.shadow.visible = true;
        seen.add(p.key);
      }
      for (const [key, body] of bodies) {
        if (!seen.has(key)) {
          body.group.visible = body.shadow.visible = false;
        }
      }
      if (JSON.stringify(state.board) !== shown) {
        shown = JSON.stringify(state.board);
        paintScoreboard(boardTexture.image as HTMLCanvasElement, state.board);
        boardTexture.needsUpdate = true;
      }
      const tipped = state.players.find((p) => p.tip);
      if (tip && tip.text !== tipped?.tip) {
        scene.remove(tip.sprite);
        tip.sprite.material.map?.dispose();
        tip.sprite.material.dispose();
        tip = null;
      }
      if (tipped?.tip) {
        tip ??= { text: tipped.tip, sprite: tag(tipped.tip, colors.foreground, colors.floor) };
        // Unattenuated sprites are sized as at 1 m from the camera.
        const height = (TIP_PX / Math.max(1, renderer.domElement.clientHeight)) * 2 * Math.tan(THREE.MathUtils.degToRad(camera.fov / 2));
        tip.sprite.scale.set(height * tip.sprite.userData.aspect, height, 1);
        tip.sprite.position.copy(at(tipped.x, tipped.y, tipped.jump + 2.4));
        // Sized in the page's pixels: none in the headset.
        tip.sprite.visible = !inVr();
        scene.add(tip.sprite);
      }
      ball.visible = ballShadow.visible = state.ball !== null;
      rolling &&= state.ball !== null;
      ball.scale.setScalar(state.camera ? TV_BALL : 1);
      if (state.ball) {
        ball.position.copy(at(state.ball.x, state.ball.y, Math.max(BALL_R, state.ball.h)));
        // It spins forward as it flies, at SPIN of a rolling ball's turn; not across a jump in the video.
        const way = ball.position.clone().sub(rolled);
        const far = way.length();
        if (rolling && far > 0.001 && far < SPIN_MAX_M) {
          ball.rotateOnWorldAxis(new THREE.Vector3(0, 1, 0).cross(way).normalize(), (SPIN * far) / BALL_R);
        }
        rolled.copy(ball.position);
        rolling = true;
        ballShadow.position.copy(at(state.ball.x, state.ball.y, 0.007));
      }
      // The trail: a ribbon facing the camera, from transparent at its tail to the ball, as wide and
      // strong as the ball is fast (a slow set leaves almost none, an attack a streak).
      const points = state.trail.map((p) => at(p.x, p.y, Math.max(BALL_R, p.h)));
      const eye = camera.getWorldPosition(new THREE.Vector3());
      const length = points.slice(1).reduce((sum, p, k) => sum + p.distanceTo(points[k]), 0);
      const strength = Math.min(1, Math.max(0, (length / TRAIL_S - SLOW) / (FAST - SLOW)));
      trail.visible = points.length > 1 && strength > 0;
      if (trail.visible) {
        const vertices: number[] = [];
        const shades: number[] = [];
        const tint = new THREE.Color(colors.foreground);
        points.forEach((p, k) => {
          const next = points[Math.min(k + 1, points.length - 1)];
          const back = points[Math.max(k - 1, 0)];
          const along = (k + 1) / points.length;
          const side = new THREE.Vector3()
            .subVectors(next, back)
            .cross(new THREE.Vector3().subVectors(eye, p))
            .normalize()
            .multiplyScalar(BALL_R * (0.35 + 0.65 * strength) * along);
          vertices.push(p.x + side.x, p.y + side.y, p.z + side.z, p.x - side.x, p.y - side.y, p.z - side.z);
          const alpha = 0.6 * strength * along * along;
          shades.push(tint.r, tint.g, tint.b, alpha, tint.r, tint.g, tint.b, alpha);
        });
        const index: number[] = [];
        for (let k = 0; k < points.length - 1; k++) {
          index.push(2 * k, 2 * k + 1, 2 * k + 2, 2 * k + 1, 2 * k + 3, 2 * k + 2);
        }
        trail.geometry.dispose();
        trail.geometry = new THREE.BufferGeometry()
          .setAttribute('position', new THREE.Float32BufferAttribute(vertices, 3))
          .setAttribute('color', new THREE.Float32BufferAttribute(shades, 4))
          .setIndex(index);
      }
      const wanted = [...state.rings.map((r) => ({ ...r, landing: false })), ...state.landings.map((r) => ({ ...r, landing: true }))];
      while (rings.length < wanted.length) {
        const ring = new THREE.Mesh(ringGeometry, ringMaterial);
        ring.rotation.x = -Math.PI / 2;
        scene.add(ring);
        rings.push(ring);
      }
      rings.forEach((ring, k) => {
        const r = wanted[k];
        ring.visible = r !== undefined;
        if (r) {
          ring.material = r.landing ? landingMaterial : ringMaterial;
          ring.position.copy(at(r.x, r.y, 0.008));
          ring.scale.setScalar(r.landing ? 0.3 + 1.4 * r.f : 0.5 + 0.5 * r.f);
        }
      });
      const spots = state.marks ?? [];
      while (spotMarks.length < spots.length) {
        const material = new THREE.MeshBasicMaterial({ transparent: true, opacity: 0.9, depthWrite: false, side: THREE.DoubleSide });
        const mark = { disc: new THREE.Mesh(disc, material), ring: new THREE.Mesh(ringGeometry, material), material };
        mark.disc.rotation.x = mark.ring.rotation.x = -Math.PI / 2;
        mark.disc.scale.setScalar(MARK_R);
        mark.ring.scale.setScalar(MARK_R * 2);
        scene.add(mark.disc, mark.ring);
        spotMarks.push(mark);
      }
      spotMarks.forEach((mark, k) => {
        const spot = spots[k];
        mark.disc.visible = mark.ring.visible = spot !== undefined;
        if (spot) {
          mark.material.color.set(spot.color);
          mark.disc.position.copy(at(spot.x, spot.y, 0.01 + k * 0.002));
          mark.ring.position.copy(at(spot.x, spot.y, 0.01 + k * 0.002));
        }
      });
      // One opacity per material: the newest ring's.
      ringMaterial.opacity = 1 - (state.rings[0]?.f ?? 0);
      landingMaterial.opacity = 1 - (state.landings[0]?.f ?? 0);
      request();
    },
    pick(clientX, clientY) {
      const box = renderer.domElement.getBoundingClientRect();
      raycaster.setFromCamera(new THREE.Vector2(((clientX - box.left) / box.width) * 2 - 1, 1 - ((clientY - box.top) / box.height) * 2), camera);
      const shown = [...bodies.values()].filter((b) => b.group.visible).map((b) => b.group);
      let hit: THREE.Object3D | null = raycaster.intersectObjects(shown, true)[0]?.object ?? null;
      while (hit && hit.userData.key === undefined) {
        hit = hit.parent;
      }
      return hit ? (hit.userData.key as number) : null;
    },
    floorAt(clientX, clientY) {
      const box = renderer.domElement.getBoundingClientRect();
      raycaster.setFromCamera(new THREE.Vector2(((clientX - box.left) / box.width) * 2 - 1, 1 - ((clientY - box.top) / box.height) * 2), camera);
      const found = raycaster.ray.intersectPlane(new THREE.Plane(new THREE.Vector3(0, 1, 0), 0), new THREE.Vector3());
      // `at` puts the court's y on three.js's z.
      return found && { x: found.x, y: found.z };
    },
    async enterVr() {
      const session = await navigator.xr!.requestSession('immersive-vr', { optionalFeatures: ['local-floor', 'bounded-floor'] });
      // three.js draws in a projection layer where the browser has them; Brave's (Chromium 158, a PC headset) never gets a
      // frame: the plain layer every browser has instead, hiding them while three.js picks.
      const binding = typeof XRWebGLBinding === 'undefined' ? null : XRWebGLBinding.prototype;
      const layers = binding && Object.getOwnPropertyDescriptor(binding, 'createProjectionLayer');
      if (layers) {
        delete (binding as Partial<XRWebGLBinding>).createProjectionLayer;
      }
      try {
        await renderer.xr.setSession(session);
      } catch (error) {
        // A session granted but not taken (no 'local-floor' space) holds the headset: the next try would be refused.
        void session.end().catch(() => {});
        throw error;
      } finally {
        if (layers) {
          Object.defineProperty(binding, 'createProjectionLayer', layers);
        }
      }
      // A headset sending no frame would leave the page still: out of VR, said as failed.
      const shown = await new Promise<boolean>((resolve) => {
        firstFrame = () => resolve(true);
        setTimeout(() => resolve(false), FIRST_FRAME_MS);
      });
      firstFrame = null;
      if (!shown) {
        void session.end();
        throw new Error('The headset sent no frame.');
      }
    },
    leaveVr() {
      void renderer.xr.getSession()?.end();
    },
    panel(state) {
      panel.set(state);
    },
    dispose() {
      void renderer.xr.getSession()?.end();
      hall.stop();
      observer.disconnect();
      cancelAnimationFrame(frame);
      controls.dispose();
      panel.dispose();
      room.dispose();
      renderer.dispose();
      // dispose() keeps the WebGL context, and browsers hold only a few.
      renderer.forceContextLoss();
      renderer.domElement.remove();
    },
  };
}
