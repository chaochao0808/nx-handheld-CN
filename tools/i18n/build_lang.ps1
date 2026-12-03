# Seed a zh_CN dictionary from the NextUI-CN language file.
#
# NextUI-CN keys its strings semantically (settings=设置). NX Redux translates at
# draw time, so its keys are the English text itself. This script bridges the two:
# it normalises both sides ("Save State" / "save_state" -> "savestate",
# "common.back" -> "back") and emits exact "English=Chinese" pairs.
#
# Usage (from the repo root, NextUI-CN checked out next to this repo):
#   powershell -ExecutionPolicy Bypass -File tools/i18n/build_lang.ps1
#     -CnLang ..\NextUI-CN-main\workspace\i18n\locales\zh_CN.lang
#
# Outputs:
#   i18n_matched.tsv    English<TAB>Chinese<TAB>source key
#   i18n_unmatched.tsv  count<TAB>English<TAB>first file  (UI files only)

param(
	[string]$Root = ".",
	[string]$CnLang = "..\NextUI-CN-main\workspace\i18n\locales\zh_CN.lang",
	[string]$Candidates = "i18n_candidates.txt"
)

$ErrorActionPreference = "Stop"

function Get-Norm([string]$s) {
	# lowercase, keep only letters and digits: "Save State" -> "savestate"
	return ($s.ToLower() -replace "[^a-z0-9]", "")
}

# ---- 1. read the NextUI-CN language file -------------------------------------
$cn = @{}
if (Test-Path -LiteralPath $CnLang) {
	foreach ($line in Get-Content -LiteralPath $CnLang -Encoding UTF8) {
		$t = $line.Trim()
		if (-not $t -or $t.StartsWith("#")) { continue }
		$i = $t.IndexOf("=")
		if ($i -lt 1) { continue }
		$k = $t.Substring(0, $i).Trim()
		$v = $t.Substring($i + 1).Trim()
		if (-not $v) { continue }
		# index the full key and its last dotted segment
		$n = Get-Norm $k
		if ($n) { $cn[$n] = $v }
		$dot = $k.LastIndexOf(".")
		if ($dot -gt 0) {
			$n2 = Get-Norm $k.Substring($dot + 1)
			if ($n2 -and -not $cn.ContainsKey($n2)) { $cn[$n2] = $v }
		}
	}
}
Write-Output "language entries indexed: $($cn.Count)"

# ---- 2. walk the candidates ---------------------------------------------------
$uiDirs = "common|nextui|settings|minarch|battery|clock|files|input|ledcontrol|gametime|bootlogo|scraper|netplay|sync|usblink|imageviewer|extras|poweroff_next|audiomon|osdctl|osdmusic|show2|emu-options"

$matched = New-Object System.Collections.Generic.List[string]
$unmatched = New-Object System.Collections.Generic.List[string]
$seen = @{}

foreach ($line in Get-Content -LiteralPath (Join-Path $Root $Candidates) -Encoding UTF8) {
	if (-not $line.Trim()) { continue }
	$parts = $line.Split("`t")
	if ($parts.Count -lt 3) { continue }
	$count = [int]$parts[0]
	$text = $parts[1]
	$where = $parts[2]

	$n = Get-Norm $text
	if (-not $n) { continue }
	if ($cn.ContainsKey($n)) {
		if (-not $seen.ContainsKey($text)) {
			$seen[$text] = $true
			$matched.Add("$text`t$($cn[$n])`t$n")
		}
		continue
	}
	# only UI-bearing files go to the manual queue
	if ($where -notmatch "[\\/]($uiDirs)[\\/]") { continue }
	if ($seen.ContainsKey($text)) { continue }
	$seen[$text] = $true
	$unmatched.Add("$count`t$text`t$where")
}

# sort the manual queue: most frequent first, then alphabetically
$sorted = $unmatched | ForEach-Object {
	$p = $_.Split("`t")
	[pscustomobject]@{ Count = [int]$p[0]; Text = $p[1]; Where = $p[2]; Line = $_ }
} | Sort-Object -Property @{ Expression = "Count"; Descending = $true }, Text |
	ForEach-Object { $_.Line }

$sorted | Set-Content -LiteralPath (Join-Path $Root "i18n_unmatched.tsv") -Encoding UTF8
$matched | Sort-Object | Set-Content -LiteralPath (Join-Path $Root "i18n_matched.tsv") -Encoding UTF8

Write-Output "matched:   $($matched.Count)"
Write-Output "unmatched: $($unmatched.Count)"
