# The team installer for Windows (Linux and macOS: scripts/link-skills.sh).
#
# Links every skill in this repository into the local skill directories used
# by each agent harness:
#   - $HOME\.claude\skills         (Claude Code)
#   - $HOME\.agents\skills         (Codex and other Agent Skills-compatible harnesses)
#   - $HOME\.gemini\config\skills  (Antigravity app and agy CLI, only when $HOME\.gemini exists)
# Each entry is a directory junction into this repo, so a `git pull` keeps
# installed skills current. Junctions need no admin rights or Developer Mode,
# unlike symlinks. Re-run after a skill is added, removed, or renamed.
#
# It also installs the team's single-source global instructions from
# templates\global\{rules,voice,system}.md across all installed harnesses:
#   - $HOME\.config\denny-skills\system.md  (created once from system.md; never overwritten)
#   - $HOME\.claude\CLAUDE.md               (@ imports by default, or concatenated with -Inline)
#   - $HOME\.gemini\config\GEMINI.md        (@[label](path) includes when $HOME\.gemini exists)
#   - $HOME\.codex\AGENTS.md                (concatenated file when $HOME\.codex exists)
# Managed file hashes are tracked in $HOME\.config\denny-skills\.managed-hashes.tsv.
# The installer never overwrites a hand-edited or unmanaged global file unless
# you pass -MigrateGlobals or -ForceGlobals.
#
# Anything it replaces is copied into backup\<timestamp>\ inside this repo
# first, and the path is printed when it finishes. That directory is gitignored.
#
# Usage:
#   .\scripts\link-skills.ps1                  install or upgrade skills and globals
#   .\scripts\link-skills.ps1 -Check           read-only status and hazard checks
#   .\scripts\link-skills.ps1 -DryRun          print every action without writing
#   .\scripts\link-skills.ps1 -Inline          concatenate globals for all harnesses
#   .\scripts\link-skills.ps1 -MigrateGlobals  extract machine notes, back up, install
#   .\scripts\link-skills.ps1 -ForceGlobals    back up and overwrite drifted globals
#   .\scripts\link-skills.ps1 -ListBackups     show what can be restored
#   .\scripts\link-skills.ps1 -Restore [id]    put a backup back
#   .\scripts\link-skills.ps1 -Help            show this help
# If scripts are blocked:
#   powershell -ExecutionPolicy Bypass -File .\scripts\link-skills.ps1

[CmdletBinding()]
param(
  [switch]$ListBackups,
  [string]$Restore,
  [switch]$Check,
  [switch]$DryRun,
  [switch]$Inline,
  [switch]$MigrateGlobals,
  [switch]$ForceGlobals,
  [switch]$Help
)

$ErrorActionPreference = 'Stop'

if ($Help) {
  $lines = Get-Content -Path $PSCommandPath -TotalCount 36
  foreach ($line in $lines) {
    Write-Host ($line -replace '^# ?','')
  }
  exit 0
}

function Join-Paths([string[]]$Parts) {
  $p = $Parts[0]
  for ($i = 1; $i -lt $Parts.Count; $i++) {
    $p = Join-Path $p $Parts[$i]
  }
  return $p
}

$Utf8NoBom = New-Object System.Text.UTF8Encoding($false)
$Repo = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$GlobalDir = Join-Paths @($Repo, 'templates', 'global')
$RulesTmpl = Join-Path $GlobalDir 'rules.md'
$VoiceTmpl = Join-Path $GlobalDir 'voice.md'
$SystemTmpl = Join-Path $GlobalDir 'system.md'
$StateDir = Join-Paths @($HOME, '.config', 'denny-skills')
$SystemFile = Join-Path $StateDir 'system.md'
$HashesFile = Join-Path $StateDir '.managed-hashes.tsv'
$BackupRoot = Join-Path $Repo 'backup'

$Dests = @(
  (Join-Paths @($HOME, '.claude', 'skills')),
  (Join-Paths @($HOME, '.agents', 'skills'))
)
# Antigravity reads global skills from .gemini\config\skills. Linked only on a machine that has it.
if (Test-Path (Join-Path $HOME '.gemini') -PathType Container) {
  $Dests += (Join-Paths @($HOME, '.gemini', 'config', 'skills'))
}

function Write-Stderr([string]$Message) {
  [Console]::Error.WriteLine($Message)
}

function Read-Utf8Text([string]$Path) {
  return [System.IO.File]::ReadAllText($Path, $Utf8NoBom)
}

function Write-Utf8Text([string]$Path, [string]$Content) {
  $parent = Split-Path $Path -Parent
  if ($parent) { New-Item -ItemType Directory -Path $parent -Force | Out-Null }
  [System.IO.File]::WriteAllText($Path, $Content, $Utf8NoBom)
}

function Get-Sha256File([string]$Path) {
  return (Get-FileHash -Algorithm SHA256 -Path $Path).Hash.ToLowerInvariant()
}

function Get-Sha256String([string]$Text) {
  $sha = [System.Security.Cryptography.SHA256]::Create()
  try {
    $bytes = $Utf8NoBom.GetBytes($Text)
    $hashBytes = $sha.ComputeHash($bytes)
    return ([System.BitConverter]::ToString($hashBytes) -replace '-', '').ToLowerInvariant()
  } finally {
    $sha.Dispose()
  }
}

function Get-Utf8ByteCount([string]$Text) {
  return $Utf8NoBom.GetByteCount($Text)
}

function Get-LineCount([string]$Text) {
  if ([string]::IsNullOrEmpty($Text)) { return 0 }
  $norm = $Text -replace "`r`n", "`n"
  $matches = [regex]::Matches($norm, "`n")
  $count = $matches.Count
  if (-not $norm.EndsWith("`n")) { $count++ }
  return $count
}

function Trim-TrailingBlanks([string]$Text) {
  $norm = $Text -replace "`r`n", "`n"
  $lines = $norm.Split([char]"`n")
  $last = $lines.Count - 1
  while ($last -ge 0 -and $lines[$last] -match '^\s*$') { $last-- }
  if ($last -lt 0) { return '' }
  return ($lines[0..$last] -join "`n")
}

# ---- backup helpers ---------------------------------------------------------
# Created lazily on the first item actually saved, so a no-op run leaves no
# empty directory behind.
$script:BackupDir = $null
$script:BackupCount = 0

function Ensure-BackupDir {
  if ($script:BackupDir) { return }
  $base = Join-Path $BackupRoot (Get-Date -Format 'yyyyMMdd-HHmmss')
  # Two runs inside the same second must not share a directory: the second
  # would truncate the first's manifest and orphan everything it had saved.
  $stamp = $base; $n = 1
  while (Test-Path $stamp) { $stamp = "$base-$n"; $n++ }
  $script:BackupDir = $stamp
  New-Item -ItemType Directory -Path (Join-Path $stamp 'files') -Force | Out-Null
  New-Item -ItemType Directory -Path (Join-Path $stamp 'dirs')  -Force | Out-Null
  Write-Utf8Text (Join-Path $stamp 'MANIFEST.tsv') ''
}

function Save-BackupFile([string]$Src) {
  if (-not (Test-Path $Src -PathType Leaf)) { return }
  Ensure-BackupDir
  $script:BackupCount++
  $slot = Join-Path 'files' ('{0:d3}-{1}' -f $script:BackupCount, (Split-Path $Src -Leaf))
  Copy-Item $Src (Join-Path $script:BackupDir $slot) -Force
  [System.IO.File]::AppendAllText((Join-Path $script:BackupDir 'MANIFEST.tsv'), "FILE`t$Src`t$slot`n", $Utf8NoBom)
}

function Save-BackupDir([string]$Src) {
  if (-not (Test-Path $Src -PathType Container)) { return }
  Ensure-BackupDir
  $script:BackupCount++
  $slot = Join-Path 'dirs' ('{0:d3}-{1}' -f $script:BackupCount, (Split-Path $Src -Leaf))
  Copy-Item $Src (Join-Path $script:BackupDir $slot) -Recurse -Force
  [System.IO.File]::AppendAllText((Join-Path $script:BackupDir 'MANIFEST.tsv'), "DIR`t$Src`t$slot`n", $Utf8NoBom)
}

# Save a rendered expected copy alongside a backup for diff inspection.
# Not recorded in MANIFEST.tsv so -Restore never touches it.
function Save-ExpectedCopy([string]$Label, [string]$Content) {
  Ensure-BackupDir
  $expDir = Join-Path $script:BackupDir 'expected'
  New-Item -ItemType Directory -Path $expDir -Force | Out-Null
  $out = Join-Path $expDir $Label
  Write-Utf8Text $out $Content
  return $out
}

function Read-Manifest([string]$Dir) {
  $mf = Join-Path $Dir 'MANIFEST.tsv'
  Get-Content $mf | Where-Object { $_ -match "`t" } | ForEach-Object {
    $p = $_ -split "`t"
    [pscustomobject]@{ Kind = $p[0]; Original = $p[1]; Slot = $p[2] }
  }
}

function Show-Backups {
  if (-not (Test-Path $BackupRoot) -or -not (Get-ChildItem $BackupRoot -Directory -EA SilentlyContinue)) {
    Write-Host "No backups yet. One is written the first time an install replaces something."
    return
  }
  Write-Host "Backups in ${BackupRoot}:"
  foreach ($d in Get-ChildItem $BackupRoot -Directory | Sort-Object Name) {
    $mf = Join-Path $d.FullName 'MANIFEST.tsv'
    if (-not (Test-Path $mf)) { continue }
    $entries = @(Read-Manifest $d.FullName)
    $word = if ($entries.Count -eq 1) { 'item' } else { 'items' }
    Write-Host ("  {0,-20} {1} {2}" -f $d.Name, $entries.Count, $word)
    foreach ($e in $entries) { Write-Host ("      {0,-5} {1}" -f $e.Kind, $e.Original) }
  }
  Write-Host ""
  Write-Host "Restore one with: .\scripts\link-skills.ps1 -Restore <id>"
}

function Restore-Backup([string]$Id) {
  if (-not $Id) {
    Show-Backups
    Write-Host ""
    $Id = Read-Host "Which backup id?"
  }
  $dir = Join-Path $BackupRoot $Id
  if (-not (Test-Path (Join-Path $dir 'MANIFEST.tsv'))) {
    Write-Error "no backup '$Id' (looked for $(Join-Path $dir 'MANIFEST.tsv'))"
    exit 1
  }

  $entries = @(Read-Manifest $dir)
  Write-Host "This will put the following back, overwriting what is there now:"
  foreach ($e in $entries) { Write-Host ("  {0,-5} {1}" -f $e.Kind, $e.Original) }
  Write-Host ""
  $reply = Read-Host "Proceed? [y/N]"
  if ($reply -notmatch '^[yY]') { Write-Host "Nothing restored."; exit 0 }

  foreach ($e in $entries) {
    $parent = Split-Path $e.Original -Parent
    if ($parent) { New-Item -ItemType Directory -Path $parent -Force | Out-Null }
    $saved = Join-Path $dir $e.Slot
    if ($e.Kind -eq 'FILE') {
      Copy-Item $saved $e.Original -Force
      Write-Host "restored file $($e.Original)"
    } else {
      # Remove whatever occupies the path now, including a link the
      # installer put there, then put the saved directory back.
      if (Test-Path $e.Original) {
        $item = Get-Item $e.Original -Force
        if ($item.LinkType) { $item.Delete() } else { Remove-Item $e.Original -Recurse -Force }
      }
      Copy-Item $saved $e.Original -Recurse -Force
      Write-Host "restored dir  $($e.Original)"
    }
  }
  Write-Host ""
  Write-Host "Restored from $dir"
  Write-Host "Re-run .\scripts\link-skills.ps1 when you want the skills linked again."
}

if ($ListBackups) { Show-Backups; exit 0 }
if ($PSBoundParameters.ContainsKey('Restore')) { Restore-Backup $Restore; exit 0 }

# ---- managed hash tracking --------------------------------------------------
function Get-ManagedHash([string]$Target) {
  if (-not (Test-Path $HashesFile -PathType Leaf)) { return $null }
  $found = $null
  foreach ($line in (Get-Content $HashesFile)) {
    $parts = $line -split "`t", 2
    if ($parts.Count -eq 2 -and $parts[0] -eq $Target) {
      $found = $parts[1]
    }
  }
  return $found
}

function Set-ManagedHash([string]$Target, [string]$Hash) {
  New-Item -ItemType Directory -Path $StateDir -Force | Out-Null
  $kept = New-Object System.Collections.Generic.List[string]
  if (Test-Path $HashesFile -PathType Leaf) {
    foreach ($line in (Get-Content $HashesFile)) {
      $parts = $line -split "`t", 2
      if ($parts.Count -eq 2 -and $parts[0] -ne $Target) {
        $kept.Add($line)
      }
    }
  }
  $kept.Add("$Target`t$Hash")
  $tmp = Join-Path $StateDir (".managed-hashes.tsv.tmp.$PID")
  Write-Utf8Text $tmp (($kept -join "`n") + "`n")
  Move-Item -Path $tmp -Destination $HashesFile -Force
}

# ---- global template rendering ----------------------------------------------
function Render-Inline([string]$SysText) {
  $rules = Trim-TrailingBlanks (Read-Utf8Text $RulesTmpl)
  $voice = Trim-TrailingBlanks (Read-Utf8Text $VoiceTmpl)
  $sys = Trim-TrailingBlanks $SysText
  $header = @(
    '<!-- Generated by denny-skills (scripts/link-skills.ps1). Do not edit directly.',
    "     Edit team rules in $Repo/templates/global/{rules,voice}.md",
    '     Edit machine-specific notes in ~/.config/denny-skills/system.md',
    '     Re-run scripts/link-skills.ps1 after editing any source file. -->'
  ) -join "`n"
  return "$header`n`n$rules`n`n---`n`n$voice`n`n---`n`n$sys`n"
}

function Render-Claude([string]$SysText) {
  if ($Inline) { return (Render-Inline $SysText) }
  $repoEscaped = ($Repo -replace '\\', '/') -replace ' ', '\ '
  $lines = @(
    '<!-- Generated by denny-skills (scripts/link-skills.ps1). Do not edit directly.',
    "     Edit team rules in $Repo/templates/global/{rules,voice}.md",
    '     Edit machine-specific notes in ~/.config/denny-skills/system.md -->',
    "@$repoEscaped/templates/global/rules.md",
    "@$repoEscaped/templates/global/voice.md",
    '@~/.config/denny-skills/system.md'
  )
  return ($lines -join "`n") + "`n"
}

function Test-AntigravityUsesIncludes {
  if ($Inline) { return $false }
  $homeNorm = ($HOME -replace '\\', '/').TrimEnd('/')
  $repoNorm = ($Repo -replace '\\', '/').TrimEnd('/')
  if (-not $repoNorm.StartsWith("$homeNorm/", [System.StringComparison]::OrdinalIgnoreCase)) {
    return $false
  }
  $rel = $repoNorm.Substring($homeNorm.Length + 1)
  if ($rel -match '\s') { return $false }
  return $true
}

function Render-Antigravity([string]$SysText) {
  if (Test-AntigravityUsesIncludes) {
    $homeNorm = ($HOME -replace '\\', '/').TrimEnd('/')
    $repoNorm = ($Repo -replace '\\', '/').TrimEnd('/')
    $rel = $repoNorm.Substring($homeNorm.Length + 1)
    $repoTilde = "~/$rel"
    $lines = @(
      '<!-- Generated by denny-skills (scripts/link-skills.ps1). Do not edit directly.',
      "     Edit team rules in $Repo/templates/global/{rules,voice}.md",
      '     Edit machine-specific notes in ~/.config/denny-skills/system.md -->',
      "@[Global Rules]($repoTilde/templates/global/rules.md)",
      "@[Voice and Style]($repoTilde/templates/global/voice.md)",
      '@[System Notes](~/.config/denny-skills/system.md)'
    )
    return ($lines -join "`n") + "`n"
  }
  return (Render-Inline $SysText)
}

function Render-ForHarness([string]$Harness, [string]$SysText) {
  switch ($Harness) {
    'claude'      { return (Render-Claude $SysText) }
    'codex'       { return (Render-Inline $SysText) }
    'antigravity' { return (Render-Antigravity $SysText) }
  }
}

# ---- migration helpers (## Machine-specific notes) --------------------------
function Test-HasMachineNotes([string]$Path) {
  if (-not (Test-Path $Path -PathType Leaf)) { return $false }
  $text = Read-Utf8Text $Path
  return ($text -match '(?m)^##[ \t]+[Mm]achine-specific notes([ \t]|$|\r?$)')
}

function Extract-MachineNotes([string]$Path) {
  $norm = (Read-Utf8Text $Path) -replace "`r`n", "`n"
  $lines = $norm.Split([char]"`n")
  $out = New-Object System.Collections.Generic.List[string]
  $found = $false
  foreach ($line in $lines) {
    if (-not $found) {
      if ($line -match '^##[ \t]+[Mm]achine-specific notes([ \t]|$)') {
        $found = $true
        $out.Add('# Machine-specific notes')
      }
    } else {
      $out.Add($line)
    }
  }
  if (-not $found) { return '' }
  return (Trim-TrailingBlanks ($out -join "`n")) + "`n"
}

function Get-MeaningfulNotesLines([string]$Text) {
  $norm = $Text -replace "`r`n", "`n"
  $withoutHeading = $norm -replace '(?m)\A#{1,2}[ \t]+[Mm]achine-specific notes[^\n]*\n?', ''
  $noComments = [regex]::Replace($withoutHeading, '<!--[\s\S]*?-->', '')
  $result = New-Object System.Collections.Generic.List[string]
  foreach ($line in ($noComments -split "`n")) {
    $trimmed = $line.Trim()
    if ($trimmed.Length -gt 0) {
      $result.Add($trimmed)
    }
  }
  return ,$result.ToArray()
}

function Report-DifferingNotes([string]$BaseText, [string]$OtherFile) {
  $baseSet = New-Object 'System.Collections.Generic.HashSet[string]'
  foreach ($l in (Get-MeaningfulNotesLines $BaseText)) { [void]$baseSet.Add($l) }
  $otherSection = Extract-MachineNotes $OtherFile
  $diff = New-Object System.Collections.Generic.List[string]
  foreach ($l in (Get-MeaningfulNotesLines $otherSection)) {
    if (-not $baseSet.Contains($l)) { $diff.Add($l) }
  }
  if ($diff.Count -gt 0) {
    Write-Stderr "note: differing lines in ## Machine-specific notes from $OtherFile (not copied to $SystemFile):"
    foreach ($l in $diff) { Write-Stderr "  $l" }
    Write-Stderr "      Review and add any you want to keep to $SystemFile."
  }
}

# ---- diagnostics and hazard checks ------------------------------------------
function Invoke-HazardChecks([string]$SysText) {
  $rulesText = Read-Utf8Text $RulesTmpl
  $voiceText = Read-Utf8Text $VoiceTmpl
  $rulesLines = Get-LineCount $rulesText
  $voiceLines = Get-LineCount $voiceText
  $sysLines = Get-LineCount $SysText
  $inlineText = Render-Inline $SysText
  $inlineBytes = Get-Utf8ByteCount $inlineText
  $inlineLines = Get-LineCount $inlineText

  # Claude 200-line soft target
  if ($Inline) {
    if ($inlineLines -gt 200) {
      Write-Stderr "warning: Claude Code inline file is $inlineLines lines (> 200-line soft target)."
    }
  } else {
    if ($rulesLines -gt 200) {
      Write-Stderr "warning: templates/global/rules.md is $rulesLines lines (> Claude Code 200-line soft target)."
    }
    if ($voiceLines -gt 200) {
      Write-Stderr "warning: templates/global/voice.md is $voiceLines lines (> Claude Code 200-line soft target)."
    }
    if ($sysLines -gt 200) {
      Write-Stderr "warning: $SystemFile is $sysLines lines (> Claude Code 200-line soft target)."
    }
  }

  # Codex size caps (default project_doc_max_bytes is 32 KiB = 32768 bytes)
  $codexDir = Join-Path $HOME '.codex'
  if (Test-Path $codexDir -PathType Container) {
    $codexBytes = $inlineBytes
    $liveCodex = Join-Path $codexDir 'AGENTS.md'
    if (Test-Path $liveCodex -PathType Leaf) {
      $liveBytes = (Get-Item $liveCodex).Length
      if ($liveBytes -gt $codexBytes) { $codexBytes = $liveBytes }
    }
    if ($codexBytes -ge 32768) {
      Write-Stderr "warning: Codex global file is $codexBytes bytes (>= 32 KiB default project_doc_max_bytes cap); Codex will truncate. Raise project_doc_max_bytes (e.g. project_doc_max_bytes = 65536) in ~/.codex/config.toml or trim $SystemFile."
    } elseif ($codexBytes -ge 28672) {
      Write-Stderr "warning: Codex global file is $codexBytes bytes (nearing the 32 KiB default project_doc_max_bytes cap). Set project_doc_max_bytes = 65536 in ~/.codex/config.toml to avoid truncation."
    } elseif ($codexBytes -gt 16384) {
      Write-Stderr "warning: Codex global file is $codexBytes bytes (> 16 KiB, over half of Codex's default 32 KiB project_doc_max_bytes cap). Set project_doc_max_bytes = 65536 in ~/.codex/config.toml if your repos have large AGENTS.md files."
    }
  }

  # Antigravity 24,000-byte per-file cap after @[label](path) expansion
  $geminiDir = Join-Path $HOME '.gemini'
  if (Test-Path $geminiDir -PathType Container) {
    $agyBytes = if (Test-AntigravityUsesIncludes) {
      (Get-Utf8ByteCount $rulesText) + (Get-Utf8ByteCount $voiceText) + (Get-Utf8ByteCount $SysText)
    } else {
      $inlineBytes
    }
    if ($agyBytes -ge 24000) {
      Write-Stderr "warning: Antigravity expanded global rules are $agyBytes bytes (>= 24,000-byte per-file limit); Antigravity will truncate."
    } elseif ($agyBytes -gt 20000) {
      Write-Stderr "warning: Antigravity expanded global rules are $agyBytes bytes (approaching the 24,000-byte per-file limit)."
    }
  }

  # Hazard: non-empty ~/.codex/AGENTS.override.md shadows ~/.codex/AGENTS.md
  $codexOverride = Join-Paths @($HOME, '.codex', 'AGENTS.override.md')
  if ((Test-Path $codexOverride -PathType Leaf) -and ((Get-Item $codexOverride).Length -gt 0)) {
    Write-Stderr "warning: $codexOverride exists and is non-empty; Codex loads it instead of $(Join-Paths @($HOME, '.codex', 'AGENTS.md'))."
  }

  # Hazard: multiple Antigravity global files load cumulatively
  $agyCandidates = @(
    (Join-Paths @($HOME, '.gemini', 'GEMINI.md')),
    (Join-Paths @($HOME, '.gemini', 'AGENTS.md')),
    (Join-Paths @($HOME, '.gemini', 'config', 'AGENTS.md')),
    (Join-Paths @($HOME, '.gemini', 'config', 'GEMINI.md'))
  )
  $agyFound = @($agyCandidates | Where-Object { Test-Path $_ })
  if ($agyFound.Count -gt 1) {
    Write-Stderr "warning: multiple Antigravity global files exist ($($agyFound -join ', ')); Antigravity loads them cumulatively and may double-inject instructions."
  }
}

function Invoke-Check {
  if (Test-Path $SystemFile -PathType Leaf) {
    $sysText = Read-Utf8Text $SystemFile
    $sysStatus = 'present'
  } else {
    $sysText = Read-Utf8Text $SystemTmpl
    $sysStatus = 'missing (would be created from templates/global/system.md)'
  }

  Write-Host "Global instructions check (read-only):"
  Write-Host "  system.md: $sysStatus ($SystemFile)"

  $rows = @(
    @{ Name = 'claude';      Target = (Join-Paths @($HOME, '.claude', 'CLAUDE.md'));           Present = $true;                                                        Mode = $(if ($Inline) { 'inline' } else { '@ imports' }) },
    @{ Name = 'codex';       Target = (Join-Paths @($HOME, '.codex', 'AGENTS.md'));            Present = (Test-Path (Join-Path $HOME '.codex') -PathType Container);   Mode = 'inline' },
    @{ Name = 'antigravity'; Target = (Join-Paths @($HOME, '.gemini', 'config', 'GEMINI.md')); Present = (Test-Path (Join-Path $HOME '.gemini') -PathType Container);  Mode = $(if (Test-AntigravityUsesIncludes) { '@[label](path)' } else { 'inline' }) }
  )

  foreach ($row in $rows) {
    if (-not $row.Present) {
      $missingDir = if ($row.Name -eq 'codex') { '~/.codex' } else { '~/.gemini' }
      Write-Host ("  {0,-12} skipped ($missingDir not present)" -f "$($row.Name):")
      continue
    }
    $expected = Render-ForHarness $row.Name $sysText
    $expectedHash = Get-Sha256String $expected
    if (-not (Test-Path $row.Target)) {
      $status = 'missing'
    } else {
      $targetHash = Get-Sha256File $row.Target
      $recordedHash = Get-ManagedHash $row.Target
      if ($targetHash -eq $expectedHash) {
        $status = 'up-to-date'
      } elseif ($recordedHash -and $targetHash -eq $recordedHash) {
        $status = 'needs-regen'
      } elseif ($recordedHash) {
        $status = 'drifted (hand-edited)'
      } else {
        $status = 'drifted (unmanaged)'
      }
    }
    Write-Host ("  {0,-12} {1,-22} {2} [{3}]" -f "$($row.Name):", $status, $row.Target, $row.Mode)
  }

  $rulesText = Read-Utf8Text $RulesTmpl
  $voiceText = Read-Utf8Text $VoiceTmpl
  $inlineText = Render-Inline $sysText
  $inlineBytes = Get-Utf8ByteCount $inlineText
  $inlineLines = Get-LineCount $inlineText
  $rulesBytes = Get-Utf8ByteCount $rulesText
  $voiceBytes = Get-Utf8ByteCount $voiceText
  $sysBytes = Get-Utf8ByteCount $sysText
  $agyBytes = $rulesBytes + $voiceBytes + $sysBytes

  Write-Host ""
  Write-Host "Resolved sizes:"
  Write-Host "  rules.md:    $(Get-LineCount $rulesText) lines, $rulesBytes bytes"
  Write-Host "  voice.md:    $(Get-LineCount $voiceText) lines, $voiceBytes bytes"
  Write-Host "  system.md:   $(Get-LineCount $sysText) lines, $sysBytes bytes"
  Write-Host "  Codex cap:   $inlineBytes / 32768 bytes ($inlineLines lines)"
  Write-Host "  Agy cap:     $agyBytes / 24000 bytes (expanded payload)"

  Invoke-HazardChecks $sysText
}

if ($Check) { Invoke-Check; exit 0 }

# ---- link the skills --------------------------------------------------------
$skills = Get-ChildItem -Path (Join-Path $Repo 'skills') -Recurse -Filter 'SKILL.md' |
  Where-Object { $_.FullName -notmatch '[\\/]node_modules[\\/]' -and $_.FullName -notmatch '[\\/]deprecated[\\/]' } |
  ForEach-Object { $_.Directory }

$useSymlink = ($IsLinux -or $IsMacOS)

foreach ($dest in $Dests) {
  if (Test-Path $dest) {
    $item = Get-Item $dest -Force
    if ($item.LinkType -and $item.Target -and ($item.Target -like "$Repo*")) {
      Write-Error "$dest is a link into this repo ($($item.Target)). Remove it and re-run; the script will recreate it as a real directory."
      exit 1
    }
  }
  if (-not $DryRun) {
    New-Item -ItemType Directory -Path $dest -Force | Out-Null
  }

  foreach ($src in $skills) {
    $target = Join-Path $dest $src.Name
    if ($DryRun) {
      if (Test-Path $target) {
        $existing = Get-Item $target -Force
        if (-not $existing.LinkType) {
          Write-Host "[dry-run] would back up dir $target and link $($src.Name) -> $($src.FullName) ($dest)"
          continue
        }
      }
      Write-Host "[dry-run] would link $($src.Name) -> $($src.FullName) ($dest)"
      continue
    }

    if (Test-Path $target) {
      $existing = Get-Item $target -Force
      if ($existing.LinkType) {
        $existing.Delete()
      } else {
        # A real directory here is someone's own copy of a skill. Save it
        # before replacing it, or the install destroys their work.
        Save-BackupDir $target
        Remove-Item $target -Recurse -Force
      }
    }
    $linkType = if ($useSymlink) { 'SymbolicLink' } else { 'Junction' }
    New-Item -ItemType $linkType -Path $target -Target $src.FullName | Out-Null
    Write-Host "linked $($src.Name) -> $($src.FullName) ($dest)"
  }
}

# ---- machine-specific notes ($HOME/.config/denny-skills/system.md) ----------
$sysText = ''
if ($MigrateGlobals) {
  $candidates = @(
    (Join-Paths @($HOME, '.claude', 'CLAUDE.md')),
    (Join-Paths @($HOME, '.codex', 'AGENTS.md')),
    (Join-Paths @($HOME, '.gemini', 'config', 'GEMINI.md'))
  )
  $primary = $null
  $primaryHasContent = 0
  $primaryMtime = [datetime]::MinValue

  foreach ($cand in $candidates) {
    if (-not (Test-HasMachineNotes $cand)) { continue }
    $candSection = Extract-MachineNotes $cand
    $candMeaningful = Get-MeaningfulNotesLines $candSection
    $candHasContent = if ($candMeaningful.Count -gt 0) { 1 } else { 0 }
    $candMtime = (Get-Item $cand).LastWriteTimeUtc

    if (-not $primary) {
      $primary = $cand; $primaryHasContent = $candHasContent; $primaryMtime = $candMtime
    } elseif ($candHasContent -gt $primaryHasContent) {
      $primary = $cand; $primaryHasContent = $candHasContent; $primaryMtime = $candMtime
    } elseif ($candHasContent -eq $primaryHasContent -and $candMtime -gt $primaryMtime) {
      $primary = $cand; $primaryHasContent = $candHasContent; $primaryMtime = $candMtime
    }
  }

  if (Test-Path $SystemFile -PathType Leaf) {
    $sysText = Read-Utf8Text $SystemFile
    if ($DryRun) {
      Write-Host "[dry-run] would keep existing machine notes ($SystemFile)"
    } else {
      Write-Host "kept existing machine notes ($SystemFile)"
    }
    foreach ($cand in $candidates) {
      if (Test-HasMachineNotes $cand) { Report-DifferingNotes $sysText $cand }
    }
  } elseif ($primary -and $primaryHasContent -eq 1) {
    $sysText = Extract-MachineNotes $primary
    if ($DryRun) {
      Write-Host "[dry-run] would extract ## Machine-specific notes from $primary -> $SystemFile"
    } else {
      Write-Utf8Text $SystemFile $sysText
      Write-Host "migrated machine notes from $primary -> $SystemFile"
    }
    foreach ($cand in $candidates) {
      if ($cand -eq $primary) { continue }
      if (Test-HasMachineNotes $cand) { Report-DifferingNotes $sysText $cand }
    }
  } else {
    $sysText = Read-Utf8Text $SystemTmpl
    if ($DryRun) {
      Write-Host "[dry-run] would create machine notes from templates/global/system.md -> $SystemFile"
    } else {
      Write-Utf8Text $SystemFile $sysText
      Write-Host "installed machine notes -> $SystemFile"
    }
  }
} else {
  if (Test-Path $SystemFile -PathType Leaf) {
    $sysText = Read-Utf8Text $SystemFile
    if ($DryRun) {
      Write-Host "[dry-run] would keep existing machine notes ($SystemFile)"
    }
  } else {
    $sysText = Read-Utf8Text $SystemTmpl
    if ($DryRun) {
      Write-Host "[dry-run] would create machine notes from templates/global/system.md -> $SystemFile"
    } else {
      Write-Utf8Text $SystemFile $sysText
      Write-Host "installed machine notes -> $SystemFile"
    }
  }
}

# ---- global instructions per harness ----------------------------------------
$globalTargets = New-Object System.Collections.Generic.List[object]
$globalTargets.Add(@{ Harness = 'claude'; Target = (Join-Paths @($HOME, '.claude', 'CLAUDE.md')) })
if (Test-Path (Join-Path $HOME '.codex') -PathType Container) {
  $globalTargets.Add(@{ Harness = 'codex'; Target = (Join-Paths @($HOME, '.codex', 'AGENTS.md')) })
}
if (Test-Path (Join-Path $HOME '.gemini') -PathType Container) {
  $globalTargets.Add(@{ Harness = 'antigravity'; Target = (Join-Paths @($HOME, '.gemini', 'config', 'GEMINI.md')) })
}

foreach ($entry in $globalTargets) {
  $harness = $entry.Harness
  $target = $entry.Target
  $expected = Render-ForHarness $harness $sysText
  $expectedHash = Get-Sha256String $expected

  if (-not (Test-Path $target)) {
    if ($DryRun) {
      Write-Host "[dry-run] would install global rules ($harness) -> $target"
    } else {
      Write-Utf8Text $target $expected
      Set-ManagedHash $target $expectedHash
      Write-Host "installed global rules -> $target"
    }
    continue
  }

  $targetHash = Get-Sha256File $target
  $recordedHash = Get-ManagedHash $target

  if ($targetHash -eq $expectedHash) {
    if ($DryRun) {
      Write-Host "[dry-run] global rules up to date ($target)"
    } else {
      if ($recordedHash -ne $expectedHash) {
        Set-ManagedHash $target $expectedHash
      }
      Write-Host "global rules up to date ($target)"
    }
    continue
  }

  if ($recordedHash -and $targetHash -eq $recordedHash) {
    if ($DryRun) {
      Write-Host "[dry-run] would back up and update global rules ($harness) -> $target"
    } else {
      Save-BackupFile $target
      Write-Utf8Text $target $expected
      Set-ManagedHash $target $expectedHash
      Write-Host "updated global rules -> $target"
    }
    continue
  }

  $reason = if ($recordedHash) { 'hand-edited' } else { 'unmanaged' }
  if ($MigrateGlobals -or $ForceGlobals) {
    if ($DryRun) {
      Write-Host "[dry-run] would back up and replace $reason global rules ($harness) -> $target"
    } else {
      Save-BackupFile $target
      Write-Utf8Text $target $expected
      Set-ManagedHash $target $expectedHash
      Write-Host "updated global rules -> $target (replaced $reason copy; backup saved)"
    }
  } else {
    if ($DryRun) {
      Write-Stderr "[dry-run] would refuse to overwrite $target ($reason; differs from generated global rules)"
    } else {
      Save-BackupFile $target
      $expectedSaved = Save-ExpectedCopy ("$harness-$(Split-Path $target -Leaf)") $expected
      Write-Stderr "note: $target is $reason and differs from generated global rules; not overwritten."
      Write-Stderr "      Compare: git diff --no-index -- `"$expectedSaved`" `"$target`""
      Write-Stderr "      Move machine notes into $SystemFile, then run:"
      Write-Stderr "        .\scripts\link-skills.ps1 -MigrateGlobals"
      Write-Stderr "        .\scripts\link-skills.ps1 -ForceGlobals"
    }
  }
}

# ---- hazard checks ----------------------------------------------------------
Invoke-HazardChecks $sysText

# ---- report -----------------------------------------------------------------
Write-Host ""
if ($DryRun) {
  Write-Host "Dry run complete; nothing was written."
} elseif ($script:BackupDir) {
  Write-Host "Backed up $($script:BackupCount) item(s) this run:"
  Write-Host "  $($script:BackupDir)"
  Write-Host "Undo with: .\scripts\link-skills.ps1 -Restore $(Split-Path $script:BackupDir -Leaf)"
  Write-Host "See all:   .\scripts\link-skills.ps1 -ListBackups"
} else {
  Write-Host "Nothing needed backing up this run."
}
