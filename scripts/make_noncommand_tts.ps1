# Synthesize ordinary presentation sentences (NOT commands) for the false-trigger check.
# Uses the built-in Windows voices; output is 16 kHz mono PCM16 WAV + TXT transcript pairs.
# These are synthetic (TTS) - report them as such.
#
#   powershell -ExecutionPolicy Bypass -File scripts\make_noncommand_tts.ps1
param([string]$Out = "dataset/noncommand-tts")
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Speech
$root = Split-Path -Parent $PSScriptRoot
$target = Join-Path $root $Out
New-Item -ItemType Directory -Force $target | Out-Null

$sentences = @(
    "Good morning everyone, today we will talk about speech recognition.",
    "The next slide shows our evaluation results.",
    "On the previous slide we explained the data flow.",
    "Let me go back to the question you asked earlier.",
    "This diagram has four parts, from the microphone to the parser.",
    "We tested the application with five users from the lab.",
    "Please do not change the slide yet.",
    "I will skip this part because of the time.",
    "Our model runs offline on a normal laptop.",
    "The word error rate was measured on sixty clips.",
    "Slide decks are often controlled with a clicker.",
    "Next, we will discuss the limitations of the system.",
    "Can everyone see the chart on the screen?",
    "Go ahead and ask if something is not clear.",
    "Thank you for listening to our presentation.",
    "In the last section we compared three models.",
    "The previous version used a different recognizer.",
    "Number seven on the list is background noise.",
    "We recorded one hundred and eight source files.",
    "Before the next topic, let us take a short break."
)
$probe = New-Object System.Speech.Synthesis.SpeechSynthesizer
$voices = @($probe.GetInstalledVoices() | Where-Object { $_.Enabled -and $_.VoiceInfo.Culture.Name -like "en-*" } |
    ForEach-Object { $_.VoiceInfo.Name })
$probe.Dispose()
$format = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(16000,
    [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen, [System.Speech.AudioFormat.AudioChannel]::Mono)
$utf8 = New-Object System.Text.UTF8Encoding($false)
for ($i = 0; $i -lt $sentences.Count; $i++) {
    $speaker = New-Object System.Speech.Synthesis.SpeechSynthesizer
    if ($voices.Count) {
        try { $speaker.SelectVoice($voices[$i % $voices.Count]) } catch { }  # fall back to the default voice
    }
    $name = "tts_{0:D2}" -f ($i + 1)
    $speaker.SetOutputToWaveFile((Join-Path $target "$name.wav"), $format)
    $speaker.Speak($sentences[$i])
    $speaker.Dispose()
    [IO.File]::WriteAllText((Join-Path $target "$name.txt"), $sentences[$i], $utf8)
}
Write-Host "Wrote $($sentences.Count) non-command clips to $target (voices: $($voices -join ', '))"
