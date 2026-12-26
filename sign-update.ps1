# Publisher tool only. Keep the private key in the current user's Windows key store.
param([switch]$Initialize,[string]$Installer)
$ErrorActionPreference = 'Stop'
$params = New-Object System.Security.Cryptography.CspParameters(24)
$params.KeyContainerName = 'Pulse Studio Windows release signing v1'
$keyPath = Join-Path $PSScriptRoot 'Pulse/UpdatePublic.xml'
if ($Initialize) {
    if (Test-Path -LiteralPath $keyPath) { throw 'The release key is already pinned.' }
    $params.Flags = [System.Security.Cryptography.CspProviderFlags]::UseNonExportableKey
} else {
    $params.Flags = [System.Security.Cryptography.CspProviderFlags]::UseExistingKey
}
$key = [System.Security.Cryptography.RSACryptoServiceProvider]::new(3072,$params)
try {
    $key.PersistKeyInCsp = $true
    if ($Initialize) {
        [IO.File]::WriteAllText($keyPath,$key.ToXmlString($false))
        return
    }
    if ($key.ToXmlString($false) -ne [IO.File]::ReadAllText($keyPath).Trim()) { throw 'Signing key mismatch.' }
    $path = (Resolve-Path -LiteralPath $Installer).Path
    $file = [IO.Path]::GetFileName($path)
    if ($file -cnotmatch '^Pulse-Setup-\d+\.\d+\.\d+(-beta\.\d+)?(-unsigned)?\.exe$') { throw 'Invalid release filename.' }
    $digest = (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant()
    $message = [Text.Encoding]::UTF8.GetBytes("Pulse Studio Windows v1`n$file`n$digest")
    $signature = $key.SignData($message,[Security.Cryptography.HashAlgorithmName]::SHA256,[Security.Cryptography.RSASignaturePadding]::Pkcs1)
    [IO.File]::WriteAllBytes("$path.sig",$signature)
    Write-Output "Signed $file for Pulse updates."
} finally {
    $key.Dispose()
}
