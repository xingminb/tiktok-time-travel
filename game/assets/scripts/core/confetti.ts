/** Confetti: paper bits launched from the bottom corners that flutter down. Engine-free. */

export interface Piece {
    x: number; y: number;      // centre, screen coords (origin centre, y up)
    vx: number; vy: number;    // px/s
    angle: number; spin: number; // radians, radians/s
    w: number; h: number;
    color: number;             // index into the caller's palette
    age: number; life: number; // seconds
}

const GRAVITY = 900;
const DRAG = 1.6; // per second, horizontal air resistance; paper falls slowly

/** Two bursts from the bottom corners, aimed up and towards the middle. `rnd` returns [0, 1). */
export function burst(count: number, W: number, H: number, colors: number, rnd: () => number = Math.random): Piece[] {
    const out: Piece[] = [];
    for (let i = 0; i < count; i++) {
        const side = i % 2 === 0 ? -1 : 1;
        const speed = 900 + rnd() * 700;
        const a = (65 + rnd() * 20) * Math.PI / 180; // 65-85 degrees above horizontal
        out.push({
            x: side * (W / 2 - 10), y: -H / 2 + 40,
            vx: -side * Math.cos(a) * speed, vy: Math.sin(a) * speed,
            angle: rnd() * Math.PI, spin: (rnd() - 0.5) * 14,
            w: 10 + rnd() * 10, h: 6 + rnd() * 8,
            color: Math.floor(rnd() * colors),
            age: 0, life: 2.6 + rnd() * 1.4,
        });
    }
    return out;
}

/** Advance every piece by dt seconds; returns the pieces still alive and on screen. */
export function step(pieces: Piece[], dt: number, H: number): Piece[] {
    for (const p of pieces) {
        p.vy -= GRAVITY * dt;
        if (p.vy < -260) p.vy = -260; // terminal velocity: paper drifts, it doesn't drop
        p.vx *= Math.exp(-DRAG * dt);
        p.x += p.vx * dt + Math.sin(p.age * 6 + p.angle) * 40 * dt; // flutter
        p.y += p.vy * dt;
        p.angle += p.spin * dt;
        p.age += dt;
    }
    return pieces.filter((p) => p.age < p.life && p.y > -H / 2 - 40);
}

/** Opacity 0-255: solid, fading out over the last half second of life. */
export function alpha(p: Piece): number {
    return Math.round(255 * Math.max(0, Math.min(1, (p.life - p.age) / 0.5)));
}

/** Four corners of the rotated rectangle, for drawing it as a filled quad. */
export function corners(p: Piece): [number, number][] {
    const c = Math.cos(p.angle);
    const s = Math.sin(p.angle);
    // squash width by a turning factor so pieces seem to tumble in 3D
    const w = (p.w / 2) * Math.abs(Math.cos(p.age * 5 + p.angle));
    const h = p.h / 2;
    return [[-w, -h], [w, -h], [w, h], [-w, h]].map(([dx, dy]) =>
        [p.x + dx * c - dy * s, p.y + dx * s + dy * c] as [number, number]);
}
