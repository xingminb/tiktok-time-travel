/**
 * Pan/zoom of a photo inside a fixed viewport. Pure math, no engine code.
 *
 * Coordinates are viewport-local, origin at the viewport CENTER, y up (as in Cocos UI).
 * The photo is drawn centered at (x, y) with its natural size multiplied by `scale`.
 * Normalized image coords (u, v) use a TOP-LEFT origin, as in the level files.
 */
export class PhotoViewport {
    readonly viewW: number;
    readonly viewH: number;
    readonly imgW: number;
    readonly imgH: number;
    readonly minScale: number;
    readonly maxScale: number;
    scale: number;
    x = 0;
    y = 0;

    constructor(viewW: number, viewH: number, imgW: number, imgH: number, maxZoom = 4) {
        this.viewW = viewW;
        this.viewH = viewH;
        this.imgW = imgW;
        this.imgH = imgH;
        this.minScale = Math.min(viewW / imgW, viewH / imgH); // whole photo visible
        this.maxScale = this.minScale * maxZoom;
        this.scale = this.minScale;
    }

    get zoom(): number {
        return this.scale / this.minScale;
    }

    reset(): void {
        this.scale = this.minScale;
        this.x = 0;
        this.y = 0;
    }

    /** Keep the photo covering the viewport where it is larger, centered where it is smaller. */
    clamp(): void {
        const w = this.imgW * this.scale;
        const h = this.imgH * this.scale;
        const mx = Math.max(0, (w - this.viewW) / 2);
        const my = Math.max(0, (h - this.viewH) / 2);
        this.x = Math.min(mx, Math.max(-mx, this.x));
        this.y = Math.min(my, Math.max(-my, this.y));
    }

    pan(dx: number, dy: number): void {
        this.x += dx;
        this.y += dy;
        this.clamp();
    }

    /** Zoom by `factor`, keeping the photo point under (px, py) fixed on screen. */
    zoomAt(px: number, py: number, factor: number): void {
        const next = Math.min(this.maxScale, Math.max(this.minScale, this.scale * factor));
        const ix = (px - this.x) / this.scale;
        const iy = (py - this.y) / this.scale;
        this.scale = next;
        this.x = px - ix * next;
        this.y = py - iy * next;
        this.clamp();
    }

    /** Viewport point -> normalized image coords (top-left origin); may fall outside 0-1. */
    toUV(px: number, py: number): { u: number; v: number } {
        const lx = (px - this.x) / this.scale;
        const ly = (py - this.y) / this.scale;
        return { u: lx / this.imgW + 0.5, v: 0.5 - ly / this.imgH };
    }

    /** Normalized image coords -> photo-local point (origin at photo center, y up, unscaled). */
    static uvToLocal(u: number, v: number, imgW: number, imgH: number): { x: number; y: number } {
        return { x: (u - 0.5) * imgW, y: (0.5 - v) * imgH };
    }
}
