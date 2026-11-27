--[[
igtmarkdown.lua: a pandoc custom reader for igtmarkdown files (docs/igtmarkdown.md).

    pandoc -f igtmarkdown.lua 2014T1.igt.md -s -o 2014T1.html
    pandoc -f "$(python -m igtcorpus.pandoc)" 2014T1.igt.md -o 2014T1.docx

Each `:::` block becomes a numbered example (a Div with class `igt` and the id of
the sentence):
  - the unsegmented sentence (`o`) in italics;
  - the word and morph lines as a table, cells aligned, words of a morph-aligned
    file spanning their morphs; long sentences are cut into several tables;
  - the translations (`t`, `t@lang`) between quotes.

Glosses in capitals (`1SG`, `PAST`) are set in small capitals, homonym numbers of
lemmas (`a_2`) as subscripts, and `_` written for spaces is shown as a space.

Options, in the YAML front matter of the file (pandoc's -M does not reach readers):
  igt-columns: "8"      maximum number of table columns before cutting (default 8)
  igt-smallcaps: false  do not set glosses in small capitals
Text outside the blocks is read as pandoc Markdown. Requires pandoc >= 3.1.1.
]]

local stringify = pandoc.utils.stringify

-- ------------------------------------------------------------------ parsing

local function trim(s)
  return (s:gsub("^%s+", ""):gsub("%s+$", ""))
end

local function split(s, sep)
  local out = {}
  for piece in (s .. sep):gmatch("(.-)" .. sep) do
    out[#out + 1] = piece
  end
  return out
end

local function words(s)
  local out = {}
  for w in s:gmatch("%S+") do
    out[#out + 1] = w
  end
  return out
end

-- A double-quoted (JSON) string starting at s[i]: value, index after it.
local function parse_string(s, i)
  local j = i + 1
  while j <= #s do
    local c = s:sub(j, j)
    if c == "\\" then
      j = j + 2
    elseif c == '"' then
      return pandoc.json.decode(s:sub(i, j), false), j + 1
    else
      j = j + 1
    end
  end
  error("unterminated string in " .. s)
end

local function parse_scalar(s, i, stops)
  if s:sub(i, i) == '"' then
    return parse_string(s, i)
  end
  local j = i
  while j <= #s and not stops:find(s:sub(j, j), 1, true) do
    j = j + 1
  end
  return trim(s:sub(i, j - 1)), j
end

-- The {key: "value", ...} of an opening fence: a table and the list of keys in order.
local function parse_metadata(s)
  local result, order, i = {}, {}, 1
  local function ws()
    while i <= #s and s:sub(i, i):match("%s") do
      i = i + 1
    end
  end
  ws()
  if s:sub(i, i) ~= "{" then
    error("'{' expected in block metadata: " .. s)
  end
  i = i + 1
  while true do
    ws()
    if s:sub(i, i) == "}" or i > #s then
      break
    end
    local k, v
    k, i = parse_scalar(s, i, ":}")
    ws()
    if s:sub(i, i) ~= ":" then
      error("':' expected after " .. k .. " in block metadata: " .. s)
    end
    i = i + 1
    ws()
    v, i = parse_scalar(s, i, ",}")
    result[k] = v
    order[#order + 1] = k
    ws()
    if s:sub(i, i) == "," then
      i = i + 1
    end
  end
  return result, order
end

local function unescape(line)
  if line:sub(1, 1) == "\\" then
    return line:sub(2)
  end
  return line
end

-- "g:m@tpi" -> code "g", unit "m", lang "tpi"
local function parse_item(item)
  local code, rest = trim(item):match("^(%l)(.*)$")
  if not code then
    return nil
  end
  local unit = rest:match("^:([wm])")
  local lang = rest:match("@([%w%-]+)$")
  return { code = code, unit = unit, lang = lang, base = unit and (code .. ":" .. unit) or code }
end

-- ------------------------------------------------------------------ cells

local function is_abbreviation(token)
  return token:match("^[%u%d]+$") and token:match("%u%u") ~= nil
end

local function spaced(text)
  return (text:gsub("_", " "))
end

local function gloss_inlines(value, smallcaps)
  if not smallcaps then
    return { pandoc.Str(spaced(value)) }
  end
  local out = {}
  -- split on morpheme boundaries and category separators, keeping them
  for token, sep in (value .. "\0"):gmatch("([^%-%.=:|~\0]*)([%-%.=:|~\0]?)") do
    if token ~= "" then
      if is_abbreviation(token) then
        out[#out + 1] = pandoc.SmallCaps({ pandoc.Str(token:lower()) })
      else
        out[#out + 1] = pandoc.Str(spaced(token))
      end
    end
    if sep ~= "" and sep ~= "\0" then
      out[#out + 1] = pandoc.Str(sep)
    end
  end
  return out
end

local function lemma_inlines(value)
  -- homonym numbers (_N) become subscripts; each lemma of a word-aligned cell may have one
  local out, pos = {}, 1
  while true do
    local s, e, num = value:find("_(%d+)", pos)
    if not s then
      break
    end
    if s > pos then
      out[#out + 1] = pandoc.Str(spaced(value:sub(pos, s - 1)))
    end
    out[#out + 1] = pandoc.Subscript({ pandoc.Str(num) })
    pos = e + 1
  end
  if pos <= #value then
    out[#out + 1] = pandoc.Str(spaced(value:sub(pos)))
  end
  return { pandoc.Emph(out) }
end

local function cell_inlines(spec, value, cfg)
  if value == "_" or value == nil then
    return {}
  end
  if spec.code == "a" then
    if value:match("^%p+$") then
      return { pandoc.Str(value) } -- punctuation is not in italics
    end
    return { pandoc.Emph({ pandoc.Str(spaced(value)) }) }
  elseif spec.code == "c" then
    return lemma_inlines(value)
  elseif spec.code == "g" then
    return gloss_inlines(value, cfg.smallcaps)
  end
  return { pandoc.Str(spaced(value)) }
end

local function make_cell(inlines, colspan)
  return pandoc.Cell({ pandoc.Plain(inlines) }, pandoc.AlignDefault, 1, colspan or 1)
end

-- ------------------------------------------------------------------ blocks

-- Group the cells of the token lines by word: groups[w] = { width, rows = { [line] = cells } }
local function group_by_word(token_lines, counts, align)
  local n_words = counts and #counts or (token_lines[1] and #token_lines[1].cells or 0)
  local groups = {}
  local next_morph = {}
  for w = 1, n_words do
    local n = counts and counts[w] or 1
    local width = math.max(n, 1)
    local rows = {}
    for li, line in ipairs(token_lines) do
      if line.spec.unit == "w" or align == "word" then
        rows[li] = { make_cell(cell_inlines(line.spec, line.cells[w], line.cfg), width) }
      else
        local start = next_morph[li] or 1
        local cells = {}
        for j = 0, n - 1 do
          cells[#cells + 1] = make_cell(cell_inlines(line.spec, line.cells[start + j], line.cfg))
        end
        if n == 0 then
          cells[1] = make_cell({})
        end
        next_morph[li] = start + n
        rows[li] = cells
      end
    end
    groups[w] = { width = width, rows = rows }
  end
  return groups
end

local function make_table(chunk, n_lines)
  local width = 0
  for _, g in ipairs(chunk) do
    width = width + g.width
  end
  local colspecs = {}
  for c = 1, width do
    colspecs[c] = { pandoc.AlignLeft, nil }
  end
  local rows = {}
  for li = 1, n_lines do
    local cells = {}
    for _, g in ipairs(chunk) do
      for _, c in ipairs(g.rows[li]) do
        cells[#cells + 1] = c
      end
    end
    rows[li] = pandoc.Row(cells)
  end
  local body = { attr = pandoc.Attr(), body = rows, head = {}, row_head_columns = 0 }
  return pandoc.Table(
    pandoc.Caption(),
    colspecs,
    pandoc.TableHead(),
    { body },
    pandoc.TableFoot(),
    pandoc.Attr("", { "igt-lines" })
  )
end

local function counts_of(md, token_lines, align)
  if align ~= "morph" then
    return nil
  end
  if md.morphs then
    local counts = {}
    for _, n in ipairs(words(md.morphs)) do
      counts[#counts + 1] = tonumber(n) or 0
    end
    return counts
  end
  -- no morph counts: only usable when every line has the same number of cells
  local n = token_lines[1] and #token_lines[1].cells or 0
  for _, line in ipairs(token_lines) do
    if #line.cells ~= n then
      return false
    end
  end
  local counts = {}
  for w = 1, n do
    counts[w] = 1
  end
  return counts
end

local function render_block(md, order, body, number, cfg)
  local items = split(md.setting or "", ",")
  local sentence_lines, token_lines = { o = {}, t = {} }, {}
  for i, item in ipairs(items) do
    local spec = parse_item(item)
    local line = body[i]
    if spec and line then
      if spec.unit then
        token_lines[#token_lines + 1] = { spec = spec, cells = words(line), cfg = cfg }
      elseif sentence_lines[spec.code] then
        table.insert(sentence_lines[spec.code], { spec = spec, text = line })
      end
    end
  end

  local content = {}
  local label = pandoc.Strong({ pandoc.Str("(" .. number .. ")") })
  local first = { label }
  for _, o in ipairs(sentence_lines.o) do
    first[#first + 1] = pandoc.Space()
    first[#first + 1] = pandoc.Emph({ pandoc.Str(o.text) })
  end
  content[#content + 1] = pandoc.Para(first)

  local counts = counts_of(md, token_lines, cfg.align)
  if counts == false then
    -- cells cannot be aligned: show the lines as they are
    local lines = {}
    for _, line in ipairs(token_lines) do
      lines[#lines + 1] = { pandoc.Str(table.concat(line.cells, " ")) }
    end
    content[#content + 1] = pandoc.LineBlock(lines)
  elseif #token_lines > 0 then
    local groups = group_by_word(token_lines, counts, cfg.align)
    local chunk, width = {}, 0
    for _, g in ipairs(groups) do
      if #chunk > 0 and width + g.width > cfg.columns then
        content[#content + 1] = make_table(chunk, #token_lines)
        chunk, width = {}, 0
      end
      chunk[#chunk + 1] = g
      width = width + g.width
    end
    if #chunk > 0 then
      content[#content + 1] = make_table(chunk, #token_lines)
    end
  end

  for _, t in ipairs(sentence_lines.t) do
    local inlines = { pandoc.Str("‘" .. t.text .. "’") }
    if t.spec.lang then
      table.insert(inlines, 1, pandoc.Str("[" .. t.spec.lang .. "]"))
      table.insert(inlines, 2, pandoc.Space())
    end
    content[#content + 1] = pandoc.Para(inlines)
  end

  local attributes = {}
  for _, k in ipairs(order) do
    if k ~= "sent_id" then
      attributes[#attributes + 1] = { k, md[k] }
    end
  end
  return pandoc.Div(content, pandoc.Attr(md.sent_id or "", { "igt" }, attributes))
end

-- ------------------------------------------------------------------ reader

function Reader(input, opts)
  local text = tostring(input):gsub("\r\n", "\n")
  local lines = split(text, "\n")
  local meta, start = {}, 1
  if trim(lines[1] or "") == "---" then
    for i = 2, #lines do
      if trim(lines[i]) == "---" then
        local front = table.concat(lines, "\n", 1, i) .. "\n"
        meta = pandoc.read(front, "markdown").meta
        start = i + 1
        break
      end
    end
  end

  local cfg = {
    align = meta.align and stringify(meta.align) or "word",
    columns = tonumber(meta["igt-columns"] and stringify(meta["igt-columns"]) or "") or 8,
    smallcaps = meta["igt-smallcaps"] ~= false,
  }

  local blocks, buffer, number = {}, {}, 0
  local function flush()
    if #buffer > 0 then
      for _, b in ipairs(pandoc.read(table.concat(buffer, "\n"), "markdown", opts).blocks) do
        blocks[#blocks + 1] = b
      end
      buffer = {}
    end
  end

  local i = start
  while i <= #lines do
    local line = lines[i]
    if line:sub(1, 3) == ":::" and trim(line) ~= ":::" then
      flush()
      local md, order = parse_metadata(line:sub(4))
      local body = {}
      i = i + 1
      while i <= #lines and trim(lines[i]) ~= ":::" do
        body[#body + 1] = unescape(lines[i])
        i = i + 1
      end
      number = number + 1
      blocks[#blocks + 1] = render_block(md, order, body, number, cfg)
    else
      buffer[#buffer + 1] = line
    end
    i = i + 1
  end
  flush()

  if meta.title == nil and meta.doc_title ~= nil then
    meta.title = meta.doc_title
  end
  return pandoc.Pandoc(blocks, meta)
end
