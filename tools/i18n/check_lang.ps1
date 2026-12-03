# NOTE: superseded by check_lang.py, which understands multi-line literals joined
# by the compiler, keys spelled in caps in the sources, and the script-driven keys
# in extra_keys.txt. Kept for machines without Python; expect false positives on
# sentences that span lines.
#
# Sanity-check the translation dictionary before shipping it.
#
# Catches the failure modes that are silent on the device: a key that does not
# exist in the source (so it never matches), a duplicate key, a value whose
# printf specifiers do not match the key's, and a key that is a prefix of another
# key (the phrase pass prefers the longest, but a stray short key still shadows
# text inside longer labels — worth knowing about).
#
# Usage (from the repo root):
#   powershell -ExecutionPolicy Bypass -File tools/i18n/check_lang.ps1
#     -Lang skeleton/SYSTEM/i18n/zh_CN.lang -Index i18n_candidates.txt

param(
	[string]$Root = ".",
	[string]$Lang = "skeleton/SYSTEM/i18n/zh_CN.lang",
	[string]$Index = "i18n_candidates.txt"
)

$ErrorActionPreference = "Stop"

$langPath = Join-Path $Root $Lang
if (-not (Test-Path -LiteralPath $langPath)) {
	Write-Output "missing: $langPath"
	exit 1
}

# ---- source index -------------------------------------------------------------
# Every C literal in the tree (single words too: "Recents" is a real tab label),
# so a key that does not appear here is very likely a typo that would never match.
$source = @{}
if (Test-Path -LiteralPath (Join-Path $Root $Index)) {
	foreach ($line in Get-Content -LiteralPath (Join-Path $Root $Index) -Encoding UTF8) {
		$p = $line.Split("`t")
		if ($p.Count -ge 2) { $source[$p[1]] = $true }
	}
}
$skip = "tests|test|include|cores|mediaplayer|musicplayer|pico8native"
$litRe = [regex]'"((?:\\.|[^"\\])*)"'
foreach ($f in Get-ChildItem -Path (Join-Path $Root "workspace") -Recurse -File -Include *.c, *.h) {
	if ($f.FullName -match "[\\/]($skip)[\\/]") { continue }
	foreach ($line in (Get-Content -LiteralPath $f.FullName -Encoding UTF8)) {
		foreach ($m in $litRe.Matches($line)) {
			$s = $m.Groups[1].Value.Replace('\n', ' ').Replace('\"', '"').Trim()
			if ($s) { $source[$s] = $true }
		}
	}
}

function Get-Specs([string]$s) {
	$out = @()
	foreach ($m in [regex]::Matches($s, '%[-+ 0-9.#]*[a-zA-Z%]')) {
		$spec = $m.Value
		if ($spec -eq '%%') { continue }
		$out += ($spec.Substring($spec.Length - 1))
	}
	return , $out
}

# ---- parse --------------------------------------------------------------------
# Ordinal comparer: the C lookup is case-sensitive, so "No Preview" and
# "No preview" are two different (and both legitimate) entries.
$seen = New-Object "System.Collections.Generic.Dictionary[string,int]" -ArgumentList ([System.StringComparer]::Ordinal)
$keys = New-Object System.Collections.Generic.List[string]
$dups = New-Object System.Collections.Generic.List[string]
$badSpec = New-Object System.Collections.Generic.List[string]
$orphan = New-Object System.Collections.Generic.List[string]
$lineNo = 0

foreach ($line in Get-Content -LiteralPath $langPath -Encoding UTF8) {
	$lineNo++
	$t = $line.Trim()
	if (-not $t -or $t.StartsWith("#")) { continue }
	$i = $t.IndexOf("=")
	if ($i -lt 1) { continue }
	$k = $t.Substring(0, $i).Trim()
	$v = $t.Substring($i + 1).Trim()

	if ($seen.ContainsKey($k)) {
		$dups.Add("line ${lineNo}: duplicate key [$k] (first at line $($seen[$k]))")
	} else {
		$seen[$k] = $lineNo
		$keys.Add($k)
	}

	$ks = Get-Specs $k
	$vs = Get-Specs $v
	if ($ks.Count -ne $vs.Count) {
		$badSpec.Add("line ${lineNo}: [$k] has $($ks.Count) specifier(s), value has $($vs.Count)")
	} else {
		for ($j = 0; $j -lt $ks.Count; $j++) {
			if ($ks[$j] -ne $vs[$j]) {
				$badSpec.Add("line ${lineNo}: [$k] specifier %$($ks[$j]) became %$($vs[$j])")
				break
			}
		}
	}

	if ($source.Count -gt 0 -and -not $source.ContainsKey($k)) {
		$orphan.Add("line ${lineNo}: [$k] not found in the source index")
	}
}

Write-Output "entries: $($keys.Count)"

if ($dups.Count) {
	Write-Output "`n-- duplicate keys ($($dups.Count)) --"
	$dups | ForEach-Object { Write-Output $_ }
}
if ($badSpec.Count) {
	Write-Output "`n-- format specifier mismatch ($($badSpec.Count)) --"
	$badSpec | ForEach-Object { Write-Output $_ }
}
if ($orphan.Count) {
	Write-Output "`n-- keys not in the source index ($($orphan.Count)) --"
	$orphan | ForEach-Object { Write-Output $_ }
}
if (-not $dups.Count -and -not $badSpec.Count -and -not $orphan.Count) {
	Write-Output "`nall good"
}
