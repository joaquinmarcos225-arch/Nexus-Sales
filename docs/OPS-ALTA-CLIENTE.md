# Alta de cliente (empresa + owner) — sin mezclar tenants

Cada cliente = **1 empresa** + **1 usuario owner** (email único en todo Nexus).  
Los datos de campaña/prospecto quedan con `company_id` fijo; la API rechaza recursos de otra empresa (404).

## Camino recomendado (prod)

1. **Support ops** logueado → `POST /support/ops/companies` (mismo flujo que el script).
2. **Billing ops**: marcar pago + acreditar créditos del trial.
3. El SDR del cliente entra **solo con su usuario** (ideal: perfil de Chrome aparte o incógnito).
4. **Mi perfil** + chip de empresa en la barra superior deben coincidir con el cliente.

### Script (Railway / shell con `DATABASE_URL` de prod)

Dry-run (no escribe):

```powershell
cd backend
$env:COMPANY_NAME="…"
$env:OWNER_EMAIL="…"
$env:OWNER_PASSWORD="…"   # opcional; si falta, solo dry-run
$env:CUSTOM_CREDITS="150"
python scripts/provision_client_workspace.py
```

Aplicar:

```powershell
$env:NEXUS_PROVISION_APPLY="1"
python scripts/provision_client_workspace.py
```

Variables: `COMPANY_NAME`, `OWNER_FIRST_NAME`, `OWNER_LAST_NAME`, `OWNER_EMAIL`, `OWNER_PASSWORD`, `CUSTOM_CREDITS` (plan custom), `BILLING_DAY` (default 15).

## Registro público `/registro`

Solo si en Railway está `NEXUS_ALLOW_WORKSPACE_SIGNUP=1`. Si no, redirigir al alta por Nexus Support.

## Cómo evitar “mezcla” en la práctica

| Riesgo | Mitigación |
|--------|------------|
| CostGuard y F1 en el mismo Chrome | Perfil aparte o ventana incógnito solo para F1 |
| Quedó `localStorage` de otra sesión | Logout limpia contexto; login fija `user.company_id` |
| Vos en Ops Billing mirás F1 pero seguís logueado como CostGuard | En la app solo ves **tu** empresa; para ver F1, login como su owner |
| URL `/campanas/123` de otra empresa | 404 / mismatch en detalle de campaña |

## Checklist post-alta

- [ ] Owner login OK; nombre de empresa visible arriba
- [ ] Producto patrocinio cargado (no Nexus genérico)
- [ ] Créditos acreditados y visibles
- [ ] Extensión LI en la máquina del **SDR**, no la tuya de pruebas