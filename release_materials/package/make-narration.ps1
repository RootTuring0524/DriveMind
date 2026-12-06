# Generate Chinese narration WAVs with Windows SAPI (local synthesis, clearly an
# ordinary narration voice, distinct from product TTS).
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Speech
$out = "C:\Users\Root Turing\Desktop\drivemind\Materials\demo-video\narration"
New-Item -ItemType Directory -Force -Path $out | Out-Null
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$s.SelectVoice("Microsoft Huihui Desktop")
$s.Rate = 1   # slightly slower for clarity
$s.Volume = 100

$segments = @{
    "n1" = "本视频展示真实服务联调效果;量化评测采用真实模型加Mock业务,保证可重复。顶部可切换真实与Mock双模式。"
    "n2" = "真实模式:高德地图真实加载。上海天气查询,下雨则播放音乐,条件正确执行。"
    "n3" = "驾车路线真实规划,地图绘制真实路线。"
    "n4" = "附近加油站与餐厅真实查询;高德未返回的字段,如实标注未知。"
    "n5" = "云语音合成实际可听;真实语音识别的负责人录音记录见历史归档。"
    "n6" = "跨域规划一次编排;快路径零模型调用,毫秒级;支持撤销恢复。"
    "n7" = "切回比赛评测模式。三十轮成本曲线真实回放:第二十九轮下降百分之七十一点四九。"
}
foreach ($k in $segments.Keys) {
    $wav = Join-Path $out ("$k.wav")
    $s.SetOutputToWaveFile($wav)
    $s.Speak($segments[$k])
    $s.SetOutputToDefaultAudioDevice()
    Write-Host ("$k.wav " + (Get-Item $wav).Length + " bytes")
}
$s.Dispose()
Write-Host "narration done"
