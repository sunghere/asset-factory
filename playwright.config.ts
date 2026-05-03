import { defineConfig, devices } from '@playwright/test';
import path from 'node:path';

/**
 * Asset Factory — Playwright e2e config.
 *
 * - chromium 단일 (모든 critical user flow 가 chromium 에서 검증되면 충분).
 * - baseURL = http://localhost:8000.
 * - webServer 가 자동 기동: 직접 ``python -m uvicorn server:app`` 호출 →
 *   run-dev.sh 의 ``.venv/bin/uvicorn`` 의존성 회피 (CI 호환).
 *   isolated DATA_DIR / DB_PATH 환경변수로 e2e 전용 디렉토리 격리 — 메인
 *   개발 DB / data dir 오염 방지 (subagent #10).
 * - testDir = tests/e2e — Python pytest 와 디렉토리 격리.
 */
const E2E_DATA_DIR = path.join(__dirname, '.run', 'e2e-data');
const E2E_DB_PATH = path.join(E2E_DATA_DIR, 'e2e.db');

export default defineConfig({
  testDir: './tests/e2e',
  fullyParallel: false,  // 단일 dev server 공유. parallel 시 race risk.
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  workers: 1,  // 같은 백엔드 DB 공유 — serial 강제.
  reporter: process.env.CI ? 'github' : 'list',
  use: {
    baseURL: 'http://localhost:8000',
    trace: 'on-first-retry',
    actionTimeout: 8000,
    navigationTimeout: 15000,
  },
  projects: [
    {
      name: 'chromium',
      use: { ...devices['Desktop Chrome'] },
    },
  ],
  webServer: {
    // run-dev.sh 는 ``.venv/bin/uvicorn`` 가정 — CI 의 system pip install 환
    // 경에는 ``.venv`` 가 없다. 직접 ``python -m uvicorn`` 으로 띄우면 어떤
    // 환경에서든 동작 (subagent review B3).
    command: 'python -m uvicorn server:app --host 127.0.0.1 --port 8000 --log-level warning',
    url: 'http://127.0.0.1:8000/api/health',
    reuseExistingServer: !process.env.CI,
    timeout: 60_000,
    stdout: 'pipe',
    stderr: 'pipe',
    env: {
      ASSET_FACTORY_DATA_DIR: E2E_DATA_DIR,
      ASSET_FACTORY_DB_PATH: E2E_DB_PATH,
      // ComfyUI 호출이 필요한 흐름은 e2e 가 안 건드리지만, 기본값이 LAN 호스
      // 트라 timeout 으로 노이즈 발생 가능 — 비활성 host 로 명시.
      ASSET_FACTORY_COMFYUI_HOST: '127.0.0.1:1',
    },
  },
});
