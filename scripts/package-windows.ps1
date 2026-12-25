param([switch]$ReuseBackend)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
Push-Location $root
try {
$homeDir=Join-Path $env:LOCALAPPDATA 'Chirp'
$env:CARGO_BUILD_JOBS='3'
$env:CARGO_TARGET_DIR=Join-Path $homeDir 'cargo-target'
$build=Join-Path $homeDir 'packaging/build'
$dist=Join-Path $homeDir 'packaging/dist/release'
$python=Join-Path $root '.venv/Scripts/python.exe'
$env:PYTHONPATH=Join-Path $root 'src'
if (!$ReuseBackend) {
& $python -m PyInstaller --noconfirm --log-level WARN --workpath $build --distpath $dist chirp-backend.spec
if($LASTEXITCODE){throw 'PyInstaller failed'}
}
& "$dist/chirp-backend/chirp-backend.exe" --check-package
if($LASTEXITCODE){throw 'Frozen library check failed'}
$source="$dist/chirp-backend"
$dest="$root/apps/desktop/src-tauri/resources/backend"
$files=Get-ChildItem -LiteralPath $source -File -Force -Recurse
function Test-PrivateResource($file) {
    if($file.FullName.EndsWith("\faster_whisper\assets\silero_vad_v6.onnx")){return $false}
    if($file.FullName.EndsWith('\_internal\certifi\cacert.pem')){
        return [bool](Select-String -LiteralPath $file.FullName -Pattern 'PRIVATE KEY' -Quiet)
    }
    return $file.Name -match '^\.env|\.(onnx|wav|db|pem|key|pfx)$'
}
if($files | Where-Object { Test-PrivateResource $_ }){throw 'Unexpected sensitive data or models in backend'}
if(!(Test-Path "$source/_internal")){throw 'Missing PyInstaller runtime'}
# Copy generated resources only. Refuse any leftover files from earlier packaging.
robocopy $source $dest /E /R:2 /W:1 /NFL /NDL /NJH /NJS /XJ
if($LASTEXITCODE -ge 8){throw 'Backend resource copy failed'}
$copied=Get-ChildItem -LiteralPath $dest -File -Force -Recurse
if($copied.Count -ne $files.Count){throw "Unexpected files in $dest. Move the old generated directory aside and rebuild."}
if($copied | Where-Object { Test-PrivateResource $_ }){throw 'Unexpected sensitive resources'}
Set-Location apps/desktop
cargo check --locked --quiet --manifest-path src-tauri/Cargo.toml
if($LASTEXITCODE){throw 'Cargo check failed'}
if(!(Test-Path node_modules/.bin/tauri.cmd)){npm.cmd ci; if($LASTEXITCODE){throw 'npm ci failed'}}
npm.cmd run tauri -- build --bundles nsis
if($LASTEXITCODE){throw 'Tauri build failed'}
Get-ChildItem "$env:CARGO_TARGET_DIR/release/bundle/nsis/*.exe" | Format-List FullName,Length,LastWriteTime
} finally {Pop-Location}
