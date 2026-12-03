# Extract candidate user-visible English strings from the NX Redux tree.
#
# Why: this fork translates at draw time (workspace/all/common/i18n.c), so the
# translation file is keyed by the English string itself. To build that file we
# need the inventory of literals that can reach the screen.
#
# Usage (from the repo root):
#   powershell -ExecutionPolicy Bypass -File tools/i18n/extract_strings.ps1
#   powershell -ExecutionPolicy Bypass -File tools/i18n/extract_strings.ps1 -Out i18n_candidates.txt
#
# Output: TSV, "<count>\t<literal>\t<first file>", sorted by count then literal.

param(
	[string]$Root = ".",
	[string]$Out = "i18n_candidates.txt"
)

$ErrorActionPreference = "Stop"

# Directories that are third party, generated, or never draw UI text.
$skipDirs = @(
	"cores", "mbedtls", "cjson", "libpng", "zlib", "libgametimedb",
	"drastic", "prebuilts", "node_modules", "build", "_unmaintained",
	"tests", "test", "include", "ffplay", "opusfile", "ffmpeg", "SDL2", "libmsettings"
)

function Test-SkipPath([string]$p) {
	foreach ($d in $skipDirs) {
		if ($p -match "[\\/]$([regex]::Escape($d))[\\/]") { return $true }
	}
	return $false
}

# Literals that are clearly not UI text: paths, format-only, identifiers, log tags.
function Test-Keep([string]$s) {
	if ($s.Length -lt 2) { return $false }
	if ($s -notmatch "[A-Za-z]") { return $false }              # no letters at all
	if ($s -match "^[\s]*$") { return $false }
	if ($s -match "[\\/]") { return $false }                    # paths, URLs
	if ($s -match "^%[-0-9.#+ ]*[a-zA-Z]+$") { return $false }  # "%s" / "%d\n"
	if ($s -match "^[A-Za-z0-9_.-]+$" -and $s -notmatch " ") {
		# single-token identifiers, keys, extensions: keep only if it looks like a word
		# the UI would show (settings values, button names). Those are handled by an
		# explicit allow-list in the translation file instead.
		return $false
	}
	if ($s -match "^[A-Z][A-Z0-9_]+$") { return $false }        # CONSTANT_NAMES
	if ($s -match "^--") { return $false }                      # argv flags
	if ($s -match "^#") { return $false }
	if ($s -match "[{}<>]") { return $false }
	if ($s -match "^\s*-") { return $false }
	return $true
}

$files = Get-ChildItem -Path $Root -Recurse -File -Include *.c, *.h, *.cpp, *.sh, *.py |
	Where-Object { -not (Test-SkipPath $_.FullName) }

$counts = @{}
$firstFile = @{}
$stringRe = [regex]'"((?:\\.|[^"\\])*)"'

foreach ($f in $files) {
	# Only C-family sources: shell scripts are handled by the dialog pass below.
	if ($f.Extension -ne ".c" -and $f.Extension -ne ".h" -and $f.Extension -ne ".cpp") { continue }
	$lines = Get-Content -LiteralPath $f.FullName -Encoding UTF8 -ErrorAction SilentlyContinue
	if ($null -eq $lines) { continue }
	$lineNo = 0
	foreach ($line in $lines) {
		$lineNo++
		if ($line -match '^\s*#\s*include') { continue }
		foreach ($m in $stringRe.Matches($line)) {
			$s = $m.Groups[1].Value
			# unescape the sequences that change what the user sees
			$s = $s -replace '\\n', ' ' -replace '\\t', ' ' -replace '\\"', '"'
			$s = $s.Trim()
			if (-not (Test-Keep $s)) { continue }
			$prev = 0
			if ($counts.ContainsKey($s)) { $prev = $counts[$s] }
			$counts[$s] = 1 + $prev
			if (-not $firstFile.ContainsKey($s)) {
				$rel = Resolve-Path -LiteralPath $f.FullName -Relative
				$firstFile[$s] = "$rel`:$lineNo"
			}
		}
	}
}

$rows = $counts.GetEnumerator() |
	Sort-Object -Property @{ Expression = { $_.Value }; Descending = $true }, @{ Expression = { $_.Key } } |
	ForEach-Object { "$($_.Value)`t$($_.Key)`t$($firstFile[$_.Key])" }

$outPath = Join-Path $Root $Out
$rows | Set-Content -LiteralPath $outPath -Encoding UTF8
Write-Output "wrote $($counts.Count) candidates to $outPath"
