param([string]$Package)
$ErrorActionPreference = 'Stop'
$ui = $PSScriptRoot
$target = Join-Path $ui 'host'
New-Item -ItemType Directory -Path $target -Force | Out-Null
if (!$Package) {
    $Package = Join-Path $ui 'sdk.zip'
    $id = 'microsoft.web.webview2'
    $version = '1.0.4402.50'
    if (!(Test-Path -LiteralPath $Package)) {
        Invoke-WebRequest "https://api.nuget.org/v3-flatcontainer/$id/$version/$id.$version.nupkg" -OutFile $Package
    }
}
if ((Get-FileHash -LiteralPath $Package).Hash -ne 'CE932A5FC2E49A050839434EEC3D31F8FF0B7CB8E2FFCC79CB541B256F4B1F2B') {
    throw "Invalid WebView2 SDK archive"
}
$src = Join-Path $ui 'sdk'
Expand-Archive -LiteralPath $Package -DestinationPath $src -Force
Copy-Item "$src\lib\net462\Microsoft.Web.WebView2.Core.dll","$src\lib\net462\Microsoft.Web.WebView2.WinForms.dll","$src\runtimes\win-x64\native\WebView2Loader.dll" -Destination $target
Copy-Item "$src\LICENSE.txt" "$target\WebView2-LICENSE.txt"
& "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:winexe /platform:x64 /optimize+ "/out:$target\Window.exe" "/win32icon:$ui\..\Pulse\pulse.ico" "/reference:$target\Microsoft.Web.WebView2.Core.dll" "/reference:$target\Microsoft.Web.WebView2.WinForms.dll" "$ui\..\Pulse\Window.cs"
if ($LASTEXITCODE) { throw "Failed to build WebView2 host" }
