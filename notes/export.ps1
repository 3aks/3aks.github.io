# Exports the Anytype "Study Hub" space to notes.json for /notes/.
# Needs the Anytype app running and an API key (Anytype > Settings > API keys) in $env:ANYTYPE_API_KEY.
$ErrorActionPreference = 'Stop'
if (-not $env:ANYTYPE_API_KEY) { throw 'Set $env:ANYTYPE_API_KEY first (Anytype > Settings > API keys).' }
$api = 'http://127.0.0.1:31009/v2'
$space = 'ymm24i'  # Study Hub
$h = @{ Authorization = "Bearer $env:ANYTYPE_API_KEY" }
$out = $PSScriptRoot
$files = Join-Path $out 'files'
New-Item -ItemType Directory -Force $files | Out-Null

$body = @{ fields = @('name', 'icon_emoji', 'last_modified_date') } | ConvertTo-Json
$objs = (Invoke-RestMethod -Method Post "$api/spaces/$space/search?limit=1000" -Headers $h -ContentType 'application/json' -Body $body).data

$groups = foreach ($c in $objs | Where-Object type -eq 'collection') {
  $items = (Invoke-RestMethod "$api/spaces/$space/collections/$($c.id)/objects?limit=1000" -Headers $h).data
  [ordered]@{ id = $c.id; name = $c.name; items = @($items.id) }
}

# Only document-like objects; queries, collections, tasks etc. are app scaffolding.
$keep = 'page', 'lecture_notes', 'note'
$notes = foreach ($o in $objs | Where-Object { $_.type -in $keep -and $_.name.Trim() }) {
  $md = (Invoke-RestMethod "$api/spaces/$space/objects/$($o.id)?format=md" -Headers $h).markdown
  # Local file links only work on this PC: copy images into the site, unlink the rest (slides etc.).
  $md = [regex]::Replace($md, '(!?)\[([^\]]*)\]\(http://127\.0\.0\.1:\d+/file/(\w+)\)', {
    param($m)
    $id = $m.Groups[3].Value
    $head = Invoke-WebRequest -Method Head "$api/spaces/$space/files/$id/content" -Headers $h -SkipHttpErrorCheck
    $type = "$($head.Headers['Content-Type'])"
    if ($head.StatusCode -eq 200 -and $type -like 'image/*') {
      $name = "$id.$(($type -split '[/;+]')[1])"
      $path = Join-Path $files $name
      if (-not (Test-Path $path)) { Invoke-WebRequest "$api/spaces/$space/files/$id/content" -Headers $h -OutFile $path }
      "![$($m.Groups[2].Value)](files/$name)"
    } else { $m.Groups[2].Value }
  })
  [ordered]@{ id = $o.id; name = $o.name.Trim(); icon = $o.properties.icon_emoji; modified = $o.properties.last_modified_date; md = $md }
}

[ordered]@{ exported = (Get-Date).ToString('o'); groups = @($groups); notes = @($notes) } |
  ConvertTo-Json -Depth 6 -Compress | Set-Content (Join-Path $out 'notes.json') -Encoding utf8NoBOM
"Exported $(@($notes).Count) notes in $(@($groups).Count) groups."
