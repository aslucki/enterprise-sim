// A station's machine. The PLC says when to start; the machine takes its own time, different for every unit, now and
// then jams for a while, and reports done. Its tool comes down and moves while it is working.
let down = 0
let angle = 0
let clock = 0
let needed = 0 // seconds of work for the unit in hand, 0 between units
let worked = 0
let jamAt = -1
let jamLeft = 0

definePart({
  joints: ['lower', 'spin'],
  params: {
    tool: { type: 'enum', default: 'press', options: [{ value: 'press', label: 'Press' }, { value: 'winder', label: 'Winder' }, { value: 'gears', label: 'Gear head' }, { value: 'housing', label: 'Housing clamp' }, { value: 'none', label: 'None' }], label: 'Tool' },
    frame: { type: 'enum', default: 'yes', options: [{ value: 'yes', label: 'Portal' }, { value: 'no', label: 'No portal' }], label: 'Frame' },
    startTag: { type: 'tag', dir: 'in', stType: 'BOOL', default: '', label: 'Start (from the PLC)' },
    doneTag: { type: 'tag', dir: 'out', stType: 'BOOL', default: '', label: 'Done (to the PLC)' },
    jamTag: { type: 'tag', dir: 'out', stType: 'BOOL', default: '', label: 'Jam (to the PLC)' },
    seconds: { type: 'number', default: 10, min: 0.1, label: 'Typical time', unit: 's' },
    spread: { type: 'number', default: 0, min: 0, max: 1, label: 'Spread of the time' },
    jamShare: { type: 'number', default: 0, min: 0, max: 1, label: 'Share of units that jam' },
    jamSeconds: { type: 'number', default: 30, min: 0, label: 'Average jam', unit: 's' },
    seed: { type: 'number', default: 1, label: 'Random seed' },
    accent: { type: 'color', default: '#1aa6a6', label: 'Accent color' },
  },
  step(ctx) {
    const p = ctx.params
    const start = ctx.readTag(p.startTag)
    if (!start) needed = 0
    else if (needed === 0) {
      // Log-normal around the typical time, so that the average stays the typical time.
      const normal = Math.sqrt(-2 * Math.log(1 - ctx.rng())) * Math.cos(2 * Math.PI * ctx.rng())
      needed = p.seconds * Math.exp(p.spread * normal - (p.spread * p.spread) / 2)
      worked = 0
      jamAt = ctx.rng() < p.jamShare ? ctx.rng() * needed : -1
      jamLeft = -p.jamSeconds * Math.log(1 - ctx.rng())
    }
    const jammed = start && jamAt >= 0 && worked >= jamAt && jamLeft > 0
    if (jammed) jamLeft -= ctx.dt
    else if (start) worked += ctx.dt
    const done = start && worked >= needed
    ctx.writeTag(p.doneTag, done)
    ctx.writeTag(p.jamTag, jammed)

    const working = start && !jammed && !done
    if (working) clock += ctx.dt
    else if (!start) clock = 0
    // A press strokes; the other tools come down and stay until the unit is finished.
    const stroke = p.tool === 'press' ? 0.19 * (0.5 - 0.5 * Math.cos(clock * 3)) : 0.17
    const target = jammed ? down : working ? stroke : 0
    down += Math.max(-0.4 * ctx.dt, Math.min(0.4 * ctx.dt, target - down))
    if (working && p.tool === 'winder') angle += 14 * ctx.dt
    if (working && p.tool === 'gears') angle = 0.6 * Math.sin(clock * 4)
    ctx.joints.lower = down
    ctx.joints.spin = angle
  },
})
