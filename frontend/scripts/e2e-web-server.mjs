import { spawn } from 'node:child_process'
import { fileURLToPath } from 'node:url'
import { dirname, join } from 'node:path'

const root = join(dirname(fileURLToPath(import.meta.url)), '..')
const env = {
  ...process.env,
  VITE_NEXUS_WHATSAPP_SIMULATE: '1',
  VITE_DEV_PROXY: '0',
  /** Preview E2E: fetch relativo a :5173 para que Playwright intercepte con page.route */
  VITE_API_URL: 'same',
}

function run(cmd, args) {
  return new Promise((resolve, reject) => {
    const child = spawn(cmd, args, { cwd: root, env, stdio: 'inherit', shell: true })
    child.on('exit', (code) => (code === 0 ? resolve() : reject(new Error(`${cmd} exit ${code}`))))
  })
}

await run('npm', ['run', 'build', '--', '--mode', 'e2e'])
const preview = spawn('npm', ['run', 'preview', '--', '--host', '127.0.0.1', '--port', '5173'], {
  cwd: root,
  env,
  stdio: 'inherit',
  shell: true,
})
preview.on('exit', (code) => process.exit(code ?? 0))
