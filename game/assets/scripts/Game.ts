import {
    _decorator, AudioClip, AudioSource, Color, Component, EventMouse, EventTouch, Graphics, HorizontalTextAlignment,
    ImageAsset, JsonAsset, Label, input, Input, Layers, Mask, Node, profiler, resources, RichText, Sprite, SpriteFrame, sys, tween, UIOpacity, UITransform, Vec2, Vec3,
} from 'cc';
import { alpha, burst, corners, Piece, step } from './core/confetti';
import { endingRichText } from './core/ending';
import { completedLevels, gridLayout, localToUV, thumbPath } from './core/gallery';
import { hitObject } from './core/hitTest';
import { GameSession, TapResult } from './core/session';
import { PhotoViewport } from './core/viewport';
import { Progress } from './core/progress';
import { Level, LevelObject, Manifest, ManifestLevel, playlist, text } from './core/types';

const { ccclass, property } = _decorator;

// ---------------------------------------------------------------------------------------------
// Look & copy
// ---------------------------------------------------------------------------------------------

const C = {
    paper: hex('#f3ede2'), ink: hex('#1f1b16'), muted: hex('#7a7165'), card: hex('#fffaf1'),
    accent: hex('#c2410c'), good: hex('#16a34a'), bad: hex('#dc2626'), hint: hex('#f59e0b'),
    dim: new Color(0, 0, 0, 150), photoBg: hex('#2a2622'), white: hex('#ffffff'),
};

/** Confetti colours. */
const CONFETTI = [C.accent, C.hint, C.good, hex('#3b82f6'), hex('#ec4899'), C.white];

/** Legal name of the developer and publisher, shown on the start splash and at the end. */
export const PUBLISHER = 'INTELLISPEECH INC';

/** Player-facing languages; the bottom-right button cycles through them. Default: English. */
const LANGS = ['en', 'es'];

const STR: Record<string, Record<string, string>> = {
    en: {
        level: 'Level', found: 'Found', hint: 'Hint', musicOn: '♪ On', musicOff: '♪ Off', next: 'Next level', retry: 'Try again',
        won: 'You found them all!', lost: 'Out of hearts', replay: 'Play again', done: 'All levels done!',
        noLevels: 'No levels found.\nRun the pipeline export into\nassets/resources/levels', already: 'Already found',
        trap: 'That one really existed back then!', miss: 'Nothing out of place there',
        stars: 'Total stars', intro: 'Find {n} things that don\'t belong', left: '{n} left',
        langName: 'Español', continue: 'Continue ›', skip: 'Skip ›', watchAgain: 'Watch again',
        album: 'Album', albumTitle: 'Completed scenes', back: '‹ Back',
        albumEmpty: 'Finish a level and it will appear here.', tapCircle: 'Tap a circle to read about it',
        gameName: 'Time Travel', creditBy: 'Developed and published by',
    },
    es: {
        level: 'Nivel', found: 'Encontrados', hint: 'Pista', musicOn: '♪ Sí', musicOff: '♪ No', next: 'Siguiente nivel',
        retry: 'Reintentar', won: '¡Los encontraste todos!', lost: 'Sin corazones', replay: 'Jugar de nuevo',
        done: '¡Todos los niveles superados!',
        noLevels: 'No hay niveles.\nExporta los niveles a\nassets/resources/levels', already: 'Ya encontrado',
        trap: '¡Eso sí existía en aquella época!', miss: 'Ahí no hay nada fuera de lugar',
        stars: 'Estrellas', intro: 'Encuentra {n} cosas fuera de su época', left: 'quedan {n}',
        langName: 'English', continue: 'Continuar ›', skip: 'Saltar ›', watchAgain: 'Ver de nuevo',
        album: 'Álbum', albumTitle: 'Escenas completadas', back: '‹ Volver',
        albumEmpty: 'Completa un nivel y aparecerá aquí.', tapCircle: 'Toca un círculo para saber más',
        gameName: 'Time Travel', creditBy: 'Desarrollado y publicado por',
    },
};

const TOP = 150; // top bar height
const BOTTOM = 250; // bottom bar height
const TAP_SLOP = 14; // px of movement before a touch counts as a drag

function touchId(e: EventTouch): number {
    return e.getID() ?? 0;
}

function shuffle<T>(a: T[]): T[] {
    const out = [...a];
    for (let i = out.length - 1; i > 0; i--) {
        const j = Math.floor(Math.random() * (i + 1));
        [out[i], out[j]] = [out[j], out[i]];
    }
    return out;
}

/** Circle around an object, in the image node's local coords (origin at the centre, y up). */
function circleOf(level: Level, o: LevelObject) {
    const { width: iw, height: ih } = level.image;
    const [x, y, w, h] = o.box;
    const c = PhotoViewport.uvToLocal(x + w / 2, y + h / 2, iw, ih);
    return { x: c.x, y: c.y, r: Math.max(w * iw, h * ih) / 2 + 18 };
}

function hex(h: string): Color {
    return new Color().fromHEX(h);
}

/** Every node made in code must be on the UI_2D layer to be seen by the Canvas camera. */
function mk(name: string, parent: Node, w = 0, h = 0, x = 0, y = 0): Node {
    const n = new Node(name);
    n.layer = Layers.Enum.UI_2D;
    n.addComponent(UITransform).setContentSize(w, h);
    n.setPosition(x, y);
    parent.addChild(n);
    return n;
}

function fillRect(n: Node, color: Color, radius = 0): Graphics {
    const ui = n.getComponent(UITransform)!;
    const g = n.getComponent(Graphics) ?? n.addComponent(Graphics);
    g.clear();
    g.fillColor = color;
    g.roundRect(-ui.width / 2, -ui.height / 2, ui.width, ui.height, radius);
    g.fill();
    return g;
}

function mkLabel(parent: Node, s: string, size: number, color: Color, w = 0, x = 0, y = 0,
    align: 'left' | 'center' | 'right' = 'center'): Label {
    const n = mk('label', parent, w, size * 1.4, x, y);
    const l = n.addComponent(Label);
    l.string = s;
    l.fontSize = size;
    l.lineHeight = size * 1.3;
    l.color = color;
    l.horizontalAlign = align === 'left' ? Label.HorizontalAlign.LEFT
        : align === 'right' ? Label.HorizontalAlign.RIGHT : Label.HorizontalAlign.CENTER;
    l.verticalAlign = Label.VerticalAlign.CENTER;
    if (w > 0) {
        l.overflow = Label.Overflow.RESIZE_HEIGHT;
        l.enableWrapText = true;
    }
    return l;
}

function mkButton(parent: Node, s: string, w: number, h: number, x: number, y: number,
    bg: Color, fg: Color, onClick: () => void): Label {
    const n = mk('button', parent, w, h, x, y);
    fillRect(n, bg, h / 2);
    const l = mkLabel(n, s, Math.round(h * 0.42), fg);
    l.isBold = true;
    n.on(Node.EventType.TOUCH_END, (e: EventTouch) => {
        e.propagationStopped = true;
        onClick();
    });
    n.on(Node.EventType.TOUCH_START, (e: EventTouch) => { e.propagationStopped = true; });
    return l;
}

// ---------------------------------------------------------------------------------------------
// Game
// ---------------------------------------------------------------------------------------------

/**
 * Attach to the Canvas node of an otherwise empty scene. Builds the whole UI in code and loads
 * levels from assets/resources/levels (written by `python -m ttt export --cocos ...`).
 */
@ccclass('Game')
export class Game extends Component {
    @property({ tooltip: 'Hearts per level' }) hearts = 3;
    @property({ tooltip: 'Hints per level' }) hints = 3;
    @property({ tooltip: 'Maximum zoom, as a multiple of the fitted size' }) maxZoom = 4;
    @property({ tooltip: 'resources path of the level manifest' }) manifestPath = 'levels/manifest';
    @property({ tooltip: 'Show the engine FPS / draw-call panel' }) showStats = false;
    @property({ tooltip: 'resources folder holding <era>/ music tracks' }) musicPath = 'music';
    @property({ tooltip: 'Background music volume, 0-1', range: [0, 1, 0.05], slide: true }) musicVolume = 0.45;

    private W = 720;
    private H = 1280;
    private lang = 'en';
    private progress!: Progress;
    private levels: ManifestLevel[] = [];
    private index = 0;

    private session: GameSession | null = null;
    private level: Level | null = null;
    private vp: PhotoViewport | null = null;

    // nodes
    private viewport!: Node;
    private photo: Node | null = null;
    private markers: Graphics | null = null;
    private overlay: Node | null = null;
    private titleLabel!: Label;
    private levelLabel!: Label;
    private heartsLabel!: Label;
    private countLabel!: Label;
    private listLabel!: Label;
    private hintLabel!: Label;
    private langLabel!: Label;
    private musicLabel!: Label;
    private albumLabel!: Label;

    // completed-scenes album
    private gallery: Node | null = null;
    private galleryContent: Node | null = null;
    private galleryAreaH = 0;
    private galleryScroll = 0;
    private galleryMax = 0;
    private galleryMoved = 0;
    private viewer: Node | null = null;
    private levelCache = new Map<string, Level>();

    // sound effects, confetti, ending
    private sfxSource!: AudioSource;
    private sfxClips = new Map<string, AudioClip>();
    private confettiPieces: Piece[] = [];
    private confettiGfx: Graphics | null = null;
    private ending: Node | null = null;
    private endingText: Node | null = null;
    private endingTop = 0;
    private endingFast = false;
    private endingDone = false;

    // background music
    private audio!: AudioSource;
    private musicOn = true;
    private musicEra = '';
    private tracks: AudioClip[] = [];
    private track = -1;
    private toastNode: Node | null = null;

    // input
    private touches = new Map<number, Vec2>();
    private moved = 0;
    private pinchDist = 0;
    private pinched = false;

    onLoad() {
        const ui = this.node.getComponent(UITransform)!;
        this.W = ui.width;
        this.H = ui.height;
        if (this.showStats) profiler.showStats();
        else profiler.hideStats();
        this.progress = new Progress(sys.localStorage);
        const saved = this.progress.data.lang;
        this.lang = saved && LANGS.includes(saved) ? saved : 'en';
        this.musicOn = this.progress.data.music !== false;
        this.buildChrome();
        this.setupAudio();
        this.loadManifest();
        this.showCredit();
    }

    private t(key: string, n?: number): string {
        const s = STR[this.lang]?.[key] ?? STR.en[key] ?? key;
        return n === undefined ? s : s.replace('{n}', String(n));
    }

    // -- static layout -----------------------------------------------------------------------

    /** Publisher credit over the whole screen for a moment at start-up, then it fades away. */
    private showCredit() {
        const { W, H } = this;
        const n = mk('credit', this.node, W, H);
        fillRect(n, C.paper);
        // swallow taps while it is visible so nothing underneath reacts
        n.on(Node.EventType.TOUCH_START, (e: EventTouch) => { e.propagationStopped = true; });
        mkLabel(n, this.t('gameName'), 64, C.ink, W - 80, 0, 70).isBold = true;
        mkLabel(n, this.t('creditBy'), 26, C.muted, W - 80, 0, -20);
        mkLabel(n, PUBLISHER, 36, C.ink, W - 80, 0, -66).isBold = true;
        const op = n.addComponent(UIOpacity);
        tween(op).delay(2).to(0.6, { opacity: 0 }).call(() => n.destroy()).start();
        // keep it on top while the first level builds its nodes underneath
        this.scheduleOnce(() => { if (n.isValid) n.setSiblingIndex(this.node.children.length - 1); }, 0);
        this.scheduleOnce(() => { if (n.isValid) n.setSiblingIndex(this.node.children.length - 1); }, 0.5);
    }


    private buildChrome() {
        const { W, H } = this;
        const bg = mk('background', this.node, W, H);
        fillRect(bg, C.paper);

        const vh = H - TOP - BOTTOM;
        this.viewport = mk('viewport', this.node, W, vh, 0, (BOTTOM - TOP) / 2);
        const mask = this.viewport.addComponent(Mask);
        mask.type = Mask.Type.GRAPHICS_RECT;
        const vbg = mk('viewport-bg', this.viewport, W, vh);
        fillRect(vbg, C.photoBg);
        this.bindInput();

        // top bar
        const top = H / 2 - TOP / 2;
        this.levelLabel = mkLabel(this.node, '', 24, C.muted, W - 260, -W / 2 + 30 + (W - 260) / 2, top + 30, 'left');
        this.titleLabel = mkLabel(this.node, '', 34, C.ink, W - 260, -W / 2 + 30 + (W - 260) / 2, top - 14, 'left');
        this.titleLabel.isBold = true;
        this.heartsLabel = mkLabel(this.node, '', 38, C.bad, 200, W / 2 - 130, top + 26, 'right');
        this.countLabel = mkLabel(this.node, '', 26, C.ink, 200, W / 2 - 130, top - 22, 'right');

        // bottom bar
        const bottom = -H / 2 + BOTTOM / 2;
        this.listLabel = mkLabel(this.node, '', 24, C.ink, W - 60, 0, bottom + 62);
        // four buttons: hint 170, album 150, music 130, language 150 wide, evenly spaced
        this.hintLabel = mkButton(this.node, '', 170, 72, -W / 2 + 109, bottom - 50, C.hint, C.ink, () => this.useHint());
        this.albumLabel = mkButton(this.node, this.t('album'), 150, 72, -W / 2 + 293, bottom - 50, C.card, C.ink,
            () => this.openGallery());
        this.musicLabel = mkButton(this.node, this.musicText(), 130, 72, W / 2 - 263, bottom - 50, C.card, C.ink,
            () => this.toggleMusic());
        this.langLabel = mkButton(this.node, this.t('langName'), 150, 72, W / 2 - 99, bottom - 50, C.card, C.ink,
            () => this.toggleLang());
    }

    private bindInput() {
        const v = this.viewport;
        v.on(Node.EventType.TOUCH_START, (e: EventTouch) => {
            this.touches.set(touchId(e), this.local(e.getUILocation()));
            if (this.touches.size === 1) {
                this.moved = 0;
                this.pinched = false;
            }
            this.pinchDist = 0;
        });
        v.on(Node.EventType.TOUCH_MOVE, (e: EventTouch) => this.onTouchMove(e));
        const end = (e: EventTouch, cancelled: boolean) => {
            const p = this.local(e.getUILocation());
            const wasSingle = this.touches.size === 1;
            this.touches.delete(touchId(e));
            this.pinchDist = 0;
            if (!cancelled && wasSingle && !this.pinched && this.moved < TAP_SLOP) this.onTap(p);
        };
        v.on(Node.EventType.TOUCH_END, (e: EventTouch) => end(e, false));
        v.on(Node.EventType.TOUCH_CANCEL, (e: EventTouch) => end(e, true));
        v.on(Node.EventType.MOUSE_WHEEL, (e: EventMouse) => {
            if (!this.vp) return;
            const p = this.local(e.getUILocation());
            this.vp.zoomAt(p.x, p.y, e.getScrollY() > 0 ? 1.12 : 1 / 1.12);
            this.applyView();
        });
    }

    private local(ui: Vec2): Vec2 {
        const p = this.viewport.getComponent(UITransform)!.convertToNodeSpaceAR(new Vec3(ui.x, ui.y, 0));
        return new Vec2(p.x, p.y);
    }

    private onTouchMove(e: EventTouch) {
        if (!this.vp) return;
        const p = this.local(e.getUILocation());
        const prev = this.touches.get(touchId(e));
        this.touches.set(touchId(e), p);
        if (this.touches.size >= 2) {
            const [a, b] = [...this.touches.values()];
            const d = Vec2.distance(a, b);
            if (this.pinchDist > 0) {
                this.vp.zoomAt((a.x + b.x) / 2, (a.y + b.y) / 2, d / this.pinchDist);
                this.applyView();
            }
            this.pinchDist = d;
            this.pinched = true;
            return;
        }
        if (prev) {
            const dx = p.x - prev.x;
            const dy = p.y - prev.y;
            this.moved += Math.abs(dx) + Math.abs(dy);
            if (this.moved >= TAP_SLOP) {
                this.vp.pan(dx, dy);
                this.applyView();
            }
        }
    }

    // -- loading -------------------------------------------------------------------------------

    private loadManifest() {
        resources.load(this.manifestPath, JsonAsset, (err, asset) => {
            if (err || !asset?.json) {
                console.error('[Game] manifest', err);
                return this.showMessage(this.t('noLevels'));
            }
            this.levels = playlist(asset.json as Manifest);
            if (!this.levels.length) return this.showMessage(this.t('noLevels'));
            this.startLevel(0); // every launch starts at the first level
        });
    }

    private startLevel(index: number) {
        this.index = index;
        this.closeOverlay();
        const entry = this.levels[index];
        resources.load(entry.path, JsonAsset, (err, asset) => {
            if (err || !asset?.json) {
                console.error('[Game] level', entry.path, err);
                return this.showMessage(`${entry.id}: ${err?.message ?? 'missing'}`);
            }
            const level = asset.json as Level;
            resources.load(level.image.src, ImageAsset, (err2, img) => {
                if (err2 || !img) {
                    console.error('[Game] image', level.image.src, err2);
                    return this.showMessage(`${level.image.src}: ${err2?.message ?? 'missing'}`);
                }
                this.setupLevel(level, SpriteFrame.createWithImage(img));
            });
        });
    }

    private setupLevel(level: Level, frame: SpriteFrame) {
        this.level = level;
        this.session = new GameSession(level, { hearts: this.hearts, hints: this.hints });
        this.photo?.destroy();

        const { width: iw, height: ih } = level.image;
        this.photo = mk('photo', this.viewport, iw, ih);
        const sprite = this.photo.addComponent(Sprite);
        sprite.sizeMode = Sprite.SizeMode.CUSTOM;
        sprite.spriteFrame = frame;
        this.photo.getComponent(UITransform)!.setContentSize(iw, ih);
        this.markers = mk('markers', this.photo, iw, ih).addComponent(Graphics);

        const vt = this.viewport.getComponent(UITransform)!;
        this.vp = new PhotoViewport(vt.width, vt.height, iw, ih, this.maxZoom);
        this.applyView();
        this.refreshHud();
        this.loadMusic(level.era);
    }

    // -- view ----------------------------------------------------------------------------------

    private applyView() {
        if (!this.photo || !this.vp) return;
        this.photo.setPosition(this.vp.x, this.vp.y);
        this.photo.setScale(this.vp.scale, this.vp.scale, 1);
    }

    private fitView() {
        if (!this.vp) return;
        this.vp.reset();
        this.applyView();
    }

    // -- play ----------------------------------------------------------------------------------

    private onTap(p: Vec2) {
        if (!this.session || !this.vp || this.overlay) return;
        const { u, v } = this.vp.toUV(p.x, p.y);
        const r: TapResult = this.session.tap(u, v);
        switch (r.kind) {
            case 'found':
                this.sfx('found');
                this.drawFound(r.object);
                this.toast(text(r.object.name, this.lang), text(r.object.fact, this.lang));
                break;
            case 'already':
                this.toast(this.t('already'), text(r.object.name, this.lang));
                break;
            case 'trap':
                this.sfx('wrong');
                this.missMark(p);
                this.toast(this.t('trap'), text(r.object.name, this.lang));
                break;
            case 'miss':
                this.sfx('wrong');
                this.missMark(p);
                this.toast(this.t('miss'));
                break;
            default:
                return;
        }
        this.refreshHud();
        if (this.session.status === 'won') this.scheduleOnce(() => this.finish(true), 0.8);
        if (this.session.status === 'lost') this.scheduleOnce(() => this.finish(false), 0.6);
    }

    private objectCircle(o: LevelObject) {
        return circleOf(this.level!, o);
    }

    private drawFound(o: LevelObject) {
        const g = this.markers!;
        const { x, y, r } = this.objectCircle(o);
        g.lineWidth = 12;
        g.strokeColor = C.good;
        g.circle(x, y, r);
        g.stroke();
    }

    private missMark(p: Vec2) {
        const n = mk('miss', this.viewport, 60, 60, p.x, p.y);
        const g = n.addComponent(Graphics);
        g.lineWidth = 8;
        g.strokeColor = C.bad;
        g.moveTo(-22, -22); g.lineTo(22, 22);
        g.moveTo(-22, 22); g.lineTo(22, -22);
        g.stroke();
        const op = n.addComponent(UIOpacity);
        tween(op).delay(0.5).to(0.4, { opacity: 0 }).call(() => n.destroy()).start();
        const hp = this.heartsLabel.node;
        const base = hp.position.clone();
        tween(hp).to(0.05, { position: new Vec3(base.x + 10, base.y, 0) })
            .to(0.05, { position: new Vec3(base.x - 10, base.y, 0) })
            .to(0.05, { position: base }).start();
    }

    private useHint() {
        if (!this.session || !this.level) return;
        const o = this.session.hint();
        if (!o) return;
        this.fitView();
        const { width: iw } = this.level.image;
        const c = this.objectCircle(o);
        // A loose ring around the area, not the exact spot.
        const r = Math.max(c.r * 2.2, iw * 0.14);
        const jitter = r * 0.35;
        const n = mk('hint', this.photo!, r * 2, r * 2,
            c.x + (Math.random() - 0.5) * jitter, c.y + (Math.random() - 0.5) * jitter);
        const g = n.addComponent(Graphics);
        g.lineWidth = 14;
        g.strokeColor = C.hint;
        g.circle(0, 0, r);
        g.stroke();
        const op = n.addComponent(UIOpacity);
        tween(n).to(0.4, { scale: new Vec3(1.12, 1.12, 1) }).to(0.4, { scale: new Vec3(1, 1, 1) })
            .union().repeat(3).start();
        tween(op).delay(2.2).to(0.4, { opacity: 0 }).call(() => n.destroy()).start();
        this.refreshHud();
    }

    private finish(won: boolean) {
        if (!this.session || !this.level) return;
        if (won) this.progress.complete(this.level.id, this.session.stars());
        const last = this.index >= this.levels.length - 1;
        const card = this.openOverlay(won ? (last ? this.t('done') : this.t('won')) : this.t('lost'));
        if (won) {
            this.sfx('cheer');
            this.confetti(140);
            const s = this.session.stars();
            mkLabel(card, '★'.repeat(s) + '☆'.repeat(3 - s), 72, C.hint, 0, 0, 40);
            mkLabel(card, `${this.t('stars')}: ${this.progress.totalStars()}`, 26, C.muted, 0, 0, -30);
            if (!last) mkButton(card, this.t('next'), 300, 84, 0, -110, C.accent, C.white, () => this.startLevel(this.index + 1));
            // after the last level: the closing scroll, never straight back to level 1
            else mkButton(card, this.t('continue'), 300, 84, 0, -110, C.accent, C.white, () => this.playEnding());
        } else {
            mkButton(card, this.t('retry'), 300, 84, 0, -60, C.accent, C.white, () => this.startLevel(this.index));
        }
    }

    // -- completed-scenes album -------------------------------------------------------------------

    /** Full-screen grid of every completed level, each with all its objects circled. */
    private openGallery() {
        this.closeGallery();
        const { W, H } = this;
        const head = 130;
        const g = mk('gallery', this.node, W, H);
        fillRect(g, C.paper);
        g.on(Node.EventType.TOUCH_START, (e: EventTouch) => { e.propagationStopped = true; });
        this.gallery = g;

        const done = completedLevels(this.levels, this.progress.data.stars);
        if (done.length) {
            const areaH = H - head;
            const area = mk('gallery-area', g, W, areaH, 0, -head / 2);
            area.addComponent(Mask).type = Mask.Type.GRAPHICS_RECT;
            const L = gridLayout(done.length, 3, W, 20, 4 / 3, 44);
            const content = mk('gallery-content', area, 0, 0, 0, areaH / 2);
            this.galleryContent = content;
            this.galleryAreaH = areaH;
            this.galleryScroll = 0;
            this.galleryMax = Math.max(0, L.height - areaH);

            // Drag (or mouse wheel) to scroll; a touch that barely moved is a tap on a thumbnail.
            area.on(Node.EventType.TOUCH_START, () => { this.galleryMoved = 0; });
            area.on(Node.EventType.TOUCH_MOVE, (e: EventTouch) => {
                const d = e.getUIDelta();
                this.galleryMoved += Math.abs(d.x) + Math.abs(d.y);
                if (this.galleryMoved >= TAP_SLOP) this.scrollGallery(d.y);
            });
            area.on(Node.EventType.MOUSE_WHEEL, (e: EventMouse) => this.scrollGallery(-e.getScrollY() * 0.5));

            done.forEach(({ level: entry, index }, i) => {
                const c = L.cells[i];
                const cell = mk('thumb', content, L.cellW, L.cellH, c.x, -c.y);
                fillRect(cell, C.photoBg, 10);
                const s = this.progress.data.stars[entry.id] ?? 0;
                mkLabel(cell, '★'.repeat(s) + '☆'.repeat(3 - s), 24, C.hint, L.cellW - 16, 0, -L.cellH / 2 + 22, 'right');
                const title = mkLabel(content, `${index + 1}. ${text(entry.title, this.lang)}`, 20, C.ink,
                    L.cellW, c.x, -c.y - L.cellH / 2 - 22);
                title.overflow = Label.Overflow.SHRINK;
                title.node.getComponent(UITransform)!.setContentSize(L.cellW, 30);
                cell.on(Node.EventType.TOUCH_END, () => {
                    if (this.galleryMoved < TAP_SLOP) this.openViewer(index);
                });
                this.loadLevelJson(entry.path, (level) => {
                    if (!level || !cell.isValid) return;
                    const show = (f: SpriteFrame | null) => {
                        if (!f || !cell.isValid) return;
                        this.photoWithCircles(cell, level, f, L.cellW, L.cellH, 3).setSiblingIndex(0);
                    };
                    // Small thumbnail if the export made one, else the full image.
                    this.loadFrame(thumbPath(level.image.src), (f) => (f ? show(f) : this.loadFrame(level.image.src, show)));
                });
            });
        } else {
            mkLabel(g, this.t('albumEmpty'), 30, C.muted, W - 120, 0, 0);
        }

        // header last, so it stays above the scrolled thumbnails
        const hy = H / 2 - head / 2;
        const bar = mk('gallery-head', g, W, head, 0, hy);
        fillRect(bar, C.paper);
        mkLabel(g, this.t('albumTitle'), 36, C.ink, W - 260, -W / 2 + 30 + (W - 260) / 2, hy, 'left').isBold = true;
        mkButton(g, this.t('back'), 170, 68, W / 2 - 115, hy, C.card, C.ink, () => this.closeGallery());
    }

    private scrollGallery(dy: number) {
        if (!this.galleryContent) return;
        this.galleryScroll = Math.min(this.galleryMax, Math.max(0, this.galleryScroll + dy));
        this.galleryContent.setPosition(0, this.galleryAreaH / 2 + this.galleryScroll);
    }

    private closeGallery() {
        this.gallery?.destroy();
        this.gallery = null;
        this.galleryContent = null;
        this.viewer = null;
    }

    /** One completed level, full screen, with every object circled; tap a circle to read its fact. */
    private openViewer(index: number) {
        const entry = this.levels[index];
        this.loadLevelJson(entry.path, (level) => {
            if (!level) return;
            this.loadFrame(level.image.src, (frame) => {
                if (!frame || !this.gallery?.isValid) return;
                this.viewer?.destroy();
                const { W, H } = this;
                const head = 130;
                const foot = 190;
                const v = mk('viewer', this.gallery, W, H);
                fillRect(v, C.photoBg);
                v.on(Node.EventType.TOUCH_START, (e: EventTouch) => { e.propagationStopped = true; });
                this.viewer = v;

                const areaH = H - head - foot;
                const area = mk('viewer-area', v, W, areaH, 0, (foot - head) / 2);
                const photo = this.photoWithCircles(area, level, frame, W - 24, areaH - 16, 5);
                const { width: iw, height: ih } = level.image;
                photo.on(Node.EventType.TOUCH_END, (e: EventTouch) => {
                    const ui = e.getUILocation();
                    const p = photo.getComponent(UITransform)!.convertToNodeSpaceAR(new Vec3(ui.x, ui.y, 0));
                    const { u, v: vv } = localToUV(p.x, p.y, iw, ih);
                    const o = hitObject(level.objects, u, vv, iw / ih);
                    if (o) this.toast(text(o.name, this.lang), text(o.fact, this.lang));
                });

                const hy = H / 2 - head / 2;
                mkLabel(v, `${this.t('level')} ${index + 1} · ${level.year}`, 22, hex('#bdb5a8'), W - 260,
                    -W / 2 + 30 + (W - 260) / 2, hy + 24, 'left');
                mkLabel(v, text(level.title, this.lang), 32, C.white, W - 260, -W / 2 + 30 + (W - 260) / 2, hy - 16,
                    'left').isBold = true;
                mkButton(v, this.t('back'), 170, 68, W / 2 - 115, hy, C.card, C.ink, () => {
                    v.destroy();
                    this.viewer = null;
                });
                const fy = -H / 2 + foot / 2;
                mkLabel(v, this.t('tapCircle'), 22, hex('#bdb5a8'), W - 60, 0, fy + 50);
                mkButton(v, this.t('replay'), 300, 80, 0, fy - 20, C.accent, C.white, () => {
                    this.closeGallery();
                    this.startLevel(index);
                });
            });
        });
    }

    /** The level's photo fitted into boxW x boxH of `parent`, with a green circle on every object. */
    private photoWithCircles(parent: Node, level: Level, frame: SpriteFrame, boxW: number, boxH: number,
        linePx: number): Node {
        const { width: iw, height: ih } = level.image;
        const s = Math.min(boxW / iw, boxH / ih);
        const n = mk('photo', parent, iw, ih);
        const sprite = n.addComponent(Sprite);
        sprite.sizeMode = Sprite.SizeMode.CUSTOM;
        sprite.spriteFrame = frame;
        n.getComponent(UITransform)!.setContentSize(iw, ih);
        n.setScale(s, s, 1);
        const g = mk('circles', n, iw, ih).addComponent(Graphics);
        g.lineWidth = linePx / s;
        g.strokeColor = C.good;
        for (const o of level.objects) {
            const c = circleOf(level, o);
            g.circle(c.x, c.y, c.r);
        }
        g.stroke();
        return n;
    }

    private loadLevelJson(path: string, done: (level: Level | null) => void) {
        const cached = this.levelCache.get(path);
        if (cached) return done(cached);
        resources.load(path, JsonAsset, (err, asset) => {
            if (err || !asset?.json) {
                console.error('[Game] level', path, err);
                return done(null);
            }
            const level = asset.json as Level;
            this.levelCache.set(path, level);
            done(level);
        });
    }

    private loadFrame(src: string, done: (frame: SpriteFrame | null) => void) {
        resources.load(src, ImageAsset, (err, img) => done(err || !img ? null : SpriteFrame.createWithImage(img)));
    }

    // -- background music ------------------------------------------------------------------------

    private setupAudio() {
        this.audio = this.node.addComponent(AudioSource);
        this.audio.playOnAwake = false;
        this.audio.loop = false;
        this.audio.volume = this.musicVolume;
        this.node.on(AudioSource.EventType.ENDED, () => this.nextTrack());
        // Browsers block sound until the player touches the page: start on the first touch.
        input.once(Input.EventType.TOUCH_END, () => this.resumeMusic());

        // Effects get their own node: an AudioSource reports ENDED on its node, which would skip a track.
        this.sfxSource = mk('sfx', this.node).addComponent(AudioSource);
        this.sfxSource.playOnAwake = false;
        for (const name of ['found', 'wrong', 'cheer']) {
            resources.load(`sfx/${name}`, AudioClip, (err, clip) => {
                if (err || !clip) console.warn('[Game] no sound effect', name, err ?? '');
                else this.sfxClips.set(name, clip);
            });
        }
    }

    /** Play a sound effect from resources/sfx (made by `python -m ttt sfx`). The ♪ button mutes these too. */
    private sfx(name: string) {
        const clip = this.sfxClips.get(name);
        if (!clip || !this.musicOn) return;
        this.sfxSource.playOneShot(clip, 1);
        if (name === 'cheer') { // let the crowd be heard over the music, then bring the music back
            this.audio.volume = this.musicVolume * 0.3;
            this.unschedule(this.restoreMusicVolume);
            this.scheduleOnce(this.restoreMusicVolume, clip.getDuration() || 3.6);
        }
    }

    private restoreMusicVolume = () => {
        this.audio.volume = this.musicVolume;
    };

    // -- confetti & ending -------------------------------------------------------------------------

    private confetti(count: number) {
        if (!this.confettiGfx?.isValid) {
            this.confettiGfx = mk('confetti', this.node, this.W, this.H).addComponent(Graphics);
        }
        this.confettiGfx.node.setSiblingIndex(this.node.children.length - 1); // above cards and the ending
        this.confettiPieces.push(...burst(count, this.W, this.H, CONFETTI.length));
    }

    update(dt: number) {
        if (this.confettiGfx?.isValid) {
            const g = this.confettiGfx;
            this.confettiPieces = step(this.confettiPieces, Math.min(dt, 0.05), this.H);
            g.clear();
            for (const p of this.confettiPieces) {
                const c = CONFETTI[p.color];
                g.fillColor = new Color(c.r, c.g, c.b, alpha(p));
                const q = corners(p);
                g.moveTo(q[0][0], q[0][1]);
                for (let i = 1; i < 4; i++) g.lineTo(q[i][0], q[i][1]);
                g.close();
                g.fill();
            }
        }
        if (this.endingText?.isValid && !this.endingDone) {
            // Scroll up until "The End" sits just above the middle; hold the screen to speed up.
            const h = this.endingText.getComponent(UITransform)!.height;
            if (h <= 0) return; // RichText not laid out yet
            const stopAt = h + 40; // top of the text when its last line is just above the centre
            this.endingTop = Math.min(stopAt, this.endingTop + dt * (this.endingFast ? 420 : 80));
            this.endingText.setPosition(0, this.endingTop);
            if (this.endingTop >= stopAt) this.finishEnding();
        }
    }

    /** After the last level: a slow scroll from the 1940s to today, then "The End". */
    private playEnding() {
        this.closeOverlay();
        this.closeGallery();
        this.ending?.destroy();
        const { W, H } = this;
        const e = mk('ending', this.node, W, H);
        e.addComponent(Mask).type = Mask.Type.GRAPHICS_RECT;
        fillRect(mk('ending-bg', e, W, H), C.ink);
        e.on(Node.EventType.TOUCH_START, (ev: EventTouch) => { ev.propagationStopped = true; this.endingFast = true; });
        e.on(Node.EventType.TOUCH_END, () => { this.endingFast = false; });
        e.on(Node.EventType.TOUCH_CANCEL, () => { this.endingFast = false; });
        this.ending = e;

        const t = mk('ending-text', e, W - 100, 0);
        t.getComponent(UITransform)!.setAnchorPoint(0.5, 1); // position = top edge of the text
        const rt = t.addComponent(RichText);
        rt.maxWidth = W - 100;
        rt.fontSize = 30;
        rt.lineHeight = 46;
        rt.horizontalAlign = HorizontalTextAlignment.CENTER;
        rt.string = `<color=#f3ede2>${endingRichText(this.lang)}</color>`;
        this.endingText = t;
        this.endingTop = -H / 2 - 20; // starts just below the screen
        this.endingFast = false;
        this.endingDone = false;

        mkButton(e, this.t('skip'), 150, 60, W / 2 - 100, H / 2 - 60, new Color(255, 255, 255, 40), C.white, () => {
            this.endingTop = Number.MAX_VALUE; // update() clamps it to the end position
        });
        this.confetti(160);
    }

    private finishEnding() {
        if (!this.ending?.isValid) return;
        this.endingDone = true;
        const y = -this.H / 2 + 150;
        mkButton(this.ending, this.t('album'), 240, 80, -140, y, C.card, C.ink, () => {
            this.closeEnding();
            this.openGallery();
        });
        mkButton(this.ending, this.t('watchAgain'), 240, 80, 140, y, C.accent, C.white, () => this.playEnding());
        this.confetti(100);
    }

    private closeEnding() {
        this.ending?.destroy();
        this.ending = null;
        this.endingText = null;
    }

    /** Load the era's tracks (resources/music/<era>/, from `python -m ttt music`); no folder = silence. */
    private loadMusic(era: string) {
        if (era === this.musicEra) return;
        this.musicEra = era;
        resources.loadDir(`${this.musicPath}/${era}`, AudioClip, (err, clips) => {
            if (era !== this.musicEra) return; // the player moved on to another era meanwhile
            if (err || !clips?.length) {
                console.warn('[Game] no music for', era, err ?? '');
                this.tracks = [];
                this.audio.stop();
                return;
            }
            this.tracks = shuffle(clips);
            this.track = -1;
            this.nextTrack();
        });
    }

    private nextTrack() {
        if (!this.tracks.length) return;
        this.track = (this.track + 1) % this.tracks.length;
        this.audio.stop();
        this.audio.clip = this.tracks[this.track];
        if (this.musicOn) this.audio.play();
    }

    private resumeMusic() {
        if (!this.musicOn || !this.tracks.length || this.audio.playing) return;
        if (!this.audio.clip) this.nextTrack();
        else this.audio.play();
    }

    private toggleMusic() {
        this.musicOn = !this.musicOn;
        this.progress.data.music = this.musicOn;
        this.progress.save();
        if (this.musicOn) this.resumeMusic();
        else this.audio.pause();
        this.musicLabel.string = this.musicText();
    }

    private musicText(): string {
        return this.t(this.musicOn ? 'musicOn' : 'musicOff');
    }

    // -- HUD, overlays, toasts -------------------------------------------------------------------

    private refreshHud() {
        const s = this.session;
        const lv = this.level;
        if (!s || !lv) return;
        this.levelLabel.string = `${this.t('level')} ${this.index + 1}/${this.levels.length} · ${lv.year}`;
        this.titleLabel.string = text(lv.title, this.lang);
        this.heartsLabel.string = '♥'.repeat(s.hearts) + '♡'.repeat(s.opts.hearts - s.hearts);
        this.countLabel.string = `${this.t('found')} ${s.found.size}/${s.total}`;
        const names = lv.objects.filter((o) => s.found.has(o.id)).map((o) => text(o.name, this.lang));
        const left = s.total - names.length;
        this.listLabel.string = !names.length ? this.t('intro', s.total)
            : names.join('  ·  ') + (left ? `   (${this.t('left', left)})` : '');
        this.hintLabel.string = `${this.t('hint')} (${s.hintsLeft})`;
    }

    private toggleLang() {
        this.lang = LANGS[(LANGS.indexOf(this.lang) + 1) % LANGS.length];
        this.progress.data.lang = this.lang;
        this.progress.save();
        this.langLabel.string = this.t('langName');
        this.musicLabel.string = this.musicText();
        this.albumLabel.string = this.t('album');
        this.refreshHud();
    }

    private toast(title: string, body = '') {
        this.toastNode?.destroy();
        const w = this.W - 80;
        const n = mk('toast', this.node, w, body ? 130 : 76, 0, this.H / 2 - TOP - 70);
        fillRect(n, new Color(20, 18, 15, 225), 18);
        mkLabel(n, title, 28, C.white, w - 40, 0, body ? 28 : 0).isBold = true;
        if (body) mkLabel(n, body, 22, hex('#e7e1d6'), w - 40, 0, -24);
        const op = n.addComponent(UIOpacity);
        tween(op).delay(2.4).to(0.3, { opacity: 0 }).call(() => n.destroy()).start();
        this.toastNode = n;
    }

    private openOverlay(title: string): Node {
        this.closeOverlay();
        const o = mk('overlay', this.node, this.W, this.H);
        fillRect(o, C.dim);
        o.on(Node.EventType.TOUCH_START, (e: EventTouch) => { e.propagationStopped = true; });
        const card = mk('card', o, this.W - 120, 420);
        fillRect(card, C.card, 28);
        mkLabel(card, title, 40, C.ink, this.W - 180, 0, 140).isBold = true;
        this.overlay = o;
        return card;
    }

    private closeOverlay() {
        this.overlay?.destroy();
        this.overlay = null;
    }

    private showMessage(msg: string) {
        this.openOverlay(msg);
    }
}
