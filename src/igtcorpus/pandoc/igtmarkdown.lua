--[[
igtmarkdown.lua: a pandoc Lua filter rendering igtmarkdown files (docs/igtmarkdown.md).

    pandoc 2014T1.igt.md --lua-filter igtmarkdown.lua -s -o 2014T1.html
    pandoc 2014T1.igt.md --lua-filter "$(python -m igtcorpus.pandoc)" -o 2014T1.docx

igtmarkdown files are pandoc Markdown: each sentence is a fenced div of class
`igt`, whose attributes hold the sentence metadata and whose lines are listed by
the `setting` attribute. Pandoc parses the document; this filter replaces each
`igt` div by a numbered example:
  - the unsegmented sentence (`o`) in italics;
  - the word and morph lines as a table, cells aligned, words of a morph-aligned
    file spanning their morphs; long sentences are cut into several tables;
  - the translations (`t`, `t@lang`) between quotes.

Glosses in capitals (`1SG`, `PAST`, in `g:m` and `g:w`) are set in small capitals,
forms and lemmas (`a`, `c`, `l`) in italics, homonym numbers of `c:m` lemmas (`a_2`)
as subscripts, and `_` written for spaces is shown as a space.
The rest of the document (other text, other divs) is left to pandoc.

Options, as metadata (front matter, or pandoc -M):
  igt-columns: 8        maximum number of table columns before cutting (default 8)
  igt-smallcaps: false  do not set glosses in small capitals
Requires pandoc >= 3.
]]

local stringify = pandoc.utils.stringify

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

-- ------------------------------------------------------------------ lines

-- With the `smart` extension (pandoc's default), pandoc turns quotes, -- and ...
-- into typographic characters; IGT lines are data, so they are turned back.
local smart = PANDOC_READER_OPTIONS ~= nil
  and pandoc.List(PANDOC_READER_OPTIONS.extensions):includes("smart")
local UNSMART = {
  ["\u{2019}"] = "'",
  ["\u{2018}"] = "'",
  ["\u{201C}"] = '"',
  ["\u{201D}"] = '"',
  ["\u{2014}"] = "---",
  ["\u{2013}"] = "--",
  ["\u{2026}"] = "...",
}

-- Inlines with the quotations (smart extension) put back as quote characters: a
-- quotation may span several lines, e.g. two apostrophes on consecutive lines.
local function flatten(inlines, out)
  for _, el in ipairs(inlines) do
    if el.t == "Quoted" then
      local q = el.quotetype == "SingleQuote" and "'" or '"'
      out[#out + 1] = pandoc.Str(q)
      flatten(el.content, out)
      out[#out + 1] = pandoc.Str(q)
    else
      out[#out + 1] = el
    end
  end
  return out
end

local function text_of(inlines)
  local out = {}
  for _, el in ipairs(inlines) do
    if el.t == "Str" then
      out[#out + 1] = el.text
    elseif el.t == "Space" then
      out[#out + 1] = " "
    else
      out[#out + 1] = stringify(el)
    end
  end
  local s = table.concat(out)
  if smart then
    for typographic, ascii in pairs(UNSMART) do
      s = s:gsub(typographic, ascii)
    end
  end
  return s
end

-- The lines of an igt div, as pandoc parsed them (one paragraph, one line per SoftBreak).
local function lines_of(div)
  local lines = {}
  for _, block in ipairs(div.content) do
    if block.t == "Para" or block.t == "Plain" then
      local current = {}
      for _, el in ipairs(flatten(block.content, {})) do
        if el.t == "SoftBreak" or el.t == "LineBreak" then
          lines[#lines + 1] = text_of(current)
          current = {}
        else
          current[#current + 1] = el
        end
      end
      lines[#lines + 1] = text_of(current)
    else
      lines[#lines + 1] = stringify(block)
    end
  end
  return lines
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
  elseif spec.code == "l" then
    return { pandoc.Emph({ pandoc.Str(spaced(value)) }) } -- lemmas alone: no homonym number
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

local function render_block(md, body, number, cfg)
  local items = split(md.setting or "", ",")
  local sentence_lines, token_lines = { o = {}, t = {} }, {}
  for i, item in ipairs(items) do
    local spec = parse_item(item)
    local line = body[i]
    if spec and line then
      if spec.unit then
        token_lines[#token_lines + 1] = { spec = spec, cells = words(line), cfg = cfg }
      elseif sentence_lines[spec.code] and not line:match("^[_%s]*$") then
        -- a sentence-level line of only "_" (or blanks) is empty, whatever its length
        table.insert(sentence_lines[spec.code], { spec = spec, text = trim(line) })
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

  return content
end

-- ------------------------------------------------------------------ filter

local function config(meta)
  local function option(name)
    local v = meta[name]
    if v == nil or type(v) == "boolean" then
      return v
    end
    return stringify(v)
  end
  local smallcaps = option("igt-smallcaps")
  return {
    align = option("align") or "word",
    columns = tonumber(option("igt-columns") or "") or 8,
    smallcaps = smallcaps ~= false and smallcaps ~= "false",
  }
end

function Pandoc(doc)
  local cfg = config(doc.meta)
  local number = 0
  doc.blocks = doc.blocks:walk({
    Div = function(div)
      if not div.classes:includes("igt") then
        return nil
      end
      number = number + 1
      local md = {}
      for k, v in pairs(div.attributes) do
        md[k] = v
      end
      div.content = render_block(md, lines_of(div), number, cfg)
      return div
    end,
  })
  if doc.meta.title == nil and doc.meta.doc_title ~= nil then
    doc.meta.title = doc.meta.doc_title
  end
  return doc
end
