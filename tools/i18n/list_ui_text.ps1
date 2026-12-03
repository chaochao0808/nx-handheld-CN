# List the multi-word English text that can reach the screen, for translation.
#
# The draw-time dictionary (workspace/all/common/api.c) is keyed by English text,
# so this narrows the tree down to what looks like UI copy: literals with a space,
# starting upper-case, not a log line, not a path, not a format string.
#
# Usage (from the repo root):
#   powershell -ExecutionPolicy Bypass -File tools/i18n/list_ui_text.ps1
# Output: i18n_ui.tsv  "<count>\t<text>"

param(
	[string]$Root = ".",
	[string]$Out = "i18n_ui.tsv"
)

$ErrorActionPreference = "Stop"

$skip = "tests|test|include|cores|mediaplayer|musicplayer|pico8native|libgametimedb|prebuilts"
$tech = "==|->|\.h$|\.c$|\.png|\.txt|\.sh$|\.elf|%[-0-9.#]*[diouxX]$|^[a-z]"

$files = Get-ChildItem -Path (Join-Path $Root "workspace/all") -Recurse -File -Include *.c |
	Where-Object { $_.FullName -notmatch "[\\/]($skip)[\\/]" }

$stringRe = [regex]'"((?:\\.|[^"\\])*)"'
$counts = @{}

foreach ($f in $files) {
	foreach ($line in (Get-Content -LiteralPath $f.FullName -Encoding UTF8)) {
		if ($line -match 'LOG_(info|warn|error|debug)|\bprintf\b|^\s*//|^\s*\*|^\s*/\*') { continue }
		foreach ($m in $stringRe.Matches($line)) {
			$s = $m.Groups[1].Value
			$s = $s.Replace('\n', ' ').Replace('\t', ' ').Replace('\"', '"')
			$s = $s.Trim()
			if ($s.Length -lt 4) { continue }
			if ($s.IndexOf(' ') -lt 0) { continue }       # multi-word only
			if ($s -cmatch '^[a-z]') { continue }         # identifiers, log tags (-cmatch: -match is case-insensitive)
			if ($s -match '[\u4e00-\u9fff]') { continue } # already translated
			if ($s -match '[\\/]') { continue }           # paths, URLs
			if ($s -cmatch $tech) { continue }
			if ($s -notmatch '[A-Za-z]') { continue }
			$n = 0
			if ($counts.ContainsKey($s)) { $n = $counts[$s] }
			$counts[$s] = $n + 1
		}
	}
}

$rows = $counts.GetEnumerator() |
	Sort-Object -Property @{ Expression = { $_.Value }; Descending = $true }, @{ Expression = { $_.Key } } |
	ForEach-Object { "$($_.Value)`t$($_.Key)" }

$path = Join-Path $Root $Out
$rows | Set-Content -LiteralPath $path -Encoding UTF8
Write-Output "wrote $($counts.Count) strings to $path"
