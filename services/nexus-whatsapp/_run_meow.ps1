$env:NEXUS_WHATSAPP_INTERNAL_TOKEN = "meow-local-shared-secret"
$env:NEXUS_WHATSAPP_DATA_DIR = "C:\Users\mjray\OneDrive\Escritorio\Proyecto-J\services\nexus-whatsapp\data\whatsapp-sessions-local"
$env:NEXUS_WHATSAPP_SIMULATE = "0"
# Nombre REAL que lee el binario Go:
$cb = "http://127.0.0.1:8002/internal/whatsapp/meow/events"
$env:NEXUS_WHATSAPP_NEXUS_CALLBACK_URL = $cb
$env:NEXUS_WHATSAPP_CALLBACK_URL = $cb
$log = "C:\Users\mjray\OneDrive\Escritorio\Proyecto-J\services\nexus-whatsapp\data\meow-run.log"
"NEXUS_WHATSAPP_NEXUS_CALLBACK_URL=$cb" | Set-Content "C:\Users\mjray\OneDrive\Escritorio\Proyecto-J\services\nexus-whatsapp\data\meow-status.txt"
Remove-Item $log -ErrorAction SilentlyContinue
& "C:\Users\mjray\OneDrive\Escritorio\Proyecto-J\services\nexus-whatsapp\nexus-whatsapp.exe" *>&1 | ForEach-Object {
    Add-Content -Path $log -Value "$_"
    $_
}
