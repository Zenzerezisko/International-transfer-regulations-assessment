import { execFileSync } from 'node:child_process';
import { mkdir, writeFile } from 'node:fs/promises';

const output = new URL('../src/types/api.generated.ts', import.meta.url);
await mkdir(new URL('../src/types/', import.meta.url), { recursive: true });
let schema;
try {
  const response = await fetch('http://127.0.0.1:8000/openapi.json', { signal: AbortSignal.timeout(2500) });
  if (!response.ok) throw new Error(`OpenAPI returned ${response.status}`);
  schema = await response.text();
} catch {
  execFileSync(process.env.PYTHON ?? 'python', ['../scripts/export_openapi.py'], { cwd: new URL('../', import.meta.url) });
  const { readFile } = await import('node:fs/promises');
  schema = await readFile(new URL('../openapi.json', import.meta.url), 'utf8');
}
const schemaPath = new URL('../openapi.json', import.meta.url);
await writeFile(schemaPath, schema, 'utf8');
execFileSync(process.execPath, ['node_modules/openapi-typescript/bin/cli.js', 'openapi.json', '-o', output.pathname], { stdio: 'inherit' });
