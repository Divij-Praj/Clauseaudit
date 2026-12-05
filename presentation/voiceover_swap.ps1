<#
.SYNOPSIS
Swap your own recorded microphone voiceover (e.g. my_voice.mp3 or .wav) into presentation/clauseaudit_demo.mp4
while keeping the exact 1920x1080 video, SFX transitions, and ducked -22 dB ambient bed.
.EXAMPLE
.\presentation\voiceover_swap.ps1 -VoiceFile .\my_voice.mp3
#>
param(
    [Parameter(Mandatory=$true)]
    [string]$VoiceFile,
    [string]$OutVideo = "presentation\clauseaudit_demo_custom_vo.mp4"
)

$ffmpeg = "C:\Users\Vikas\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-9.0.2-full_build\bin\ffmpeg.EXE"
if (-not (Test-Path $ffmpeg)) { $ffmpeg = "ffmpeg" }
$video = "presentation\clauseaudit_demo.mp4"
$bed = "presentation\assets\sfx_music_bed.wav"

if (-not (Test-Path $VoiceFile)) { throw "VoiceFile not found: $VoiceFile" }
if (-not (Test-Path $video)) { throw "Base video not found: $video" }
if (-not (Test-Path $bed)) { throw "SFX/ambient bed not found: $bed" }

& $ffmpeg -y `
  -i $video `
  -i $VoiceFile `
  -i $bed `
  -filter_complex "[1:a]aresample=44100,aformat=channel_layouts=stereo[vo];[2:a][vo]sidechaincompress=threshold=0.015:ratio=6:attack=35:release=320[ducked];[vo][ducked]amix=inputs=2:duration=longest:weights=1.0 0.72:normalize=0,loudnorm=I=-15.5:TP=-1.5:LRA=7[aout]" `
  -map 0:v:0 -map "[aout]" `
  -c:v copy -c:a aac -b:a 192k -ar 44100 -ac 2 -shortest -movflags +faststart $OutVideo

if ($LASTEXITCODE -eq 0) {
    Write-Host "Swapped voiceover successfully -> $OutVideo" -ForegroundColor Green
}
