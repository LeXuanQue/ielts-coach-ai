<#
.SYNOPSIS
Generate Listening WAV files from Listening item JSON transcripts using Windows speech synthesis.

.DESCRIPTION
Reads every Listening item JSON file from the listening data folder (the same files checked by
`python -m ielts_coach.scripts.validate_data`), checks that `audio_file` and `transcript` are
present, and synthesizes each transcript to a WAV file using System.Speech on Windows (no extra
dependencies).

Note on licensing: the licence of Windows speech synthesizer voices (including Microsoft David
Desktop) is unverified (see docs/DATA_SOURCES.md section 2.4). Treat generated WAV files as
demo-only and do not redistribute them outside the course.

Note on output: regenerated WAV files are about 8% shorter than the committed l_001.wav to
l_003.wav files, so they are different recordings, not byte-for-byte reproductions.

.PARAMETER ListeningDir
Folder containing Listening item JSON files. Defaults to `data/raw/listening`.

.PARAMETER OutDir
Folder where synthesized WAV files are written. Defaults to `data/raw/audio`.

.PARAMETER Voice
Installed Windows SAPI voice name to use. Defaults to `Microsoft David Desktop`.

.PARAMETER Force
Overwrite existing WAV files in `-OutDir`. Without `-Force`, existing files are skipped.

.EXAMPLE
powershell -ExecutionPolicy Bypass -File src/ielts_coach/scripts/make_listening_audio.ps1

.EXAMPLE
powershell -ExecutionPolicy Bypass -File src/ielts_coach/scripts/make_listening_audio.ps1 -OutDir "$env:TEMP\audio_check" -Force

.EXAMPLE
powershell -ExecutionPolicy Bypass -File src/ielts_coach/scripts/make_listening_audio.ps1 -Voice "Microsoft Zira Desktop" -Force
#>

[CmdletBinding()]
param(
    [string]$ListeningDir = "data/raw/listening",
    [string]$OutDir = "data/raw/audio",
    [string]$Voice = "Microsoft David Desktop",
    [switch]$Force
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path -LiteralPath $ListeningDir -PathType Container)) {
    [Console]::Error.WriteLine("Error: listening directory not found: $ListeningDir")
    exit 2
}

$jsonFiles = Get-ChildItem -LiteralPath $ListeningDir -Filter "*.json" -File | Sort-Object Name
if (-not $jsonFiles) {
    [Console]::Error.WriteLine("Error: no JSON files found in $ListeningDir")
    exit 2
}

$items = @()
foreach ($file in $jsonFiles) {
    try {
        $raw = Get-Content -LiteralPath $file.FullName -Raw -Encoding UTF8 | ConvertFrom-Json
    }
    catch {
        [Console]::Error.WriteLine("Error: $($file.Name) is not valid JSON: $($_.Exception.Message)")
        exit 2
    }

    $audioFile = [string]$raw.audio_file
    if ([string]::IsNullOrWhiteSpace($audioFile) -or $audioFile -notmatch '^[A-Za-z0-9_-]+\.[A-Za-z0-9]+$') {
        [Console]::Error.WriteLine("Error: $($file.Name) is missing a valid bare 'audio_file' name.")
        exit 2
    }

    $transcript = [string]$raw.transcript
    if ([string]::IsNullOrWhiteSpace($transcript)) {
        [Console]::Error.WriteLine("Error: $($file.Name) is missing a non-empty 'transcript'.")
        exit 2
    }

    $items += [PSCustomObject]@{
        SourceFile = $file.Name
        AudioFile  = $audioFile.Trim()
        Transcript = $transcript.Trim()
    }
}

Add-Type -AssemblyName System.Speech
$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
    $installedVoices = @(
        $synth.GetInstalledVoices() | ForEach-Object { $_.VoiceInfo.Name }
    )
    if ($installedVoices -notcontains $Voice) {
        $available = if ($installedVoices.Count -gt 0) { $installedVoices -join ", " } else { "(none)" }
        [Console]::Error.WriteLine(
            "Error: voice '$Voice' is not installed. Installed voices: $available"
        )
        exit 1
    }

    try {
        $synth.SelectVoice($Voice)
    }
    catch {
        [Console]::Error.WriteLine("Error: unable to select voice '$Voice': $($_.Exception.Message)")
        exit 1
    }

    if (-not (Test-Path -LiteralPath $OutDir -PathType Container)) {
        New-Item -ItemType Directory -Path $OutDir -Force | Out-Null
    }
    $resolvedOutDir = (Resolve-Path -LiteralPath $OutDir).ProviderPath

    foreach ($item in $items) {
        $outPath = [System.IO.Path]::Combine($resolvedOutDir, $item.AudioFile)
        if ((Test-Path -LiteralPath $outPath -PathType Leaf) -and (-not $Force)) {
            Write-Output "Skipping existing $($item.AudioFile) (use -Force to overwrite)."
            continue
        }

        $tmpPath = "$outPath.tmp"
        Remove-Item -LiteralPath $tmpPath -ErrorAction SilentlyContinue
        try {
            $synth.SetOutputToWaveFile($tmpPath)
            try {
                $synth.Speak($item.Transcript)
            }
            finally {
                $synth.SetOutputToNull()
            }
            Move-Item -LiteralPath $tmpPath -Destination $outPath -Force
        }
        catch {
            Remove-Item -LiteralPath $tmpPath -ErrorAction SilentlyContinue
            [Console]::Error.WriteLine(
                "Error: failed to synthesize $($item.AudioFile): $($_.Exception.Message)"
            )
            exit 1
        }
        Write-Output "Wrote $outPath from $($item.SourceFile)"
    }
}
finally {
    $synth.Dispose()
}
