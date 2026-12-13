// A station's machine: its tool comes down and works while the PLC says the station is working (state 1).
let down = 0
let angle = 0
let clock = 0

definePart({
  joints: ['lower', 'spin'],
  params: {
    tool: { type: 'enum', default: 'press', options: [{ value: 'press', label: 'Press' }, { value: 'winder', label: 'Winder' }, { value: 'gears', label: 'Gear head' }, { value: 'housing', label: 'Housing clamp' }], label: 'Tool' },
    stateTag: { type: 'tag', dir: 'in', stType: 'INT', default: '', label: 'State tag (1 while working)' },
    accent: { type: 'color', default: '#1aa6a6', label: 'Accent color' },
  },
  step(ctx) {
    const working = ctx.tagDriven(ctx.params.stateTag) && ctx.readTag(ctx.params.stateTag) === 1
    clock = working ? clock + ctx.dt : 0
    // A press strokes; the other tools come down and stay while they work.
    const stroke = ctx.params.tool === 'press' ? 0.19 * (0.5 - 0.5 * Math.cos(clock * 3)) : 0.17
    const target = working ? stroke : 0
    down += Math.max(-0.4 * ctx.dt, Math.min(0.4 * ctx.dt, target - down))
    if (working && ctx.params.tool === 'winder') angle += 14 * ctx.dt
    if (working && ctx.params.tool === 'gears') angle = 0.6 * Math.sin(clock * 4)
    ctx.joints.lower = down
    ctx.joints.spin = angle
  },
})
