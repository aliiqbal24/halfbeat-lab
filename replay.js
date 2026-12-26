'use strict'
const $ = (id) => document.getElementById(id)
const runs = window.RUNS,
  defaults = Object.values(runs)[0].rows
const names = {
  change: 'Correction',
  cancel: 'Cancellation',
  finished: 'Finished',
  same: 'Same day',
  late: 'Late change',
  twice: 'Two changes',
}
const scripts = ['Tue ride', 'Sat ride', 'Fri ride'],
  voices = [...new Set(defaults.map((r) => r.voice))]
const label = (v) => v[3].toUpperCase() + v.slice(4)
const mode = (m) => (m === 'immediate' ? 'Immediate' : 'Guarded')
const seconds = (n) => (n / 1e6).toFixed(3) + ' s'
const day = (a) =>
  a === 'hold' ? 'No booking' : a === 'review' ? 'Needs review' : 'Book ' + a
const number = (n) => String(n).padStart(3, '0')
const nodes = (tag, text, cls) => {
  const el = document.createElement(tag)
  el.textContent = text
  if (cls) el.className = cls
  return el
}
const options = (id, entries) =>
  entries.forEach(([val, text]) => $(id).add(new Option(text, val)))
options('kind', Object.entries(names))
options(
  'voice',
  voices.map((v) => [v, label(v)]),
)
options(
  'script',
  scripts.map((v, i) => [i, v]),
)
options(
  'model',
  Object.keys(runs).map((m) => [m, m]),
)
let row,
  log,
  choices,
  decodes,
  pcm,
  waveUrl,
  clockLength,
  firstInput,
  buffers = new Map(),
  request = 0,
  context,
  source,
  offset = 0,
  startAt = 0,
  animation,
  clipped = false,
  shown = ''
function chosen() {
  return runs[$('model').value]
}
function swap(r) {
  $('kind').value = r.kind
  $('voice').value = r.voice
  $('script').value = r.scenario
  $('noise').checked = r.noise
  render()
}
function explain() {
  const old = row.immediate,
    newer = row.guard,
    t = row.target
  const right = old === t,
    fixed = newer === t
  const stale = log.find((e) => e.event === 'stale')
  const gap = row.parts[1]?.gap
  let words
  if (right && fixed) {
    words =
      row.kind === 'same'
        ? 'The caller continued without changing the day. Both actions were correct.'
        : 'No correction followed. Both policies used the same transcript.'
    words +=
      ' The guard added ' +
      (row.delay < 1 ? 'less than 1' : Math.round(row.delay)) +
      ' ms.'
  } else if (!fixed) {
    words =
      (row.kind === 'late'
        ? 'The ' +
          gap.toLocaleString('en-US') +
          ' ms pause outlasted the guard. '
        : 'The guard missed this one. ') +
      'The intended action was “' +
      day(t) +
      '”. '
    if (row.final === t)
      words +=
        'The final transcript got it right, too late to undo the booking.'
  } else if (stale) {
    words =
      'Speech resumed while Whisper was working. The guard discarded ' +
      old +
      ' and used the next complete request.'
    if (row.kind === 'twice')
      words =
        'The caller changed the day twice. The guard discarded earlier decisions and used the last request.'
  } else {
    words =
      'When speech resumed, the guard withdrew the draft. The first sandbox had already acted.'
  }
  $('explain').textContent = words
  const bad = chosen().rows.find(
    (r) => r.kind === 'late' && r.guard !== r.target,
  )
  $('counter').hidden = !bad
  $('counter').textContent =
    row.case === bad?.case ? 'Back to first call ↗' : 'Show a late miss ↗'
  $('counter').onclick = () =>
    swap(row.case === bad.case ? chosen().rows[0] : bad)
}
function selection(us, live) {
  const key = choices.map((c) => (!live || c?.us <= us ? '1' : '0')).join('')
  if (key === shown) return
  shown = key
  $('pair').replaceChildren(
    ...choices.map((c, i) => {
      const m = i ? 'guard' : 'immediate',
        a = row[m],
        good = a === row.target,
        ready = key[i] === '1'
      const box = nodes(
        'div',
        '',
        'choice ' + (!ready ? 'waiting' : good ? 'good' : 'bad'),
      )
      const title = nodes('div', '', 'line tag')
      title.append(
        nodes('span', mode(m)),
        nodes('span', !ready ? 'Listening…' : c ? seconds(c.us) : 'No event'),
      )
      const answer = nodes('h3', ready ? day(a) : 'Pending')
      const reason = nodes(
        'p',
        ready
          ? good
            ? '✓ Correct action'
            : row.target === 'hold'
              ? '× Expected no booking'
              : '× Expected ' + row.target
          : 'No decision yet',
      )
      box.append(title, answer, reason)
      return box
    }),
  )
}
function evidence() {
  const messages = {
    decode: (e) =>
      'Send audio through ' + seconds(e.request * 32000) + ' to Whisper.',
    decoded: (e) => 'Whisper returned “' + e.text + '”',
    commit: (e) => mode(e.mode) + ' tool · ' + day(e.action),
    stale: (e) => 'Guard discarded the older transcript.',
    draft: (e) => 'Guard prepared “' + day(e.action) + '”.',
    revoke: (e) => 'Speech resumed. Draft withdrawn.',
  }
  const list = []
  for (const e of log) {
    let words = messages[e.event]?.(e)
    if (
      e.event === 'voice' &&
      log.some((x) => x.event === 'decode' && x.us < e.us) &&
      log.some((x) => x.event === 'decode' && x.us > e.us)
    ) {
      const previous = list.at(-1)
      if (previous?.dataset.r !== 'voice')
        words = 'Silero detected speech again.'
    }
    if (!words) continue
    const item = nodes('li', '')
    item.dataset.r = e.event
    item.append(
      nodes('time', seconds(e.us)),
      nodes(e.event === 'commit' ? 'strong' : 'span', words),
    )
    list.push(item)
  }
  $('events').replaceChildren(...list)
  $('boundary').textContent =
    'Measured wall time from the first stream clock tick. Frames arrive every 32 ms. The largest frame delay here was ' +
    (row.maxLateUs / 1000).toFixed(2) +
    ' ms.'
  $('final').textContent =
    'Last recognized prefix · “' +
    (decodes.at(-1)?.text ?? 'No transcript') +
    '”'
  const id = number(row.case)
  $('log').href =
    'timing/' +
    ($('model').value === 'small.en' ? 'proof' : 'faster') +
    '/' +
    id +
    '.json'
  $('log').download = 'halfbeat-' + $('model').value + '-' + id + '.json'
  $('wav').download = 'halfbeat-' + id + '.wav'
}
function board() {
  const rows = chosen().rows,
    stats = chosen().stats
  const { immediate, guard, final } = stats.counts
  $('summary').textContent =
    stats.hidden.immediate +
    ' wrong first bookings would look correct if you scored only the last transcript. Compare both policies across all ' +
    stats.count +
    ' calls with Whisper ' +
    $('model').value +
    '.'
  $('stats').replaceChildren(
    ...[
      ['Immediate', immediate.wrong, 'wrong bookings'],
      ['Guarded', guard.wrong, 'wrong bookings'],
      ['Final text', final.wrong, 'wrong bookings inferred'],
      [
        'Extra wait',
        (stats.finishedCostMs < 1 ? '<1' : Math.round(stats.finishedCostMs)) +
          ' ms',
        'median, 24 finished calls',
      ],
    ].map(([k, v, d]) => {
      const el = nodes('div', '')
      el.append(nodes('span', k), nodes('strong', v), nodes('small', d))
      return el
    }),
  )
  const noisy = $('noise').checked
  $('matrix-title').textContent =
    (noisy ? 'Noisy' : 'Clean') + ' calls · 72 of 144'
  const head = [
    nodes('div', 'Voice / ride', 'gridLabel'),
    ...Object.values(names).map((n) => nodes('div', n, 'gridLabel')),
  ]
  const cells = []
  for (const r of rows.filter((v) => v.noise === noisy)) {
    if (r.kind === 'change')
      cells.push(
        nodes(
          'div',
          label(r.voice) + ' / ' + scripts[r.scenario].split(' ')[0],
          'rowLabel',
        ),
      )
    const old = r.immediate === r.target,
      newer = r.guard === r.target
    const [glyph, cls] = !newer
      ? ['×', 'bad']
      : old
        ? ['●', 'both']
        : ['↗', 'fixed']
    const b = nodes('button', glyph, 'cell ' + cls)
    b.setAttribute('aria-pressed', String(row.case === r.case))
    b.title = [
      label(r.voice),
      scripts[r.scenario],
      names[r.kind],
      'Immediate ' + day(r.immediate),
      'guarded ' + day(r.guard),
      'expected ' + day(r.target),
    ].join(', ')
    b.setAttribute('aria-label', b.title)
    b.onclick = () => {
      swap(r)
      $('kind').focus({ preventScroll: true })
      $('compare').scrollIntoView()
    }
    cells.push(b)
  }
  $('board').replaceChildren(...head, ...cells)
  const other = Object.keys(runs).find((m) => m !== $('model').value)
  $('swap').hidden = $('contrast').hidden = !other
  $('swap').textContent = 'Switch to ' + other
  $('swap').onclick = () => {
    $('model').value = other
    render()
    $('results').scrollIntoView()
  }
  $('condition').textContent = noisy ? 'View clean calls' : 'View noisy calls'
  $('condition').onclick = () => {
    $('noise').checked = !noisy
    render()
  }
  $('contrast').onclick = () => {
    swap(chosen().rows[20])
    $('model').focus({ preventScroll: true })
    $('compare').scrollIntoView()
  }
  const controls = Object.entries(runs)
    .map(
      ([model, { stats: s }]) =>
        model + ' made ' + s.counts.guard.wrong + ' wrong guarded bookings.',
    )
    .join(' ')
  $('comparison').textContent =
    'For the 24 finished requests, the guard acted a median ' +
    stats.finishedGuardMs.toLocaleString('en-US') +
    ' ms after the last frame Silero classified as speech. This includes recognition. ' +
    controls +
    ' The slower decoder gave callers more time to interrupt. Try call 021, then switch the model above the waveform. Both hear Monday. Only one books it.'
  $('limits').textContent =
    'Four simultaneous CPU streams, two inference threads each. Largest measured frame delay for ' +
    $('model').value +
    ' was ' +
    (stats.maxLateUs / 1000).toFixed(2) +
    ' ms. The two policies left ' +
    (immediate.review + guard.review) +
    ' unresolved decisions and made ' +
    (immediate.blocked + guard.blocked) +
    ' unnecessary holds. Extra wait is paired against immediate dispatch on finished requests only, rounded to milliseconds.'
}
async function voice(file) {
  if (!buffers.has(file)) {
    const pending = (async () => {
      let bytes
      if (window.WAVS)
        bytes = Uint8Array.from(atob(window.WAVS[file]), (c) => c.charCodeAt(0))
      else {
        const response = await fetch('timing/voice/' + file + '.wav')
        if (!response.ok) throw Error('Audio unavailable')
        bytes = new Uint8Array(await response.arrayBuffer())
      }
      return new Int16Array(bytes.buffer, 44)
    })()
    buffers.set(file, pending)
  }
  return buffers.get(file)
}
function wav(data) {
  const bytes = new Uint8Array(data.byteLength + 44),
    view = new DataView(bytes.buffer)
  for (const [at, s] of [
    [0, 'RIFF'],
    [8, 'WAVEfmt '],
    [36, 'data'],
  ])
    bytes.set(new TextEncoder().encode(s), at)
  for (const [at, v] of [
    [4, bytes.length - 8],
    [16, 16],
    [24, 16000],
    [28, 32000],
    [40, bytes.length - 44],
  ])
    view.setUint32(at, v, true)
  for (const [at, v] of [
    [20, 1],
    [22, 1],
    [32, 2],
    [34, 16],
  ])
    view.setUint16(at, v, true)
  bytes.set(new Uint8Array(data.buffer), 44)
  return new Blob([bytes], { type: 'audio/wav' })
}
async function loadAudio(r) {
  const array = new Int16Array(r.frames * 512)
  let n = 0
  for (const part of r.parts) {
    const clip = await voice(part.file)
    n += part.gap * 16
    array.set(clip, n)
    n += clip.length
  }
  if (r.noise) {
    let x = 1
    for (let i = 0; i < array.length; i++) {
      x = (Math.imul(x, 1664525) + 1013904223) >>> 0
      const delta = (((x >>> 16) * 1536) >>> 16) - 768
      array[i] = Math.max(-32768, Math.min(32767, array[i] + delta))
    }
  }
  if (globalThis.crypto?.subtle) {
    const digest = await crypto.subtle.digest('SHA-256', array)
    const hex = Array.from(new Uint8Array(digest), (v) =>
      v.toString(16).padStart(2, '0'),
    ).join('')
    if (hex !== r.audio) throw Error('Audio differs from recorded input')
  }
  return array
}
function paint() {
  if (!pcm) return
  const c = $('wave'),
    ctx = c.getContext('2d')
  c.width = Math.round(c.clientWidth * 2)
  c.height = 200
  const length = Math.ceil(clockLength * 16000),
    step = 6,
    px = Math.max(1, c.width / length)
  ctx.fillStyle = '#74877e'
  ctx.fillRect(0, 99, c.width, 2)
  for (let i = 0; i < c.width; i += step) {
    const begin = Math.floor((length * i) / c.width),
      end = Math.min(pcm.length, Math.floor((length * (i + step)) / c.width))
    let peak = 0
    for (let j = begin; j < end; j++) peak = Math.max(peak, Math.abs(pcm[j]))
    const height = Math.min(80, Math.round(95 * Math.pow(peak / 32768, 0.64)))
    ctx.fillStyle = begin < firstInput * 16000 ? '#f6f5ec' : '#b7edbd'
    ctx.fillRect(i, 100 - height, 4, height * 2)
  }
}
function position(t, live = true) {
  $('clock').textContent = t.toFixed(2) + ' / ' + clockLength.toFixed(2) + ' s'
  $('seek').value = Math.floor((t / clockLength) * 1000)
  $('seek').setAttribute('aria-valuetext', t.toFixed(2) + ' seconds')
  $('needle').hidden = !live
  $('needle').style.left = (100 * t) / clockLength + '%'
  selection(t * 1e6, live)
}
function pause() {
  if (source) {
    source.onended = null
    source.stop()
    source.disconnect()
    source = null
  }
  cancelAnimationFrame(animation)
  $('play').textContent = offset ? 'Resume' : 'Play call'
  $('play').classList.remove('playing')
  $('prefix').textContent = 'Hear first input'
  $('window').hidden = true
}
function play(from = offset, partial = false) {
  pause()
  if (!pcm) return
  context ??= new AudioContext()
  context.resume()
  const end = partial ? firstInput : clockLength
  if (from >= end) from = 0
  const audio = context.createBuffer(1, Math.ceil(end * 16000), 16000)
  const channel = audio.getChannelData(0)
  for (let i = 0; i < Math.min(channel.length, pcm.length); i++)
    channel[i] = pcm[i] / 32768
  source = context.createBufferSource()
  source.buffer = audio
  source.connect(context.destination)
  source.onended = () => {
    offset = 0
    pause()
    position(0, false)
  }
  clipped = partial
  $('play').textContent = 'Pause'
  $('play').classList.add('playing')
  $('window').hidden = !partial
  $('window').style.left = (100 * end) / clockLength + '%'
  $('prefix').textContent = partial ? 'Stop first input' : 'Hear first input'
  startAt = context.currentTime - from
  source.start(0, from)
  const update = () => {
    offset = Math.min(end, Math.max(0, context.currentTime - startAt))
    position(offset)
    animation = requestAnimationFrame(update)
  }
  update()
}
$('play').onclick = () => {
  if (source) pause()
  else play(offset, clipped && offset > 0)
}
$('prefix').onclick = () => {
  if (source && clipped) {
    offset = 0
    pause()
    position(0, false)
  } else play(0, true)
}
$('seek').oninput = () => {
  pause()
  clipped = false
  offset = (clockLength * +$('seek').value) / 1000
  position(offset)
  $('play').textContent = 'Play here'
}
function render() {
  const job = ++request
  offset = 0
  pause()
  pcm = null
  shown = ''
  row = chosen().rows.find(
    (x) =>
      x.kind === $('kind').value &&
      x.voice === $('voice').value &&
      x.scenario === +$('script').value &&
      x.noise === $('noise').checked,
  )
  log = row.events
  // Keep the chosen receipt addressable even after investigating another view.
  const params = new URLSearchParams({call: number(row.case), model: $('model').value})
  for (const a of document.querySelectorAll('a[data-study]')) {
    const dest = new URL(a.href)
    dest.search = params.toString()
    if (window.WAVS) dest.searchParams.set('portable', '1')
    a.href = dest.href
  }
  if (location.protocol !== 'file:' && (location.search || row.case !== 1 || $('model').selectedIndex)) {
    history.replaceState(null, '', '?' + params + location.hash)
  }
  choices = ['immediate', 'guard'].map((m) =>
    log.find((e) => e.event === 'commit' && e.mode === m),
  )
  decodes = log.filter((e) => e.event === 'decoded')
  clockLength = Math.max(row.duration / 1e6, row.frames * 0.032) + 0.28
  firstInput = decodes.length ? decodes[0].request * 0.032 : clockLength
  $('number').textContent = 'Call ' + number(row.case)
  $('speech').replaceChildren(...row.parts.map((r) => nodes('span', r.said)))
  $('flags').replaceChildren(
    ...choices.filter(Boolean).map((e) => {
      const x = (100 * e.us) / 1e6 / clockLength
      const flag = nodes(
        'div',
        '',
        'marker ' + e.mode + (x > 50 ? ' flip' : ''),
      )
      flag.style.left = x + '%'
      flag.append(
        nodes('span', mode(e.mode) + ' · ' + (e.us / 1e6).toFixed(2) + 's'),
      )
      return flag
    }),
  )
  position(0, false)
  explain()
  evidence()
  board()
  $('play').disabled = $('prefix').disabled = $('seek').disabled = true
  $('wav').hidden = true
  if (waveUrl) URL.revokeObjectURL(waveUrl)
  loadAudio(row)
    .then((data) => {
      if (job !== request) return
      pcm = data
      paint()
      $('play').disabled = $('prefix').disabled = $('seek').disabled = false
      $('wav').href = waveUrl = URL.createObjectURL(wav(data))
      $('wav').hidden = false
    })
    .catch((err) => {
      if (job === request) {
        $('clock').textContent = 'Open the hosted demo to play audio.'
        console.error(err)
      }
    })
}
for (const id of ['voice', 'script', 'model', 'noise', 'kind'])
  $(id).onchange = render
new ResizeObserver(paint).observe($('rail'))
const initial = new URLSearchParams(location.search)
if (Object.hasOwn(runs, initial.get('model'))) $('model').value = initial.get('model')
swap(chosen().rows.find(r => r.case === Number(initial.get('call'))) || chosen().rows[0])

if ($('watch')) {
  $('watch').onclick = () => {
    offset = 0
    pause()
    position(0, false)
    const video = $('film'),
      captions = video.querySelector('track')
    $('cinema').showModal()
    if (!video.getAttribute('src')) {
      video.poster = video.dataset.poster
      captions.src = captions.dataset.src
      video.src = video.dataset.src
    }
    video.play().catch(() => {})
  }
  $('film').onerror = () => {
    $('filmError').hidden = false
  }
  $('dismiss').onclick = () => $('cinema').close()
  $('cinema').onclose = () => $('film').pause()
}
