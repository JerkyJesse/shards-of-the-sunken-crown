/** Main full-viewport application shell: isolated Three.js 3D renderer + Classic 2D canvas toggle + RPG HUD & modals. */
import React, { useEffect, useRef, useState, useSyncExternalStore } from 'react';
import { GameOverlays } from './components/GameOverlays';
import { Hud3D } from './components/Hud3D';
import { MenuModal } from './components/MenuModal';
import { QuestTracker } from './components/QuestTracker';
import { SaveLoadModal, ShopModal } from './components/ShopSaveModals';
import { SpellcraftModal } from './components/SpellcraftModal';
import { GameController } from './game/controller';
import * as S from './game/settings';
import { World3DEngine } from './game/world3d';

export const App: React.FC = () => {
  const ctrlRef = useRef<GameController | null>(null);
  if (!ctrlRef.current) {
    ctrlRef.current = new GameController();
  }
  const ctrl = ctrlRef.current;

  const mount3DRef = useRef<HTMLDivElement | null>(null);
  const engine3DRef = useRef<World3DEngine | null>(null);
  const canvas2DRef = useRef<HTMLCanvasElement | null>(null);
  const [cameraLabel, setCameraLabel] = useState('Classic 3D');

  const ui = useSyncExternalStore(ctrl.subscribe, ctrl.getUiSnapshot);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    if (params.get('autostart') === '1') {
      ctrl.startQuickPlay();
    }
    if (params.get('mode') === '2d') {
      ctrl.renderMode = '2d';
      ctrl.notifyStateChanged();
    }

    // Mount isolated WebGLRenderer once
    let engine3D: World3DEngine | null = null;
    if (mount3DRef.current) {
      try {
        engine3D = new World3DEngine(mount3DRef.current);
        engine3DRef.current = engine3D;
      } catch {
        // Fallback smoothly to 2D Canvas if WebGL is unavailable
        ctrl.renderMode = '2d';
        ctrl.notifyStateChanged();
      }
    }

    const onKeyDown = (e: KeyboardEvent) => ctrl.handleKeyDown(e);
    const onKeyUp = (e: KeyboardEvent) => ctrl.handleKeyUp(e);
    const onBlur = () => ctrl.clearHeldKeys();
    const onVisibility = () => {
      if (document.hidden) ctrl.clearHeldKeys();
    };

    window.addEventListener('keydown', onKeyDown);
    window.addEventListener('keyup', onKeyUp);
    window.addEventListener('blur', onBlur);
    document.addEventListener('visibilitychange', onVisibility);

    let alive = true;
    let cancelNext: (() => void) | null = null;
    let last = performance.now();

    const frame = () => {
      if (!alive) return;
      const now = performance.now();
      const dt = Math.min(0.05, Math.max(0, (now - last) / 1000));
      last = now;

      ctrl.tick(dt);

      if (ctrl.renderMode === '3d' && engine3D) {
        engine3D.render(ctrl, dt);
        const sched = engine3D.scheduleNextFrame(frame);
        cancelNext = sched.cancel;
      } else {
        const canvas = canvas2DRef.current;
        if (canvas) {
          const ctx = canvas.getContext('2d');
          if (ctx) ctrl.render(ctx);
        }
        const id = requestAnimationFrame(frame);
        cancelNext = () => cancelAnimationFrame(id);
      }
    };

    const startId = requestAnimationFrame(frame);
    cancelNext = () => cancelAnimationFrame(startId);

    return () => {
      alive = false;
      cancelNext?.();
      window.removeEventListener('keydown', onKeyDown);
      window.removeEventListener('keyup', onKeyUp);
      window.removeEventListener('blur', onBlur);
      document.removeEventListener('visibilitychange', onVisibility);
      engine3D?.dispose();
      engine3DRef.current = null;
    };
  }, [ctrl]);

  const handleCycleCamera = () => {
    const eng = engine3DRef.current;
    if (!eng) return;
    eng.cycleCameraPreset();
    setCameraLabel(eng.getCameraPresetName());
  };

  return (
    <main
      className="relative h-screen w-screen overflow-hidden bg-[#060914] select-none"
      onPointerDown={() => ctrl.audio.unlock()}
    >
      {/* Isolated full-bleed Three.js 3D viewport container (never re-mounted on HUD updates) */}
      <div
        ref={mount3DRef}
        data-testid="three-viewport"
        className={`fixed inset-0 w-full h-full ${ui.renderMode === '3d' ? 'block' : 'hidden'}`}
      />

      {/* Classic 2D Pixel-Art Viewport (toggleable via V key or button) */}
      <div
        className={`fixed inset-0 flex items-center justify-center bg-[#06060e] ${
          ui.renderMode === '2d' ? 'flex' : 'hidden'
        }`}
      >
        <div className="relative w-full max-w-[min(100vw,calc(100vh*1.5))] aspect-[3/2] bg-black shadow-2xl overflow-hidden">
          <canvas
            ref={canvas2DRef}
            width={S.VIEW_W}
            height={S.VIEW_H}
            className="w-full h-full block pixel-canvas"
            aria-label="Shards of the Sunken Crown 2D game canvas"
          />
        </div>
      </div>

      {/* World-Matched 3D HUD */}
      <Hud3D ctrl={ctrl} ui={ui} />

      {/* Minimal Corner Quest Objective Tracker (active in Campaign across 3D & 2D) */}
      <QuestTracker ctrl={ctrl} ui={ui} />

      {/* Game Shell Overlays (Title, Prologue, Arena Setup, Dialogue, Utility Bar) */}
      <GameOverlays
        ctrl={ctrl}
        ui={ui}
        onCycleCamera={handleCycleCamera}
        cameraLabel={cameraLabel}
      />

      {/* RPG Modals */}
      {ui.modal.type === 'menu' && <MenuModal ctrl={ctrl} onClose={() => ctrl.closeModal()} />}

      {ui.modal.type === 'spellcraft' && (
        <SpellcraftModal
          ctrl={ctrl}
          initialCharIndex={ui.modal.charIndex}
          onClose={() => ctrl.closeModal()}
        />
      )}

      {ui.modal.type === 'shop' && (
        <ShopModal ctrl={ctrl} shopId={ui.modal.shopId} onClose={() => ctrl.closeModal()} />
      )}

      {ui.modal.type === 'saveload' && (
        <SaveLoadModal ctrl={ctrl} mode={ui.modal.mode} onClose={() => ctrl.closeModal()} />
      )}
    </main>
  );
};

export default App;
