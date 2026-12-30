import { resolve } from 'node:path';
import { defineConfig } from '@playwright/test';

export default defineConfig({ globalSetup: './e2e/film.ts',
  testDir: 'e2e',
  workers: 1,
  use: { baseURL: 'http://127.0.0.1:8012', launchOptions: { executablePath: process.env.CHROME_PATH || undefined, args: ['--no-proxy-server', '--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream', `--use-file-for-fake-video-capture=${resolve('../data/belt.mjpeg')}`] } },
  webServer: { command: `rm -rf data/e2e.db* && ${process.env.PYTHON ?? 'python'} -m uvicorn --factory sharp_eye.app:create_app --port 8012`, cwd: '..', env: { DATABASE_URL: 'sqlite:///data/e2e.db' }, url: 'http://127.0.0.1:8012/health', timeout: 180_000, reuseExistingServer: false },
});
