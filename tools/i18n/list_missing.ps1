# List UI text that is still English (in the sources but not in the dictionary).
#
# Usage (from the repo root):
#   powershell -ExecutionPolicy Bypass -File tools/i18n/list_missing.ps1
#     -Dir workspace/all/settings        # optional: restrict to one area
#     -Limit 80
#
# Prints "<count>\t<text>", most frequent first: append the ones you want to
# skeleton/SYSTEM/i18n/zh_CN.lang and re-run check_lang.ps1.

param(
	[string]$Root = ".",
	[string]$Lang = "skeleton/SYSTEM/i18n/zh_CN.lang",
	[string]$Dir = "workspace/all",
	[string]$Limit = "120"
)

$ErrorActionPreference = "Stop"

$have = @{}
foreach ($line in Get-Content -LiteralPath (Join-Path $Root $Lang) -Encoding UTF8) {
	$t = $line.Trim()
	if (-not $t -or $t.StartsWith("#")) { continue }
	$i = $t.IndexOf("=")
	if ($i -lt 1) { continue }
	$have[$t.Substring(0, $i).Trim()] = $true
}

$skip = "tests|test|include|cores|mediaplayer|musicplayer|pico8native"
$litRe = [regex]'"((?:\\.|[^"\\])*)"'
$counts = @{}

$files = Get-ChildItem -Path (Join-Path $Root $Dir) -Recurse -File -Include *.c |
	Where-Object { $_.FullName -notmatch "[\\/]($skip)[\\/]" }

foreach ($f in $files) {
	foreach ($line in (Get-Content -LiteralPath $f.FullName -Encoding UTF8)) {
		if ($line -match 'LOG_(info|warn|error|debug)|\bprintf\b|^\s*//|^\s*\*') { continue }
		foreach ($m in $litRe.Matches($line)) {
			$s = $m.Groups[1].Value.Replace('\n', ' ').Replace('\"', '"').Trim()
			if ($s.Length -lt 3) { continue }
			if ($s -notmatch '[A-Za-z]') { continue }
			if ($s -match '[\\/]') { continue }
			if ($s -cmatch '^[a-z_]+$') { continue }
			if ($s -cmatch '%[-0-9.#]*[diouxXfs]$') { continue }
			if ($s -cmatch '\.(h|c|png|txt|sh|elf|pak|json|csv|cfg|md)$') { continue }
			if ($s -cmatch '[{}<>]') { continue }
			if ($have.ContainsKey($s)) { continue }
			$n = 0
			if ($counts.ContainsKey($s)) { $n = $counts[$s] }
			$counts[$s] = $n + 1
		}
	}
}

$rows = $counts.GetEnumerator() |
	Sort-Object -Property @{ Expression = { $_.Value }; Descending = $true }, @{ Expression = { $_.Key } } |
	Select-Object -First ([int]$Limit) |
	ForEach-Object { "$($_.Value)`t$($_.Key)" }

Write-Output "missing (top $Limit of $($counts.Count)):"
$rows | ForEach-Object { Write-Output $_ }
