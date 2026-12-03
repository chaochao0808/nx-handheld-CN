# Harvest "English = Chinese" pairs by aligning NextUI (upstream) with NextUI-CN.
#
# NextUI-CN is a thin patch: it wraps upstream literals in TR("key") and leaves
# everything else on the line untouched. So for a CN line
#     self->display = strdup(TR("recents"));
# the upstream line is
#     self->display = strdup("Recents");
# Matching the text around the TR() call against the upstream file recovers the
# original English for the key, and the key gives us the Chinese.
#
# Usage (from the repo root, with NextUI and NextUI-CN checked out alongside):
#   powershell -ExecutionPolicy Bypass -File tools/i18n/pair_upstream.ps1
#     -Up ..\NextUI-main -Cn ..\NextUI-CN-main\workspace\i18n\locales\zh_CN.lang
#
# Output: i18n_pairs_upstream.tsv  English<TAB>Chinese

param(
	[string]$Root = ".",
	[string]$Up = "..\NextUI-main",
	[string]$Cn = "..\NextUI-CN-main",
	[string]$CnLang = "..\NextUI-CN-main\workspace\i18n\locales\zh_CN.lang"
)

$ErrorActionPreference = "Stop"

function Get-Norm([string]$s) { return ($s.ToLower() -replace "[^a-z0-9]", "") }

# ---- language table -----------------------------------------------------------
$lang = @{}
foreach ($line in Get-Content -LiteralPath $CnLang -Encoding UTF8) {
	$t = $line.Trim()
	if (-not $t -or $t.StartsWith("#")) { continue }
	$i = $t.IndexOf("=")
	if ($i -lt 1) { continue }
	$k = $t.Substring(0, $i).Trim()
	$v = $t.Substring($i + 1).Trim()
	if ($v) { $lang[$k] = $v }
}
Write-Output "lang keys: $($lang.Keys.Count)"

# ---- walk the CN tree ---------------------------------------------------------
# FullName is absolute, so the roots have to be absolute too before any Substring.
$Cn = (Resolve-Path -LiteralPath $Cn).Path
$Up = (Resolve-Path -LiteralPath $Up).Path
$cnRoot = Join-Path $Cn "workspace"
$sources = Get-ChildItem -LiteralPath $cnRoot -Recurse -File -Include *.c, *.cpp |
	Where-Object { $_.FullName -notmatch "[\\/](tests|include|cores)[\\/]" }

$pairs = @{}
$ambiguous = 0

foreach ($f in $sources) {
	$rel = $f.FullName.Substring($cnRoot.Length).TrimStart("\")
	$upPath = Join-Path (Join-Path $Up "workspace") $rel
	if (-not (Test-Path -LiteralPath $upPath)) { continue }

	$cnLines = Get-Content -LiteralPath $f.FullName -Encoding UTF8
	$upLines = Get-Content -LiteralPath $upPath -Encoding UTF8
	if (-not $upLines) { continue }

	# pre-index upstream lines that hold one or more literals, by their trimmed form
	foreach ($cl in $cnLines) {
		if ($cl -notmatch 'TR\("') { continue }
		$trIdx = $cl.IndexOf('TR("')
		if ($trIdx -lt 0) { continue }
		# ignore lines with more than one TR(): the alignment would be ambiguous
		if ($cl.IndexOf('TR("', $trIdx + 1) -ge 0) { continue }
		$end = $cl.IndexOf('")', $trIdx)
		if ($end -lt 0) { continue }
		$key = $cl.Substring($trIdx + 4, $end - $trIdx - 4)
		if (-not $lang.ContainsKey($key)) { continue }
		$zh = $lang[$key]

		$pre = $cl.Substring(0, $trIdx)
		$post = $cl.Substring($end + 2)

		foreach ($ul in $upLines) {
			if (-not $ul.StartsWith($pre)) { continue }
			if (-not $ul.EndsWith($post)) { continue }
			$mid = $ul.Substring($pre.Length, $ul.Length - $pre.Length - $post.Length)
			$mid = $mid.Trim()
			# expect exactly one C literal: "Some text"
			if ($mid.Length -lt 3) { continue }
			if ($mid[0] -ne '"' -or $mid[$mid.Length - 1] -ne '"') { continue }
			if ($mid.IndexOf('"', 1) -ne ($mid.Length - 1)) { continue }
			$en = $mid.Substring(1, $mid.Length - 2)
			if (-not ($en -match "[A-Za-z]")) { continue }
			# same normalised text on both sides is a key, not a translation
			if ((Get-Norm $en) -eq (Get-Norm $key)) { }
			if ($pairs.ContainsKey($en)) {
				if ($pairs[$en] -ne $zh) { $ambiguous++ }
			} else {
				$pairs[$en] = $zh
			}
			break
		}
	}
}

$rows = $pairs.GetEnumerator() | Sort-Object -Property Key | ForEach-Object { "$($_.Key)`t$($_.Value)" }
$rows | Set-Content -LiteralPath (Join-Path $Root "i18n_pairs_upstream.tsv") -Encoding UTF8
Write-Output "pairs: $($pairs.Count) (ambiguous keys: $ambiguous)"
