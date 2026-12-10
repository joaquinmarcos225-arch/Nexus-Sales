# UI v2 — solo localhost

**Prod:** `nx-ui-v2` activo por defecto (mismo CSS que local). Opt-out: `localStorage.setItem('nexus_ui_v2','0')`.

## Ver

```bash
cd frontend && npm run dev
```

→ http://localhost:5173 — Consola, Campañas, login, modales y tablas usan tokens v2 vía CSS.

## Apagar / comparar v1

```js
localStorage.setItem('nexus_ui_v2', '0'); location.reload()
localStorage.removeItem('nexus_ui_v2'); location.reload()
```

## Qué tocamos

- Solo **CSS** (`src/styles/ui-v2.css` + tokens) y clases cosméticas existentes.
- **Sin backend**, sin cambios de API ni lógica de negocio.

## Deploy

No subir a Vercel hasta decisión explícita (o gatear con env distinto de DEV).