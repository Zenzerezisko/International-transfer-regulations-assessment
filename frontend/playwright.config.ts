import { defineConfig } from '@playwright/test';
export default defineConfig({
  testDir: './e2e',
  use: { baseURL: 'http://127.0.0.1:5173', headless: true },
  webServer: [
    { command: '.\\.venv-test\\Scripts\\python.exe frontend\\e2e\\backend.py', cwd: '..', url: 'http://127.0.0.1:8000/openapi.json', reuseExistingServer: !process.env.CI, timeout: 30_000 },
    { command: 'npm run dev -- --host 127.0.0.1', url: 'http://127.0.0.1:5173', reuseExistingServer: !process.env.CI, timeout: 30_000 },
  ],
});
